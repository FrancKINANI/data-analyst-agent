"""Stabilité des suivis temporels relatifs (D1, feature 004) avec le vrai modèle.

Deux couches sont mesurées séparément, sans les mélanger :

- le **résolveur déterministe** (`resolve_temporal_followup`) est couvert par
  `tests/test_temporal.py`, sans réseau, y compris bornes mensuelles/annuelles,
  années bissextiles, ambiguïtés, changements de dimension et isolation ;
- le **repli LLM** est mesuré ici sur des formulations volontairement hors du
  jeu reconnu par le résolveur déterministe (`detect_shift(...) is None`).

Le harnais compare les périodes finales, la capacité, le filtre et l'axe
attendus ; il ne note pas la qualité rédactionnelle de la réécriture. Chaque
essai est répété trois fois. Les essais `llm` ne tournent que sur demande avec
une clé fournisseur : la CI, sans clé, les ignore via la fixture.

Archive locale facultative : définir `FOLLOWUP_EVIDENCE_DIR` pour écrire un JSON
par scénario. Les réponses brutes du modèle (JSON analysé + usage rapporté) y
sont conservées ; aucune clé ni en-tête d'authentification n'est enregistrée.
Le client réel bascule sur `LLM_FALLBACK_MODEL` (défaut
`nvidia/nemotron-3.5-lightning-30b-a3b`) si le modèle principal est
indisponible ; chaque essai consigne le modèle réellement utilisé et les échecs
d'accessibilité du modèle principal.
"""

from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path
from typing import Any

import pytest

from agent.core.llm import OpenAICompatibleLLM
from agent.core.llm.base import LLMConfig, LLMNotConfigured
from agent.core.orchestration import Runner
from agent.core.orchestration.state import RunState
from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
from agent.packs.olist.workflows.resolve_followup import FollowupResolutionStep
from agent.packs.olist.workflows.temporal import TemporalFollowupStep, detect_shift

pytestmark = pytest.mark.llm

# La matrice historique utilise 3 répétitions. Une campagne de fumée peut
# réduire ce nombre explicitement sans modifier les défauts documentés.
REPETITIONS = int(os.environ.get("FOLLOWUP_REPETITIONS", "3"))
if REPETITIONS < 1:
    raise ValueError("FOLLOWUP_REPETITIONS doit être un entier positif.")

CONTEXTS: dict[str, dict[str, Any]] = {
    "quarter_2017_2018": {
        "initial_question": "compare le revenu du T1 2017 et du T1 2018",
        "base": ["2017-01-01", "2017-03-31"],
        "current": ["2018-01-01", "2018-03-31"],
        "status_filter": None,
    },
    "quarter_2018": {
        "initial_question": "compare le revenu du T1 2018 et du T2 2018",
        "base": ["2018-01-01", "2018-03-31"],
        "current": ["2018-04-01", "2018-06-30"],
        "status_filter": None,
    },
    "month_2018": {
        "initial_question": "compare le revenu de janvier 2018 et de février 2018",
        "base": ["2018-01-01", "2018-01-31"],
        "current": ["2018-02-01", "2018-02-28"],
        "status_filter": None,
    },
}


def _scenario(
    scenario_id: str,
    context: str,
    offset: str,
    followups: list[tuple[str, str]],
    expected_base: list[str] | None,
    expected_current: list[str] | None,
    *,
    expect_clarification: bool = False,
) -> dict[str, Any]:
    return {
        "id": scenario_id,
        "context": context,
        "offset": offset,
        "followups": followups,
        "expected_base": expected_base,
        "expected_current": expected_current,
        "expect_clarification": expect_clarification,
    }


