"""Persistance des runs dans SQLite (reprise après clarification).

Le store ne conserve que l'état sérialisé : aucune donnée métier n'est dupliquée,
aucun secret n'y entre (`docs/security.md`).
"""

from __future__ import annotations

import json
import sqlite3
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
        self._connection = sqlite3.connect(self.path)
        self._connection.execute(_SCHEMA)
        self._connection.commit()

    def save(self, state: RunState) -> None:
        payload = json.dumps(state.to_dict(), ensure_ascii=False)
        self._connection.execute(
            "INSERT INTO runs (run_id, status, step_index, state_json) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(run_id) DO UPDATE SET "
            "status = excluded.status, step_index = excluded.step_index, "
            "state_json = excluded.state_json, updated_at = datetime('now')",
            (state.run_id, state.status.value, state.step_index, payload),
        )
        self._connection.commit()

    def load(self, run_id: str) -> RunState | None:
        row = self._connection.execute(
            "SELECT state_json FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return None
        return RunState.from_dict(json.loads(row[0]))

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            "SELECT run_id, status, step_index, updated_at FROM runs "
            "ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "run_id": row[0],
                "status": row[1],
                "step_index": row[2],
                "updated_at": row[3],
            }
            for row in rows
        ]

    def close(self) -> None:
        self._connection.close()
