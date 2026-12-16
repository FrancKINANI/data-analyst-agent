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

from typing import Any, Protocol

from agent.core.llm.base import LLM
from agent.core.telemetry.span import SpanRecorder

SPAN_NAME = "llm.complete_json"


class UsageBudget(Protocol):
    """Interface de budget utilisée par les appels LLM tracés."""

    worst_case_tokens: int

    def reserve_call(self, principal_id: str) -> None: ...

    def record_tokens(
        self,
        principal_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        *,
        usage_estimated: bool,
    ) -> None: ...


class TracedLLM:
    """Délègue à un client `LLM` en écrivant une span par appel."""

    def __init__(
        self,
        inner: LLM,
        recorder: SpanRecorder,
        *,
        run_id: str | None = None,
        parent_id: str | None = None,
        budget: UsageBudget | None = None,
        principal_id: str | None = None,
        request_id: str | None = None,
        attempt: int | None = None,
    ) -> None:
        self._inner = inner
        self._recorder = recorder
        self._run_id = run_id
        self._parent_id = parent_id
        self._budget = budget
        self._principal_id = principal_id
        self._request_id = request_id
        self._attempt = attempt

    @property
    def model(self) -> str | None:
        """Nom du modèle, quand le client le connaît (contrat LLM inchangé)."""
        return getattr(self._inner, "model", None)

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        if self._budget is not None and self._principal_id is not None:
            self._budget.reserve_call(self._principal_id)

        span = self._recorder.start(
            SPAN_NAME,
            run_id=self._run_id,
            parent_id=self._parent_id,
            principal_id=self._principal_id,
            provider=type(self._inner).__name__,
            model=self.model,
        )
        try:
            result = self._inner.complete_json(system, user)
        except Exception as error:
            try:
                usage = self._usage_metrics()
                self._charge_usage(usage)
            except Exception as budget_error:
                error = budget_error
            span.finish(
                status="error",
                error=f"{type(error).__name__}: {error}",
                **self._observability(usage),
            )
            self._recorder.record(span)
            raise error

        usage = self._usage_metrics()
        attributes = self._observability(usage)
        try:
            self._charge_usage(usage)
        except Exception as error:
            span.finish(
                status="error",
                error=f"{type(error).__name__}: {error}",
                **attributes,
            )
            self._recorder.record(span)
            raise
        span.finish(status="ok", **attributes)
        self._recorder.record(span)
        return result

    def _usage_metrics(self) -> dict[str, Any]:
        usage = getattr(self._inner, "last_usage", None)
        if (
            isinstance(usage, dict)
            and _is_token_count(usage.get("prompt_tokens"))
            and _is_token_count(usage.get("completion_tokens"))
        ):
            prompt_tokens = usage["prompt_tokens"]
            completion_tokens = usage["completion_tokens"]
            estimated = False
        elif self._budget is not None and self._principal_id is not None:
            prompt_tokens = self._budget.worst_case_tokens
            completion_tokens = 0
            estimated = True
        else:
            return self._usage_attributes()

        return {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "usage_estimated": estimated,
        }

    def _observability(self, usage: dict[str, Any]) -> dict[str, Any]:
        """Corrélation, tentative et coût estimé — jamais présenté comme mesuré."""
        attributes = dict(usage)
        attributes["request_id"] = self._request_id
        attributes["attempt"] = self._attempt
        estimate = getattr(self._inner, "estimate_cost", None)
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        if (
            callable(estimate)
            and isinstance(prompt_tokens, int)
            and isinstance(completion_tokens, int)
        ):
            attributes["cost_usd"] = estimate(prompt_tokens, completion_tokens)
        else:
            attributes["cost_usd"] = None
        # Le coût vient de tarifs configurés : c'est une estimation, pas une facture.
        attributes["cost_estimated"] = attributes["cost_usd"] is not None
        # Le repli interne peut avoir répondu avec un autre modèle que celui
        # annoncé à l'ouverture de la span.
        actual_model = getattr(self._inner, "last_model", None)
        if isinstance(actual_model, str) and actual_model:
            attributes["model"] = actual_model
        fallback_used = getattr(self._inner, "last_fallback_used", None)
        if isinstance(fallback_used, bool):
            attributes["fallback_used"] = fallback_used
        attempt_errors = getattr(self._inner, "last_attempt_errors", None)
        if isinstance(attempt_errors, list) and attempt_errors:
            attributes["model_attempt_errors"] = [
                {
                    "model": str(item.get("model", "")),
                    "error": str(item.get("error", "")),
                }
                for item in attempt_errors
                if isinstance(item, dict)
            ]
        return attributes

    def _charge_usage(self, usage: dict[str, Any]) -> None:
        if self._budget is not None and self._principal_id is not None:
            self._budget.record_tokens(
                self._principal_id,
                usage["prompt_tokens"],
                usage["completion_tokens"],
                usage_estimated=usage["usage_estimated"],
            )

    def _usage_attributes(self) -> dict[str, Any]:
        return {
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
            "usage_estimated": True,
        }


def _is_token_count(value: Any) -> bool:
    return type(value) is int and value >= 0