SCENARIOS: list[dict[str, Any]] = [
    # Cohorte historique conservée telle quelle : 3 formulations × 3 essais.
    _scenario(
        "baseline_quarter_offset",
        "quarter_2017_2018",
        "quarter:-3",
        [
            ("a_plus_tot", "et un trimestre plus tôt ?"),
            ("b_en_reculant", "et en reculant d'un trimestre ?"),
            ("c_un_trimestre_avant", "et la même comparaison un trimestre avant ?"),
        ],
        ["2016-10-01", "2016-12-31"],
        ["2017-10-01", "2017-12-31"],
    ),
    _scenario(
        "month_offset_from_quarter",
        "quarter_2017_2018",
        "month:-1",
        [
            ("a_un_mois_plus_tot", "et un mois plus tôt ?"),
            ("b_en_reculant_mois", "et en reculant d'un mois ?"),
        ],
        ["2016-12-01", "2017-02-28"],
        ["2017-12-01", "2018-02-28"],
    ),
    _scenario(
        "year_offset_from_quarter_2018",
        "quarter_2018",
        "year:-12",
        [
            ("a_un_an_plus_tot", "et un an plus tôt ?"),
            ("b_en_reculant_an", "et en reculant d'un an ?"),
        ],
        ["2017-01-01", "2017-03-31"],
        ["2017-04-01", "2017-06-30"],
    ),
    _scenario(
        "month_offset_crossing_year_from_month",
        "month_2018",
        "month:-1",
        [
            ("a_un_mois_plus_tot", "et un mois plus tôt ?"),
            ("b_en_reculant_mois", "et en reculant d'un mois ?"),
        ],
        ["2017-12-01", "2017-12-31"],
        ["2018-01-01", "2018-01-31"],
    ),
    _scenario(
        "year_offset_from_month_2018",
        "month_2018",
        "year:-12",
        [
            ("a_un_an_plus_tot", "et un an plus tôt ?"),
            ("b_en_reculant_an", "et en reculant d'un an ?"),
        ],
        ["2017-01-01", "2017-01-31"],
        ["2017-02-01", "2017-02-28"],
    ),
    _scenario(
        "ambiguous_period_reference",
        "quarter_2017_2018",
        "ambiguous",
        [("a_celle_d_avant", "et celle d'avant ?")],
        None,
        None,
        expect_clarification=True,
    ),
]


class RecordingLLM:
    """Délègue au client réel et conserve réponses JSON, usage et durée.

    Seuls les objets JSON renvoyés et les mesures sont archivés : pas de clé,
    pas d'en-tête HTTP, pas de corps brut susceptible de contenir un secret.
    """

    def __init__(self, inner: OpenAICompatibleLLM, config: LLMConfig) -> None:
        self._inner = inner
        self.config = config
        self.calls: list[dict[str, Any]] = []

    @property
    def model(self) -> str:
        return self._inner.model

    def _attempts(self) -> list[dict[str, Any]]:
        """Photographie les tentatives fournisseur réelles (D4)."""
        raw = getattr(self._inner, "last_attempts", [])
        return copy.deepcopy(raw) if isinstance(raw, list) else []

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            response = self._inner.complete_json(system, user)
        except Exception as error:  # noqa: BLE001 - l'erreur est archivée puis relevée
            self.calls.append(
                {
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                    "model": getattr(self._inner, "last_model", None),
                    "fallback_used": bool(
                        getattr(self._inner, "last_fallback_used", False)
                    ),
                    "attempt_errors": list(
                        getattr(self._inner, "last_attempt_errors", []) or []
                    ),
                    "attempts": self._attempts(),
                    "response": None,
                    "usage": None,
                    "error": f"{type(error).__name__}: {error}",
                }
            )
            raise
        usage = getattr(self._inner, "last_usage", None)
        self.calls.append(
            {
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "model": getattr(self._inner, "last_model", None),
                "fallback_used": bool(
                    getattr(self._inner, "last_fallback_used", False)
                ),
                "attempt_errors": list(
                    getattr(self._inner, "last_attempt_errors", []) or []
                ),
                "attempts": self._attempts(),
                "response": response,
                "usage": dict(usage) if isinstance(usage, dict) else None,
                "error": None,
            }
        )
        return response


@pytest.fixture(scope="module")
def real_config() -> LLMConfig:
    try:
        return LLMConfig.from_env()
    except LLMNotConfigured as error:
        pytest.skip(str(error))


def _context_history(context_id: str) -> list[dict[str, Any]]:
    context = CONTEXTS[context_id]
    return [
        {
            "index": 1,
            "question": context["initial_question"],
            "rewritten_question": None,
            "periods": {
                "base": list(context["base"]),
                "current": list(context["current"]),
                "status_filter": context["status_filter"],
            },
            "result": {
                "capability": "revenue_comparison",
                "metric": "revenue",
                "currency": "BRL",
            },
            "run_id": "harness-context",
        }
    ]


def _usage_summary(calls: list[dict[str, Any]]) -> dict[str, Any]:
    prompt_tokens = 0
    completion_tokens = 0
    reported_calls = 0
    missing_calls = 0
    for call in calls:
        usage = call.get("usage")
        if not isinstance(usage, dict):
            missing_calls += 1
            continue
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if type(prompt) is int and type(completion) is int:
            prompt_tokens += prompt
            completion_tokens += completion
            reported_calls += 1
        else:
            missing_calls += 1
    return {
        "reported_calls": reported_calls,
        "calls_without_reported_usage": missing_calls,
        "prompt_tokens_reported": prompt_tokens,
        "completion_tokens_reported": completion_tokens,
        "total_tokens_reported": prompt_tokens + completion_tokens,
    }


