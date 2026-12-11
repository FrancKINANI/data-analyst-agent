"""État d'un run : sérialisable, reprenable, sans référence à un framework."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class RunStatus(str, Enum):
    """Où en est un run."""

    RUNNING = "running"
    NEEDS_INPUT = "needs_input"
    DONE = "done"
    FAILED = "failed"


@dataclass
class RunState:
    """Tout ce qu'un run doit conserver pour reprendre après interruption.

    `data` porte les résultats intermédiaires des étapes. Rien n'est implicite :
    une étape ne lit que ce qu'une étape précédente y a écrit.
    """

    run_id: str = field(default_factory=lambda: uuid4().hex)
    question: str = ""
    step_index: int = 0
    status: RunStatus = RunStatus.RUNNING
    data: dict[str, Any] = field(default_factory=dict)
    attempts: dict[str, int] = field(default_factory=dict)
    pending_question: str | None = None
    event_log: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> RunState:
        known = {key: value for key, value in payload.items() if key in cls.__dataclass_fields__}
        known["status"] = RunStatus(known.get("status", RunStatus.RUNNING.value))
        return cls(**known)

    def record(self, event: dict[str, Any]) -> None:
        """Ajoute un événement lisible par l'interface (panneau AI Assistant)."""
        self.event_log.append(event)
