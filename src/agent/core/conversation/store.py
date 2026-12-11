"""Persistance des conversations dans SQLite (ADR-013).

Deux tables : une par conversation (résumé de session) et une par tour. Les
tours sont indexés à partir de 1 dans leur conversation, ce qui rend l'ordre
stable sans dépendre d'un horodatage à la seconde.

Comme `RunStore`, la connexion est partageable entre threads et les accès sont
sérialisés par un verrou : l'API sert les requêtes dans des threads distincts.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any

from agent.core.conversation.models import Conversation, Turn

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    thread_id   TEXT PRIMARY KEY,
    summary     TEXT,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS turns (
    thread_id           TEXT NOT NULL,
    turn_index          INTEGER NOT NULL,
    question            TEXT NOT NULL,
    rewritten_question  TEXT,
    periods_json        TEXT,
    result_json         TEXT,
    run_id              TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (thread_id, turn_index)
);
"""

DEFAULT_RECENT_LIMIT = 10


def _dump(value: dict[str, Any] | None) -> str | None:
    return json.dumps(value, ensure_ascii=False) if value is not None else None


def _load(value: str | None) -> dict[str, Any] | None:
    if value is None:
        return None
    try:
        loaded = json.loads(value)
    except ValueError:
        return None
    return loaded if isinstance(loaded, dict) else None


class ConversationStore:
    """Mémoire du dialogue : tours structurés, bornés, isolés par thread."""

    def __init__(self, path: str = "conversations.sqlite3") -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._connection.executescript(_SCHEMA)
            self._connection.commit()

    # ------------------------------------------------------------------
    # Écriture
    # ------------------------------------------------------------------

    def append_turn(
        self,
        thread_id: str,
        question: str,
        *,
        rewritten_question: str | None = None,
        periods: dict[str, Any] | None = None,
        result: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> Turn:
        """Ajoute un tour et retourne-le, index attribué compris."""
        with self._lock:
            self._connection.execute(
                "INSERT INTO conversations (thread_id) VALUES (?) "
                "ON CONFLICT(thread_id) DO UPDATE SET updated_at = datetime('now')",
                (thread_id,),
            )
            row = self._connection.execute(
                "SELECT COALESCE(MAX(turn_index), 0) + 1 FROM turns WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
            index = int(row[0])
            self._connection.execute(
                "INSERT INTO turns (thread_id, turn_index, question, rewritten_question, "
                "periods_json, result_json, run_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    thread_id,
                    index,
                    question,
                    rewritten_question,
                    _dump(periods),
                    _dump(result),
                    run_id,
                ),
            )
            self._connection.commit()
            created = self._connection.execute(
                "SELECT created_at FROM turns WHERE thread_id = ? AND turn_index = ?",
                (thread_id, index),
            ).fetchone()
        return Turn(
            index=index,
            question=question,
            rewritten_question=rewritten_question,
            periods=periods,
            result=result,
            run_id=run_id,
            created_at=created[0] if created else None,
        )

    def set_summary(self, thread_id: str, summary: str) -> None:
        """Fixe le résumé de session (segment thématique, cf. SECOM)."""
        with self._lock:
            self._connection.execute(
                "INSERT INTO conversations (thread_id, summary) VALUES (?, ?) "
                "ON CONFLICT(thread_id) DO UPDATE SET "
                "summary = excluded.summary, updated_at = datetime('now')",
                (thread_id, summary),
            )
            self._connection.commit()

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------

    def recent_turns(
        self, thread_id: str, limit: int = DEFAULT_RECENT_LIMIT
    ) -> list[Turn]:
        """Les `limit` derniers tours, du plus ancien au plus récent."""
        with self._lock:
            rows = self._connection.execute(
                "SELECT turn_index, question, rewritten_question, periods_json, "
                "result_json, run_id, created_at FROM turns WHERE thread_id = ? "
                "ORDER BY turn_index DESC LIMIT ?",
                (thread_id, max(1, limit)),
            ).fetchall()
        return [_row_to_turn(row) for row in reversed(rows)]

    def get_conversation(self, thread_id: str) -> Conversation:
        """Conversation complète ; inconnue = objet vide valide."""
        with self._lock:
            row = self._connection.execute(
                "SELECT summary FROM conversations WHERE thread_id = ?", (thread_id,)
            ).fetchone()
            rows = self._connection.execute(
                "SELECT turn_index, question, rewritten_question, periods_json, "
                "result_json, run_id, created_at FROM turns WHERE thread_id = ? "
                "ORDER BY turn_index ASC",
                (thread_id,),
            ).fetchall()
        return Conversation(
            thread_id=thread_id,
            turns=[_row_to_turn(row) for row in rows],
            summary=row[0] if row else None,
        )

    def close(self) -> None:
        with self._lock:
            self._connection.close()


def _row_to_turn(row: tuple) -> Turn:
    return Turn(
        index=row[0],
        question=row[1],
        rewritten_question=row[2],
        periods=_load(row[3]),
        result=_load(row[4]),
        run_id=row[5],
        created_at=row[6],
    )
