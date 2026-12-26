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

    def reserve_call(self, principal_id: str) -> None:
        """Réserve un appel avant chaque tentative réseau, repli compris."""
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            calls, tokens, _ = self._usage(connection, principal_id)
            if calls >= self.daily_call_limit:
                raise BudgetExceeded("Daily LLM call budget exceeded.")
            if tokens >= self.daily_token_limit:
                raise BudgetExceeded("Daily LLM token budget exceeded.")
            connection.execute(
                """
                UPDATE daily_usage SET calls = calls + 1
                WHERE principal_id = ? AND usage_date = ?
                """,
                (principal_id, self._today()),
            )

    def record_tokens(
        self,
        principal_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        *,
        usage_estimated: bool,
    ) -> None:
        """Débite l'usage réel ou le pire-cas de chaque tentative LLM."""
        token_count = prompt_tokens + completion_tokens
        exceeded = False
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._usage(connection, principal_id)
            connection.execute(
                """
                UPDATE daily_usage
                SET tokens = tokens + ?, estimated_tokens = estimated_tokens + ?
                WHERE principal_id = ? AND usage_date = ?
                """,
                (
                    token_count,
                    token_count if usage_estimated else 0,
                    principal_id,
                    self._today(),
                ),
            )
            _, total_tokens, _ = self._usage(connection, principal_id)
            exceeded = total_tokens > self.daily_token_limit
        if exceeded:
            estimate = " estimated" if usage_estimated else ""
            raise BudgetExceeded(
                f"Daily LLM token budget exceeded after{estimate} usage."
            )

    def snapshot(self, principal_id: str) -> dict[str, object]:
        """Usage du jour, en distinguant tokens rapportés et tokens estimés."""
        with self._connect() as connection:
            calls, tokens, estimated = self._usage(connection, principal_id)
        reported = max(tokens - estimated, 0)
        return {
            "date": self._today(),
            "principal_id": principal_id,
            "calls": calls,
            "tokens_total": tokens,
            "tokens_estimated": estimated,
            "tokens_reported": reported,
            "limits": {
                "calls": self.daily_call_limit,
                "tokens": self.daily_token_limit,
            },
            "remaining": {
                "calls": max(self.daily_call_limit - calls, 0),
                "tokens": max(self.daily_token_limit - tokens, 0),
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
                "charged_tokens": tokens,
                "charged_note": (
                    "tokens débités du budget ; ils incluent les estimations, "
                    "donc charged_tokens n'est pas la consommation réelle"
                ),
                "remaining_note": (
                    "restant calculé sur le total débité : il peut sous-estimer "
                    "le disponible réel après une estimation"
                ),
            },
        }

    def _usage(
        self, connection: sqlite3.Connection, principal_id: str
    ) -> tuple[int, int, int]:
        today = self._today()
        connection.execute(
            """
            INSERT OR IGNORE INTO daily_usage (principal_id, usage_date)
            VALUES (?, ?)
            """,
            (principal_id, today),
        )
        row = connection.execute(
            """
            SELECT calls, tokens, estimated_tokens FROM daily_usage
            WHERE principal_id = ? AND usage_date = ?
            """,
            (principal_id, today),
        ).fetchone()
        if row is None:
            raise RuntimeError("Unable to read daily LLM usage.")
        return int(row[0]), int(row[1]), int(row[2])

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
