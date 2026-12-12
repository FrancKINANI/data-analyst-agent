"""Évaluation de bout en bout avec le vrai modèle : latence, tokens, coût.

Ces tests ne tournent **que** sur demande explicite (`-m llm`) avec une clé
`LLM_API_KEY` et une base `OLIST_TEST_DSN`. La CI, qui n'a ni l'une ni l'autre,
les ignore : aucun appel réseau payant n'est déclenché par un push.

Ce que l'on mesure, par question de référence :

  - la **latence de bout en bout** : interprétation par le modèle + parcours
    analytique + SQL ;
  - la **consommation** renvoyée par le fournisseur (prompt/completion/total) ;
  - le **coût estimé**, uniquement si les tarifs sont fournis
    (`LLM_PRICE_INPUT_PER_1M`, `LLM_PRICE_OUTPUT_PER_1M`, en dollars). Sans
    tarif, le coût vaut null : on ne l'invente pas.

Le rapport est écrit dans `data/llm_evaluation.json` et résumé sur stdout.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import pytest

from agent.core.llm import OpenAICompatibleLLM
from agent.core.llm.base import LLMNotConfigured
from agent.packs.olist.workflows.interpret_question import (
    Clarification,
    PeriodsRequest,
    interpret_question,
)
from agent.packs.olist.workflows.revenue_change import compare_revenue_periods
from agent.packs.olist.workflows.revenue_drivers import compare_revenue_drivers

pytestmark = [pytest.mark.llm, pytest.mark.db]

TOLERANCE = 0.01
LATENCY_MS = float(os.environ.get("LLM_EVAL_LATENCY_MS", "30000"))
REPORT_PATH = Path("data/llm_evaluation.json")

CASES = [
    {
        "id": "comparison_q1_2017_2018",
        "question": "compare le revenu du T1 2017 et du T1 2018",
        "dimension": None,
        "base": ("2017-01-01", "2017-03-31"),
        "current": ("2018-01-01", "2018-03-31"),
    },
    {
        "id": "drivers_category_q1",
        "question": (
            "quelles catégories de produits expliquent la variation du revenu "
            "entre le T1 2017 et le T1 2018 ?"
        ),
        "dimension": "category",
        "base": ("2017-01-01", "2017-03-31"),
        "current": ("2018-01-01", "2018-03-31"),
    },
    {
        "id": "drivers_state_q1",
        "question": (
            "quels États expliquent la variation du revenu entre le T1 2017 "
            "et le T1 2018 ?"
        ),
        "dimension": "customer_state",
        "base": ("2017-01-01", "2017-03-31"),
        "current": ("2018-01-01", "2018-03-31"),
    },
]


@pytest.fixture(scope="module")
def real_llm():
    try:
        return OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        pytest.skip(str(error))


def _revenue(dsn: str, start: str, end: str) -> float:
    import psycopg

    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT coalesce(sum(i.price), 0) "
            "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
            f"WHERE o.purchase_ts >= '{start}'::timestamp "
            f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
            "AND o.status NOT IN ('canceled', 'unavailable')"
        ).fetchone()
    return float(rows[0] or 0)


def _cost(usage: dict[str, Any] | None) -> dict[str, Any]:
    input_price = os.environ.get("LLM_PRICE_INPUT_PER_1M", "").strip()
    output_price = os.environ.get("LLM_PRICE_OUTPUT_PER_1M", "").strip()
    pricing = bool(input_price and output_price)
    prompt = int((usage or {}).get("prompt_tokens") or 0)
    completion = int((usage or {}).get("completion_tokens") or 0)
    total_cost = None
    if pricing:
        total_cost = round(
            prompt / 1_000_000 * float(input_price)
            + completion / 1_000_000 * float(output_price),
            6,
        )
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": int((usage or {}).get("total_tokens") or prompt + completion),
        "pricing_configured": pricing,
        "cost_usd": total_cost,
    }


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_end_to_end_cost_and_latency(case, real_llm, olist_dsn) -> None:
    started = time.perf_counter()
    parsed = interpret_question(case["question"], real_llm)
    if isinstance(parsed, Clarification):
        pytest.fail(f"Le modèle a demandé une clarification : {parsed.question}")

    assert isinstance(parsed, PeriodsRequest)
    assert parsed.capability == (
        "revenue_comparison" if case["dimension"] is None else "revenue_drivers"
    )
    (base_start, base_end) = case["base"]
    (current_start, current_end) = case["current"]
    assert parsed.base_start.isoformat() == base_start
    assert parsed.base_end.isoformat() == base_end
    assert parsed.current_start.isoformat() == current_start
    assert parsed.current_end.isoformat() == current_end

    if case["dimension"] is None:
        result = compare_revenue_periods(
            base_start, base_end, current_start, current_end, dsn=olist_dsn
        )
        measurement: dict[str, Any] = {
            "base": result.base.comparable_revenue,
            "current": result.current.comparable_revenue,
            "reconciled": None,
        }
    else:
        assert parsed.dimension == case["dimension"]
        drivers = compare_revenue_drivers(
            base_start,
            base_end,
            current_start,
            current_end,
            dimension=parsed.dimension or "category",
            top=50,
            dsn=olist_dsn,
        )
        result = drivers
        measurement = {
            "base": drivers.decomposition.base_total,
            "current": drivers.decomposition.current_total,
            "reconciled": drivers.decomposition.reconciled,
        }
        assert drivers.decomposition.reconciled is True

    elapsed_ms = (time.perf_counter() - started) * 1000
    expected_base = _revenue(olist_dsn, base_start, base_end)
    expected_current = _revenue(olist_dsn, current_start, current_end)
    assert measurement["base"] == pytest.approx(expected_base, abs=TOLERANCE)
    assert measurement["current"] == pytest.approx(expected_current, abs=TOLERANCE)
    assert elapsed_ms <= LATENCY_MS, (
        f"{case['id']} : latence {elapsed_ms:.0f} ms > {LATENCY_MS:.0f} ms"
    )

    usage = _cost(getattr(real_llm, "last_usage", None))
    assert usage["total_tokens"] > 0, "le fournisseur n'a pas renvoyé de consommation"

    report = {
        "model": getattr(real_llm, "model", "inconnu"),
        "case": case["id"],
        "question": case["question"],
        "dimension": case["dimension"],
        "latency_ms": round(elapsed_ms, 1),
        **usage,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))
