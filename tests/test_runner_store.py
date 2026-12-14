"""Orchestration et persistance : runner, reprise, spans.

Ces tests couvrent la promesse d'ADR-014 : toute exécution passe par le runner,
donc toute exécution est persistée et tracée.
"""

from __future__ import annotations

import json

import pytest

from agent.core.orchestration import Runner, RunState, RunStatus, RunStore
from agent.core.orchestration.runner import MAX_ATTEMPTS
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.telemetry.span import SpanRecorder
from agent.core.types import SourceUnavailable


class ScriptedStep:
    """Étape pilotée par une liste d'issues, pour tester le runner seul."""

    name = "scripted"

    def __init__(self, outcomes: list[Outcome]) -> None:
        self.outcomes = outcomes
        self.calls = 0

    def run(self, state: RunState) -> StepOutcome:
        self.calls += 1
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        return StepOutcome(state, outcome, message=f"issue {outcome.value}")


def test_run_store_round_trip(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.sqlite3")
    state = RunState(
        question="compare 2017",
        data={"periods": {"base": ["2017-01-01"]}, "capability": {"name": "revenue_comparison"}},
    )
    state.record({"type": "step_started", "step": "x"})

    store.save(state)
    reloaded = store.load(state.run_id)

    assert reloaded is not None
    assert reloaded.question == "compare 2017"
    assert reloaded.data == state.data
    assert reloaded.event_log == state.event_log
    assert reloaded.status is RunStatus.RUNNING

    [summary] = store.list_runs()
    assert summary["run_id"] == state.run_id
    assert summary["question"] == "compare 2017"
    # La supervision doit pouvoir afficher la capacité choisie (constat N4).
    assert summary["capability"] == "revenue_comparison"
    store.close()


def test_store_returns_none_for_unknown_run(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.sqlite3")
    assert store.load("inconnu") is None
    store.close()


def test_runner_fails_on_unknown_step() -> None:
    runner = Runner({}, lambda state: "manquante")
    state = runner.run(RunState())

    assert state.status is RunStatus.FAILED
    assert "Étape inconnue" in (state.error or "")


def test_runner_stops_after_the_retry_budget() -> None:
    step = ScriptedStep([Outcome.RETRY])
    runner = Runner({"scripted": step}, lambda state: "scripted")

    state = runner.run(RunState())

    assert state.status is RunStatus.FAILED
    assert state.attempts["scripted"] == MAX_ATTEMPTS
    assert step.calls == MAX_ATTEMPTS
    assert "budget" in (state.error or "")


def test_runner_stops_on_needs_input_and_persists_the_question(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.sqlite3")
    step = ScriptedStep([Outcome.NEEDS_INPUT])
    runner = Runner({"scripted": step}, lambda state: "scripted", store=store)
    state = runner.run(RunState(question="et le trimestre précédent ?"))

    assert state.status is RunStatus.NEEDS_INPUT
    assert state.pending_question == "issue needs_input"
    assert store.load(state.run_id).status is RunStatus.NEEDS_INPUT
    store.close()


def test_runner_resumes_a_suspended_run(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.sqlite3")

    class AskThenFinish:
        name = "ask"

        def run(self, state: RunState) -> StepOutcome:
            if "answer" not in state.data:
                return StepOutcome(state, Outcome.NEEDS_INPUT, message="Quelle période ?")
            state.data["next"] = None
            return StepOutcome(state)

    runner = Runner({"ask": AskThenFinish()}, lambda s: s.data.get("next", "ask"), store=store)
    first = runner.run(RunState(question="compare"))

    assert first.status is RunStatus.NEEDS_INPUT

    suspended = store.load(first.run_id)
    suspended.data["answer"] = "2017"
    store.save(suspended)

    resumed = runner.resume(first.run_id)
    assert resumed.status is RunStatus.DONE
    assert resumed.pending_question is None
    store.close()


def test_step_exception_is_converted_into_a_failed_run() -> None:
    class Boom:
        name = "boom"

        def run(self, state: RunState) -> StepOutcome:
            raise RuntimeError("panne interne")

    state = Runner({"boom": Boom()}, lambda s: "boom").run(RunState())

    assert state.status is RunStatus.FAILED
    assert "RuntimeError: panne interne" in (state.error or "")


def test_runner_records_run_and_step_spans(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    runner = Runner(
        {"scripted": ScriptedStep([Outcome.CONTINUE])},
        lambda state: None,
        telemetry=recorder,
    )

    # Le routeur renvoie None : l'étape ne s'exécute pas, seul le run est tracé.
    state = runner.run(RunState(question="q"))
    assert state.status is RunStatus.DONE

    runner = Runner(
        {"scripted": ScriptedStep([Outcome.FAILED])},
        lambda state: "scripted",
        telemetry=recorder,
    )
    runner.run(RunState(question="q"))

    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert [line["name"] for line in lines] == ["run", "step.scripted", "run"]
    assert lines[1]["status"] == "failed"
    assert all(line["duration_ms"] is not None for line in lines)
    assert all("question" in line["attributes"] for line in lines if line["name"] == "run")


def test_orchestration_exports_are_stable() -> None:
    from agent.core.orchestration import __all__

    for name in ("Runner", "RunState", "RunStatus", "RunStore", "Step", "StepOutcome"):
        assert name in __all__


def test_runner_classifies_a_source_outage_without_leaking_the_cause() -> None:
    """N5 : une panne de base n'est pas une entrée invalide et ne fuit pas."""

    class BrokenSource:
        name = "query"

        def run(self, state: RunState) -> StepOutcome:
            raise SourceUnavailable("connection to server at 127.0.0.1 failed")

    runner = Runner({"query": BrokenSource()}, lambda state: "query")

    state = runner.run(RunState(question="compare"))

    assert state.status is RunStatus.FAILED
    assert state.data["failure"]["kind"] == "source_unavailable"
    assert "127.0.0.1" not in (state.error or "")
    assert "source de données" in (state.error or "")
