"""Enveloppe de traçage autour d'un client LLM (ADR-014).

Le client LLM ne connaît pas la télémétrie ; cette enveloppe mesure l'appel
réseau tel qu'il est, sans mélanger le temps du modèle avec le temps de
validation ou de SQL. Aucun contenu de prompt n'est tracé : seulement le
fournisseur, le modèle, le statut et la durée.

Un appel logique peut produire plusieurs tentatives fournisseur (principal puis
repli). Chaque tentative réelle est comptée par le budget et détaillée dans la
span `model_attempts` : appels, jetons et coût reflètent ce qui a été demandé
au fournisseur, pas seulement la tentative qui a répondu.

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

    def reserve_call(self, principal_id: str) -> str: ...

    def record_tokens(
        self,
        principal_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        *,
        usage_estimated: bool,
        usage_date: str | None = None,
    ) -> None: ...


class TracedLLM:
    """Délègue à un client `LLM` en écrivant une span par appel logique."""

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
        # Une date de réservation par tentative, dans l'ordre des tentatives :
        # chaque régularisation est rattachée au compteur où elle a été réservée.
        reservation_dates: list[str | None] = []

        def reserve_attempt(_model: str | None) -> None:
            if self._budget is not None and self._principal_id is not None:
                reserved_date = self._budget.reserve_call(self._principal_id)
                reservation_dates.append(
                    reserved_date if isinstance(reserved_date, str) else None
                )

        if self._budget is not None and self._principal_id is not None:
            installer = getattr(self._inner, "set_attempt_guard", None)
            if callable(installer):
                # Le client réel appelle le garde avant chaque tentative réseau :
                # un repli réserve donc bien un second appel avant de partir.
                previous_guard = installer(reserve_attempt)
            else:
                # Clients minimaux (fakes, tests) : une seule tentative connue.
                previous_guard = None
                reserve_attempt(None)
        else:
            installer = None
            previous_guard = None

        span = self._recorder.start(
            SPAN_NAME,
            run_id=self._run_id,
            parent_id=self._parent_id,
            principal_id=self._principal_id,
            provider=type(self._inner).__name__,
            model=self.model,
        )
        error: Exception | None = None
        result: dict[str, Any] | None = None
        try:
            result = self._inner.complete_json(system, user)
        except Exception as caught:
            error = caught
        finally:
            if callable(installer):
                installer(previous_guard)

        attempts = self._attempt_metrics(error)
        budget_error: Exception | None = None
        for index, attempt in enumerate(attempts):
            reserved_date = (
                reservation_dates[index] if index < len(reservation_dates) else None
            )
            try:
                self._charge_usage(attempt, reserved_date)
            except Exception as caught:
                if budget_error is None:
                    budget_error = caught
        if budget_error is not None:
            error = budget_error

        attributes = self._observability(attempts)
        if error is not None:
            span.finish(
                status="error",
                error=f"{type(error).__name__}: {error}",
                **attributes,
            )
            self._recorder.record(span)
            raise error

        span.finish(status="ok", **attributes)
        self._recorder.record(span)
        assert result is not None
        return result

    def _attempt_metrics(self, error: Exception | None) -> list[dict[str, Any]]:
        """Normalise les tentatives réelles, avec usage et coût par tentative."""
        raw_attempts = getattr(self._inner, "last_attempts", None)
        if hasattr(self._inner, "last_attempts"):
            source = raw_attempts if isinstance(raw_attempts, list) else []
            records = [item for item in source if isinstance(item, dict)]
        else:
            # Client sans journal de tentatives (fakes de test) : une tentative.
            records = [
                {
                    "model": getattr(self._inner, "last_model", None) or self.model,
                    "status": "error" if error is not None else "ok",
                    "error": str(error) if error is not None else None,
                    "error_kind": getattr(error, "kind", None),
                    "usage": getattr(self._inner, "last_usage", None),
                }
            ]

        metrics: list[dict[str, Any]] = []
        for record in records:
            model = record.get("model")
            if not isinstance(model, str) or not model:
                model = self.model
            status = record.get("status")
            if status not in ("ok", "error"):
                status = "error" if record.get("error") else "ok"
            prompt, completion, estimated = self._token_usage(record.get("usage"))
            total = (
                prompt + completion
                if prompt is not None and completion is not None
                else None
            )
            metric: dict[str, Any] = {
                "model": model,
                "status": status,
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": total,
                "usage_estimated": estimated,
                "cost_usd": self._estimate_cost(model, prompt, completion),
            }
            if record.get("error_kind"):
                metric["error_kind"] = str(record["error_kind"])
            if record.get("error"):
                metric["error"] = str(record["error"])
            metrics.append(metric)
        return metrics

    def _token_usage(self, raw_usage: Any) -> tuple[int | None, int | None, bool]:
        if (
            isinstance(raw_usage, dict)
            and _is_token_count(raw_usage.get("prompt_tokens"))
            and _is_token_count(raw_usage.get("completion_tokens"))
        ):
            return (
                raw_usage["prompt_tokens"],
                raw_usage["completion_tokens"],
                False,
            )
        if self._budget is not None and self._principal_id is not None:
            return self._budget.worst_case_tokens, 0, True
        return None, None, True

    def _estimate_cost(
        self, model: str | None, prompt_tokens: int | None, completion: int | None
    ) -> float | None:
        if prompt_tokens is None or completion is None:
            return None
        estimator = getattr(self._inner, "estimate_cost_for_model", None)
        if callable(estimator):
            return estimator(model, prompt_tokens, completion)
        estimator = getattr(self._inner, "estimate_cost", None)
        if callable(estimator):
            return estimator(prompt_tokens, completion)
        return None

    def _observability(self, attempts: list[dict[str, Any]]) -> dict[str, Any]:
        """Corrélation, tentatives et coût estimé — jamais présenté comme mesuré."""
        attributes = _aggregate_usage(attempts)
        attributes["model_attempts"] = [dict(attempt) for attempt in attempts]
        attributes["request_id"] = self._request_id
        attributes["attempt"] = self._attempt
        costs = [attempt.get("cost_usd") for attempt in attempts]
        if attempts and all(cost is not None for cost in costs):
            attributes["cost_usd"] = round(sum(costs), 6)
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

    def _charge_usage(
        self, attempt: dict[str, Any], reservation_date: str | None = None
    ) -> None:
        if self._budget is None or self._principal_id is None:
            return
        prompt = attempt.get("prompt_tokens")
        completion = attempt.get("completion_tokens")
        if not isinstance(prompt, int) or not isinstance(completion, int):
            return
        if reservation_date is None:
            self._budget.record_tokens(
                self._principal_id,
                prompt,
                completion,
                usage_estimated=bool(attempt.get("usage_estimated")),
            )
            return
        self._budget.record_tokens(
            self._principal_id,
            prompt,
            completion,
            usage_estimated=bool(attempt.get("usage_estimated")),
            usage_date=reservation_date,
        )


def _aggregate_usage(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    if not attempts:
        return {
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
            "usage_estimated": True,
        }
    prompts = [attempt.get("prompt_tokens") for attempt in attempts]
    completions = [attempt.get("completion_tokens") for attempt in attempts]
    totals = [attempt.get("total_tokens") for attempt in attempts]
    known = all(isinstance(value, int) for value in prompts + completions)
    total_known = all(isinstance(value, int) for value in totals)
    return {
        "prompt_tokens": sum(prompts) if known else None,
        "completion_tokens": sum(completions) if known else None,
        "total_tokens": sum(totals) if total_known else None,
        "usage_estimated": any(
            bool(attempt.get("usage_estimated")) for attempt in attempts
        ),
    }


def _is_token_count(value: Any) -> bool:
    return type(value) is int and value >= 0
