"""Objets de la mémoire conversationnelle (ADR-013).

Un `Turn` conserve les champs validés utilisés par la réécriture et le résumé
(question, réécriture, paramètres, résultat agrégé). La charge utile complète
de la réponse n'est stockée que pour l'affichage après rechargement : elle
n'est jamais envoyée au modèle et ne contient aucun secret (l'API l'assainit
avant de la confier au magasin).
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
    response: dict[str, Any] | None = None

    def to_dict(self, *, include_response: bool = True) -> dict[str, Any]:
        data = {
            "index": self.index,
            "question": self.question,
            "rewritten_question": self.rewritten_question,
            "periods": self.periods,
            "result": self.result,
            "run_id": self.run_id,
            "created_at": self.created_at,
        }
        if include_response:
            data["response"] = self.response
        return data


@dataclass(frozen=True)
class Conversation:
    """Une conversation : son identifiant, son résumé et ses tours récents."""

    thread_id: str
    turns: list[Turn] = field(default_factory=list)
    summary: str | None = None
    title: str | None = None
    archived: bool = False
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "title": self.title,
            "summary": self.summary,
            "archived": self.archived,
            "updated_at": self.updated_at,
            "turns": [turn.to_dict() for turn in self.turns],
        }


@dataclass(frozen=True)
class ConversationSummary:
    """Ligne de liste des conversations d'un principal."""

    thread_id: str
    title: str | None
    summary: str | None
    archived: bool
    updated_at: str | None
    turn_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "title": self.title,
            "summary": self.summary,
            "archived": self.archived,
            "updated_at": self.updated_at,
            "turn_count": self.turn_count,
        }
