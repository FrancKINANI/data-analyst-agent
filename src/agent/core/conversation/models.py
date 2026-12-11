"""Objets de la mémoire conversationnelle (ADR-013).

Un `Turn` ne contient que ce qui a été validé : la question posée, sa
réécriture éventuelle, les paramètres retenus et le résultat agrégé. Jamais la
réponse complète, jamais un secret.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Turn:
    """Un échange utilisateur → analyse, tel que conservé en mémoire."""

    index: int
    question: str
    rewritten_question: str | None = None
    periods: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    run_id: str | None = None
    created_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "question": self.question,
            "rewritten_question": self.rewritten_question,
            "periods": self.periods,
            "result": self.result,
            "run_id": self.run_id,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class Conversation:
    """Une conversation : son identifiant, son résumé et ses tours récents."""

    thread_id: str
    turns: list[Turn] = field(default_factory=list)
    summary: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "summary": self.summary,
            "turns": [turn.to_dict() for turn in self.turns],
        }
