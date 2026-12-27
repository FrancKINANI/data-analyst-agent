"""Budgets quotidiens LLM par principal, persistés en SQLite."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

from agent.core.orchestration.errors import AbortRun


class BudgetExceeded(AbortRun):
    """Émis quand le budget d'appels LLM ou de tokens est épuisé."""


def _read_limit(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")
    return value


class DailyUsageBudget:
    """Compteurs SQLite atomiques partagés entre requêtes et workers.

    `calls` compte les requêtes fournisseur réellement tentées, repli compris :
    un appel logique qui bascule sur le modèle de repli consomme deux appels.

    Le plafond de tokens est préventif : chaque tentative réserve atomiquement
    son pire cas (`worst_case_tokens`) avant le réseau, puis `record_tokens`
    régularise la réservation avec l'usage réel ou estimé. Une requête
    concurrente ne peut donc pas démarrer si le pire cas ne tient pas dans le
    budget restant ; seul un usage rapporté supérieur au pire cas peut encore
    dépasser le plafond, et il est alors débité puis signalé.
    """

    def __init__(
        self,
        path: str | Path = "data/budget.sqlite3",
        *,
        daily_call_limit: int | None = None,
        daily_token_limit: int | None = None,
        worst_case_tokens: int | None = None,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.daily_call_limit = (
            _read_limit("BUDGET_DAILY_CALLS", 100)
            if daily_call_limit is None
            else daily_call_limit
        )
        self.daily_token_limit = (
            _read_limit("BUDGET_DAILY_TOKENS", 250_000)
            if daily_token_limit is None
            else daily_token_limit
        )
        self.worst_case_tokens = (
            _read_limit("BUDGET_WORST_CASE_TOKENS", 8_192)
            if worst_case_tokens is None
            else worst_case_tokens
        )
        if min(
            self.daily_call_limit,
            self.daily_token_limit,
            self.worst_case_tokens,
        ) < 0:
            raise ValueError("LLM budget limits must be non-negative.")
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_usage (
                    principal_id TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    calls INTEGER NOT NULL DEFAULT 0,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_tokens INTEGER NOT NULL DEFAULT 0,
                    reserved_tokens INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (principal_id, usage_date)
                )
                """
            )
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(daily_usage)")
            }
            if "estimated_tokens" not in columns:
                # Base existante : la distinction réel/estimé arrive sans migration
                # destructive. Les tokens déjà comptés restent « non estimés ».
                connection.execute(
                    "ALTER TABLE daily_usage "
                    "ADD COLUMN estimated_tokens INTEGER NOT NULL DEFAULT 0"
                )
            if "reserved_tokens" not in columns:
                # Base existante : aucune réservation en cours au moment de la
                # migration, le compteur préventif démarre à zéro.
                connection.execute(
                    "ALTER TABLE daily_usage "
                    "ADD COLUMN reserved_tokens INTEGER NOT NULL DEFAULT 0"
                )

    def reserve_call(self, principal_id: str) -> str:
        """Réserve atomiquement un appel et son pire cas de tokens avant le réseau.

        Le compteur d'appels et la réservation de tokens sont incrémentés dans la
        même transaction `BEGIN IMMEDIATE` : plusieurs requêtes concurrentes du
        même principal ne peuvent pas toutes franchir un plafond de tokens qui
        semble encore disponible. La réservation est libérée et remplacée par
        l'usage réel dans `record_tokens`.

        Retourne la date UTC de la réservation : `record_tokens` doit la recevoir
        pour régulariser ce compteur même si la réponse arrive après minuit.
        """
        usage_date = self._today()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            calls, tokens, _, reserved = self._usage(
                connection, principal_id, usage_date
            )
            if calls >= self.daily_call_limit:
                raise BudgetExceeded("Daily LLM call budget exceeded.")
            committed = tokens + reserved
            if committed >= self.daily_token_limit:
                raise BudgetExceeded("Daily LLM token budget exceeded.")
            if committed + self.worst_case_tokens > self.daily_token_limit:
                raise BudgetExceeded(
                    "Daily LLM token budget exceeded: worst-case reservation "
                    "exceeds remaining budget."
                )
            connection.execute(
                """
                UPDATE daily_usage
                SET calls = calls + 1, reserved_tokens = reserved_tokens + ?
                WHERE principal_id = ? AND usage_date = ?
                """,
                (self.worst_case_tokens, principal_id, usage_date),
            )
        return usage_date

    def record_tokens(
        self,
        principal_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        *,
        usage_estimated: bool,
        usage_date: str | None = None,
    ) -> None:
        """Régularise la réservation avec l'usage réel ou le pire-cas de la tentative.

        `usage_date` est la date retournée par `reserve_call` : la régularisation
        vise le compteur où la réservation a été prise, même après minuit. Sans
        date explicite, la date UTC du jour est capturée une seule fois.
        """
        token_count = prompt_tokens + completion_tokens
        exceeded = False
        if usage_date is None:
            usage_date = self._today()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            _, _, _, reserved = self._usage(connection, principal_id, usage_date)
            released = min(reserved, self.worst_case_tokens)
            connection.execute(
                """
                UPDATE daily_usage
                SET tokens = tokens + ?, estimated_tokens = estimated_tokens + ?,
                    reserved_tokens = reserved_tokens - ?
                WHERE principal_id = ? AND usage_date = ?
                """,
                (
                    token_count,
                    token_count if usage_estimated else 0,
                    released,
                    principal_id,
                    usage_date,
                ),
            )
            _, total_tokens, _, outstanding = self._usage(
                connection, principal_id, usage_date
            )
            exceeded = total_tokens + outstanding > self.daily_token_limit
        if exceeded:
            estimate = " estimated" if usage_estimated else ""
            raise BudgetExceeded(
                f"Daily LLM token budget exceeded after{estimate} usage."
            )

    def snapshot(self, principal_id: str) -> dict[str, object]:
        """Usage du jour : consommé, estimé et réservations en cours."""
        usage_date = self._today()
        with self._connect() as connection:
            calls, tokens, estimated, reserved = self._usage(
                connection, principal_id, usage_date
            )
        reported = max(tokens - estimated, 0)
        committed = tokens + reserved
        return {
            "date": usage_date,
            "principal_id": principal_id,
            "calls": calls,
            "tokens_total": tokens,
            "tokens_estimated": estimated,
            "tokens_reported": reported,
            "tokens_reserved": reserved,
            "limits": {
                "calls": self.daily_call_limit,
                "tokens": self.daily_token_limit,
            },
            "remaining": {
                "calls": max(self.daily_call_limit - calls, 0),
                "tokens": max(self.daily_token_limit - committed, 0),
            },
            # D4 : ne jamais présenter un pire cas de sécurité comme une
            # consommation mesurée. Le budget est débité du total, dont une
            # partie seulement est rapportée par le fournisseur.
            "accounting": {
                "calls_source": (
                    "tentatives fournisseur réelles, repli compris : un appel "
                    "logique qui bascule sur le repli compte deux appels"
                ),
                "reported_tokens": reported,
                "reported_source": "usage renvoyé par le fournisseur",
                "estimated_tokens": estimated,
                "estimated_source": (
                    "pire cas réservé quand le fournisseur ne renvoie pas "
                    "d'usage : ce n'est pas une consommation mesurée"
                ),
                "reserved_tokens": reserved,
                "reserved_source": (
                    "pire cas des tentatives en cours, réservé avant le réseau "
                    "puis régularisé avec l'usage réel"
                ),
                "charged_tokens": tokens,
                "charged_note": (
                    "tokens débités du budget ; ils incluent les estimations, "
                    "donc charged_tokens n'est pas la consommation réelle"
                ),
                "remaining_note": (
                    "restant calculé sur le total débité et les réservations en "
                    "cours : il peut sous-estimer le disponible réel après une "
                    "estimation"
                ),
            },
        }

    def _usage(
        self, connection: sqlite3.Connection, principal_id: str, usage_date: str
    ) -> tuple[int, int, int, int]:
        connection.execute(
            """
            INSERT OR IGNORE INTO daily_usage (principal_id, usage_date)
            VALUES (?, ?)
            """,
            (principal_id, usage_date),
        )
        row = connection.execute(
            """
            SELECT calls, tokens, estimated_tokens, reserved_tokens
            FROM daily_usage
            WHERE principal_id = ? AND usage_date = ?
            """,
            (principal_id, usage_date),
        ).fetchone()
        if row is None:
            raise RuntimeError("Unable to read daily LLM usage.")
        return int(row[0]), int(row[1]), int(row[2]), int(row[3])

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).date().isoformat()
