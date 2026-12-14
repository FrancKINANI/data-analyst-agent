"""Boucle d'exécution : routage explicite, budget de tentatives, reprise.

Le runner ne connaît aucune étape par son nom : il reçoit un dictionnaire
d'étapes et une fonction de routage. C'est ce qui rend le multi-agent possible
sans framework — plusieurs étapes spécialisées sont juste plusieurs entrées de
ce dictionnaire (ADR-011).
"""

from __future__ import annotations

from typing import Callable

from agent.core.orchestration.errors import AbortRun
from agent.core.orchestration.state import RunState, RunStatus
from agent.core.orchestration.step import Outcome, Step, StepOutcome
from agent.core.orchestration.store import RunStore
from agent.core.telemetry.span import SpanRecorder
from agent.core.types import SourceUnavailable

Router = Callable[[RunState], str | None]

# ADR-007 : trois tentatives au maximum, jamais de retry sur erreur de validation.
MAX_ATTEMPTS = 3


class Runner:
    """Exécute des étapes jusqu'à terminer, demander une entrée ou échouer."""

    def __init__(
        self,
        steps: dict[str, Step],
        router: Router,
        *,
        store: RunStore | None = None,
        telemetry: SpanRecorder | None = None,
        emit: Callable[[dict], None] | None = None,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        self.steps = steps
        self.router = router
        self.store = store
        self.telemetry = telemetry
        self.emit = emit
        self.max_attempts = max_attempts

    def run(self, state: RunState) -> RunState:
        """Fait avancer un run jusqu'à un état terminal ou une demande d'entrée."""
        run_span = None
        if self.telemetry is not None:
            run_span = self.telemetry.start(
                "run",
                question=state.question,
                request_id=state.data.get("request_id"),
            )

        try:
            self._loop(state)
        except AbortRun as error:
            state.status = RunStatus.FAILED
            state.error = f"{type(error).__name__}: {error}"
            self._event(state, {"type": "failed", "error": state.error})
            raise
        except Exception as error:  # noqa: BLE001 - un run ne doit pas crasher l'API
            state.status = RunStatus.FAILED
            state.error = f"{type(error).__name__}: {error}"
            self._event(state, {"type": "failed", "error": state.error})
        finally:
            # Une clarification n'a de sens que tant que le run l'attend :
            # un run terminé ou échoué ne doit plus afficher de question en attente.
            if state.status in (RunStatus.DONE, RunStatus.FAILED):
                state.pending_question = None
            if run_span is not None and self.telemetry is not None:
                run_span.finish(status=state.status.value)
                self.telemetry.record(run_span)
            self._persist(state)

        return state

    def resume(self, run_id: str) -> RunState:
        """Recharge un run interrompu et le poursuit."""
        if self.store is None:
            raise RuntimeError("Aucun store configuré : impossible de reprendre un run.")
        state = self.store.load(run_id)
        if state is None:
            raise KeyError(f"Run inconnu : {run_id!r}.")
        state.status = RunStatus.RUNNING
        return self.run(state)

    # ------------------------------------------------------------------

    def _loop(self, state: RunState) -> None:
        current = self.router(state)

        while current is not None:
            step = self.steps.get(current)
            if step is None:
                state.status = RunStatus.FAILED
                state.error = f"Étape inconnue : {current!r}."
                self._event(state, {"type": "failed", "error": state.error})
                return

            state.step_index += 1
            self._event(state, {"type": "step_started", "step": current})
            span = self.telemetry.start(f"step.{current}", run_id=state.run_id) if self.telemetry else None

            try:
                outcome = step.run(state)
            except AbortRun:
                if span is not None:
                    span.finish(status="error")
                    self.telemetry.record(span)
                raise
            except Exception as error:  # noqa: BLE001 - remonté comme échec d'étape
                if span is not None:
                    span.finish(status="error", error=str(error))
                    self.telemetry.record(span)
                state.status = RunStatus.FAILED
                if isinstance(error, SourceUnavailable):
                    # Erreur de dépendance : le client reçoit un message sûr, la
                    # cause technique reste dans le span et les journaux.
                    state.data["failure"] = {"kind": "source_unavailable", "step": current}
                    state.error = f"{current} : la source de données n'a pas répondu."
                else:
                    state.error = f"{current}: {type(error).__name__}: {error}"
                self._event(state, {"type": "failed", "step": current, "error": state.error})
                return

            if span is not None:
                span.finish(status=outcome.outcome.value, **(outcome.attributes or {}))
                self.telemetry.record(span)

            state = outcome.state
            self._event(
                state,
                {
                    "type": "step_finished",
                    "step": current,
                    "outcome": outcome.outcome.value,
                    **({"message": outcome.message} if outcome.message else {}),
                },
            )

            if outcome.outcome is Outcome.RETRY:
                used = state.attempts.get(current, 0) + 1
                state.attempts[current] = used
                if used >= self.max_attempts:
                    state.status = RunStatus.FAILED
                    state.error = (
                        f"{current} : budget de {self.max_attempts} tentatives épuisé"
                        + (f" ({outcome.message})" if outcome.message else "")
                    )
                    self._event(state, {"type": "failed", "step": current, "error": state.error})
                    return
                self._persist(state)
                continue

            if outcome.outcome is Outcome.NEEDS_INPUT:
                state.status = RunStatus.NEEDS_INPUT
                state.pending_question = outcome.message
                self._persist(state)
                return

            if outcome.outcome is Outcome.FAILED:
                state.status = RunStatus.FAILED
                state.error = outcome.message or f"Étape {current} en échec."
                self._persist(state)
                return

            current = self.router(state)

        state.status = RunStatus.DONE

    def _event(self, state: RunState, event: dict) -> None:
        state.record(event)
        if self.emit is not None:
            self.emit(event)

    def _persist(self, state: RunState) -> None:
        if self.store is not None:
            self.store.save(state)
