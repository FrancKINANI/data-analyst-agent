"""Enveloppe de traçage autour d'un client LLM (ADR-014).

Le client LLM ne connaît pas la télémétrie ; cette enveloppe mesure l'appel
réseau tel qu'il est, sans mélanger le temps du modèle avec le temps de
validation ou de SQL. Aucun contenu de prompt n'est tracé : seulement le
fournisseur, le modèle, le statut et la durée.

La span porte le `run_id` mais pas encore de `parent_id` : le runner ne partage
pas l'identifiant de sa span d'étape avec les étapes. La corrélation se fait
donc par run, ce qui suffit au monitoring actuel.
"""

from __future__ import annotations

from typing import Any

from agent.core.llm.base import LLM
from agent.core.telemetry.span import SpanRecorder

SPAN_NAME = "llm.complete_json"


class TracedLLM:
    """Délègue à un client `LLM` en écrivant une span par appel."""

    def __init__(
        self,
        inner: LLM,
        recorder: SpanRecorder,
        *,
        run_id: str | None = None,
        parent_id: str | None = None,
    ) -> None:
        self._inner = inner
        self._recorder = recorder
        self._run_id = run_id
        self._parent_id = parent_id

    @property
    def model(self) -> str | None:
        """Nom du modèle, quand le client le connaît (contrat LLM inchangé)."""
        return getattr(self._inner, "model", None)

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        span = self._recorder.start(
            SPAN_NAME,
            run_id=self._run_id,
            parent_id=self._parent_id,
            provider=type(self._inner).__name__,
            model=self.model,
        )
        try:
            result = self._inner.complete_json(system, user)
        except Exception as error:
            span.finish(status="error", error=f"{type(error).__name__}: {error}")
            self._recorder.record(span)
            raise
        span.finish(status="ok")
        self._recorder.record(span)
        return result
