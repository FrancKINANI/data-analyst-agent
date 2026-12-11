"""Contrat d'une étape et de son résultat.

Une étape est une fonction *typée* qui reçoit l'état et retourne un `StepOutcome`.
Elle ne décide pas de sa suivante : c'est le routeur du runner qui le fait. Elle
ne lève pas pour un cas métier prévisible : elle retourne un statut.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, runtime_checkable

from agent.core.orchestration.state import RunState


class Outcome(str, Enum):
    """Ce que le runner doit faire après une étape."""

    CONTINUE = "continue"
    RETRY = "retry"
    NEEDS_INPUT = "needs_input"
    FAILED = "failed"


@dataclass(frozen=True)
class StepOutcome:
    """Résultat d'une étape : état mis à jour + décision de poursuite."""

    state: RunState
    outcome: Outcome = Outcome.CONTINUE
    message: str | None = None
    attributes: dict[str, object] | None = None


@runtime_checkable
class Step(Protocol):
    """Une étape exécutable, identifiée par un nom stable."""

    name: str

    def run(self, state: RunState) -> StepOutcome:  # pragma: no cover - protocole
        ...


class FunctionStep:
    """Adaptateur : transforme une fonction en étape nommée."""

    def __init__(self, name: str, func) -> None:
        self.name = name
        self._func = func

    def run(self, state: RunState) -> StepOutcome:
        return self._func(state)