def _run_trial(
    scenario: dict[str, Any],
    slug: str,
    followup: str,
    repetition: int,
    config: LLMConfig,
) -> dict[str, Any]:
    context = CONTEXTS[scenario["context"]]
    history = copy.deepcopy(_context_history(scenario["context"]))
    recorder = RecordingLLM(OpenAICompatibleLLM(config), config)
    state = RunState(question=followup, data={"history": history})
    steps = {
        "resolve_temporal_followup": TemporalFollowupStep(next_step="resolve_followup"),
        "resolve_followup": FollowupResolutionStep(llm=recorder),
        "interpret_question": QuestionInterpreterStep(llm=recorder),
    }

    def router(current: RunState) -> str | None:
        name = current.data.get("next", "resolve_temporal_followup")
        return name if name in steps else None

    started = time.perf_counter()
    # Même boucle et même budget de tentatives (ADR-007) que l'API : les
    # erreurs transitoires sont mesurées, pas sautées par le harnais.
    state = Runner(steps, router).run(state)
    latency_ms = round((time.perf_counter() - started) * 1000)

    deterministic = bool(
        (state.data.get("interpretation") or {}).get("deterministic")
    )
    path = "deterministic" if deterministic else "llm_fallback"
    periods = state.data.get("periods") or {}
    base = periods.get("base") if isinstance(periods, dict) else None
    current = periods.get("current") if isinstance(periods, dict) else None
    observed = {
        "base": list(base) if isinstance(base, (list, tuple)) else None,
        "current": list(current) if isinstance(current, (list, tuple)) else None,
        "status_filter": periods.get("status_filter")
        if isinstance(periods, dict)
        else None,
        "dimension": periods.get("dimension") if isinstance(periods, dict) else None,
    }
    capability = (state.data.get("capability") or {}).get("name")
    status = state.status.value
    failure = state.data.get("failure") if isinstance(state.data.get("failure"), dict) else {}
    failure_kind = failure.get("kind")

    errors = [call["error"] for call in recorder.calls if call["error"]]
    if state.error:
        errors.append(str(state.error))

    expected_base = scenario["expected_base"]
    expected_current = scenario["expected_current"]
    if scenario["expect_clarification"]:
        if status == "needs_input" and not periods:
            verdict = "correct"
        elif status == "failed":
            verdict = f"failed:{failure_kind or 'run_failed'}"
        else:
            verdict = "clarification_not_requested"
    elif status == "needs_input":
        verdict = "unexpected_clarification"
    elif status == "failed":
        verdict = f"failed:{failure_kind or 'run_failed'}"
    elif status != "done":
        verdict = f"unexpected_status:{status}"
    elif observed["base"] != expected_base or observed["current"] != expected_current:
        verdict = "wrong_periods"
    elif capability != "revenue_comparison":
        verdict = "capability_changed"
    elif observed["status_filter"] != context["status_filter"]:
        verdict = "filter_changed"
    elif observed["dimension"] is not None:
        verdict = "dimension_changed"
    else:
        verdict = "correct"

    if scenario["expect_clarification"]:
        expected = {"clarification": True}
    else:
        expected = {
            "base": expected_base,
            "current": expected_current,
            "capability": "revenue_comparison",
            "status_filter": context["status_filter"],
            "dimension": None,
        }

    attempts = dict(state.attempts)
    models_used = sorted(
        {
            call["model"]
            for call in recorder.calls
            if isinstance(call.get("model"), str) and call["model"]
        }
    )
    fallback_used = any(bool(call.get("fallback_used")) for call in recorder.calls)
    model_attempt_errors = [
        item
        for call in recorder.calls
        for item in call.get("attempt_errors", [])
        if isinstance(item, dict)
    ]
    return {
        "scenario_id": scenario["id"],
        "context_id": scenario["context"],
        "initial_question": context["initial_question"],
        "offset": scenario["offset"],
        "formulation": slug,
        "followup": followup,
        "repetition": repetition,
        "expected": expected,
        "actual": {
            "status": status,
            "pending_question": state.pending_question,
            "periods": observed,
            "capability": capability,
            "rewritten_question": state.data.get("rewritten_question"),
        },
        "execution_path": path,
        "deterministic_detected": detect_shift(followup) is not None,
        "verdict": verdict,
        "failure_kind": failure_kind,
        "model": config.model,
        "models_used": models_used,
        "fallback_used": fallback_used,
        "model_attempt_errors": model_attempt_errors,
        "configuration": {
            "provider": "OpenAICompatibleLLM",
            "model": config.model,
            "fallback_model": config.fallback_model,
            "temperature": config.temperature,
            "timeout_s": config.timeout_s,
            "fallback_timeout_s": config.fallback_timeout_s,
            "price_input_per_m": config.price_input_per_m,
            "price_output_per_m": config.price_output_per_m,
            "fallback_price_input_per_m": config.fallback_price_input_per_m,
            "fallback_price_output_per_m": config.fallback_price_output_per_m,
        },
        "latency_ms": latency_ms,
        "usage": {
            **_usage_summary(recorder.calls),
            "calls": [
                {
                    "duration_ms": call["duration_ms"],
                    "model": call.get("model"),
                    "fallback_used": call.get("fallback_used", False),
                    "attempt_errors": call.get("attempt_errors", []),
                    "attempts": call.get("attempts", []),
                    "usage": call["usage"],
                    "error": call["error"],
                    "response": call["response"],
                }
                for call in recorder.calls
            ],
        },
        "errors": errors,
        "attempts": attempts,
        "attempted_calls": len(recorder.calls),
        # `state.attempts` compte les réessais déjà déclenchés par étape
        # (`Runner` incrémente avant chaque nouvelle tentative).
        "retries": sum(attempts.values()),
    }


