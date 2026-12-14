"""Persistance des runs dans SQLite (reprise après clarification).

Le store ne conserve que l'état sérialisé : aucune donnée métier n'est dupliquée,
aucun secret n'y entre (`docs/security.md`).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from agent.core.orchestration.state import RunState

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    status      TEXT NOT NULL,
    step_index  INTEGER NOT NULL,
    state_json  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class RunStore:
    """Petit magasin de runs, reprenable entre deux processus."""

    def __init__(self, path: str | Path = "runs.sqlite3") -> None:
        self.path = str(path)
        # Un serveur HTTP sert les requêtes dans des threads distincts : la
        # connexion doit être partageable, et les accès sérialisés par un verrou.
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._connection.execute(_SCHEMA)
            self._connection.commit()

    def save(self, state: RunState) -> None:
        payload = json.dumps(state.to_dict(), ensure_ascii=False)
        with self._lock:
            self._connection.execute(
                "INSERT INTO runs (run_id, status, step_index, state_json) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(run_id) DO UPDATE SET "
                "status = excluded.status, step_index = excluded.step_index, "
                "state_json = excluded.state_json, updated_at = datetime('now')",
                (state.run_id, state.status.value, state.step_index, payload),
            )
            self._connection.commit()

    def load(self, run_id: str) -> RunState | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT state_json FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        if row is None:
            return None
        return RunState.from_dict(json.loads(row[0]))

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT run_id, status, step_index, created_at, updated_at, state_json "
                "FROM runs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        summaries = []
        for row in rows:
            question = None
            capability = None
            try:
                data = json.loads(row[5])
                question = data.get("question")
                state_data = data.get("data") if isinstance(data, dict) else None
                selected = (
                    state_data.get("capability") if isinstance(state_data, dict) else None
                )
                # La capacité est écrite sous forme {"name": ...} par les étapes.
                capability = selected.get("name") if isinstance(selected, dict) else selected
            except (ValueError, AttributeError):
                # État illisible : la ligne reste visible, la question non.
                pass
            summaries.append(
                {
                    "run_id": row[0],
                    "status": row[1],
                    "step_index": row[2],
                    "created_at": row[3],
                    "updated_at": row[4],
                    "question": question,
                    "capability": capability,
                }
            )
        return summaries

    def close(self) -> None:
        with self._lock:
            self._connection.close()