def _archive(name: str, trials: list[dict[str, Any]]) -> None:
    directory = os.environ.get("FOLLOWUP_EVIDENCE_DIR", "").strip()
    if not directory:
        return
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{name}.json").write_text(
        json.dumps(trials, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _summary(trials: list[dict[str, Any]]) -> str:
    lines = []
    for trial in trials:
        actual = trial["actual"]
        periods = actual["periods"]
        if periods.get("base") or periods.get("current"):
            shown = f"{periods.get('base')} / {periods.get('current')}"
        else:
            shown = actual.get("pending_question") or actual["status"]
        lines.append(
            f"{trial['scenario_id']:<36} {trial['formulation']:<22} "
            f"#{trial['repetition']} {trial['verdict']:<30} {shown} "
            f"| {actual['rewritten_question']}"
        )
    return "\n".join(lines)


def _run_scenario(
    scenario: dict[str, Any], config: LLMConfig
) -> list[dict[str, Any]]:
    trials = []
    for slug, followup in scenario["followups"]:
        # Le scénario d'ambiguïté est désormais reconnu par le garde
        # déterministe (`celle d'avant` → statut ambigu) : on vérifie la
        # clarification demandée, sans appel modèle. Les autres formulations
        # doivent rester hors du résolveur pour mesurer le repli LLM.
        if not scenario["expect_clarification"]:
            assert detect_shift(followup) is None, (
                f"La formulation {followup!r} doit rester hors du résolveur "
                "déterministe pour mesurer le repli LLM."
            )
        for repetition in range(1, REPETITIONS + 1):
            trials.append(_run_trial(scenario, slug, followup, repetition, config))
    return trials


def test_relative_followup_is_stable_across_three_formulations(real_config) -> None:
    """Cohorte historique : 3 formulations × 3 essais sur le trimestre."""
    scenario = SCENARIOS[0]
    trials = _run_scenario(scenario, real_config)
    _archive("baseline-quarter", trials)

    failures = [trial for trial in trials if trial["verdict"] != "correct"]
    summary = _summary(trials)
    print("\n" + summary)
    assert not failures, (
        f"{len(failures)}/{len(trials)} suivis relatifs incorrects :\n{summary}"
    )


def test_temporal_followup_matrix_is_stable_with_real_provider(real_config) -> None:
    """Matrice mois/année, contextes trimestre/mois, bornes d'année."""
    scenarios = [scenario for scenario in SCENARIOS[1:] if not scenario["expect_clarification"]]
    trials = []
    for scenario in scenarios:
        trials.extend(_run_scenario(scenario, real_config))
    _archive("expanded-matrix", trials)

    failures = [trial for trial in trials if trial["verdict"] != "correct"]
    summary = _summary(trials)
    print("\n" + summary)
    assert not failures, (
        f"{len(failures)}/{len(trials)} suivis de la matrice incorrects :\n{summary}"
    )


def test_ambiguous_followup_requests_clarification_with_real_provider(
    real_config,
) -> None:
    scenario = SCENARIOS[-1]
    trials = _run_scenario(scenario, real_config)
    _archive("ambiguous", trials)

    failures = [trial for trial in trials if trial["verdict"] != "correct"]
    summary = _summary(trials)
    print("\n" + summary)
    assert not failures, (
        f"{len(failures)}/{len(trials)} suivis ambigus n'ont pas demandé de "
        f"clarification :\n{summary}"
    )
