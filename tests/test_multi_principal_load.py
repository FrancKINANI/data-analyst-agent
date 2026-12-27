"""D4 : charge soutenue multi-principaux contre le vrai fournisseur.

Quatre principaux exécutent plusieurs appels réels en parallèle sur un même
budget SQLite partagé, en créant un budget, un client et une trace par appel
(comme l'API). Le test vérifie que :

- chaque principal ne compte que ses propres appels et jetons ;
- le nombre d'appels débités égale le nombre de tentatives fournisseur réelles ;
- l'usage rapporté est ventilé sans croisement et rien n'est estimé ;
- les traces sont rattachées au bon principal.

Les essais réels sont verrouillés derrière `-m llm` et ignorés sans clé.
Archive locale facultative : `D4_LOAD_EVIDENCE_DIR`.
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from agent.core.llm import OpenAICompatibleLLM
from agent.core.llm.base import LLMConfig, LLMNotConfigured
from agent.core.llm.tracing import TracedLLM
from agent.core.telemetry.span import SpanRecorder
from api.budget import DailyUsageBudget

pytestmark = pytest.mark.llm

PRINCIPALS = [f"charge-principal-{index}" for index in range(4)]
CALLS_PER_PRINCIPAL = 4
CALL_LIMIT = 6
TOKEN_LIMIT = 100_000
WORST_CASE_TOKENS = 8_192


@pytest.fixture(scope="module")
def load_config() -> LLMConfig:
    try:
        config = LLMConfig.from_env()
    except LLMNotConfigured as error:
        pytest.skip(str(error))
    # Le repli est écarté : on mesure le principal, une tentative par appel.
    return replace(config, fallback_model=None)


def _attempt_tokens(attempt: dict[str, Any]) -> int:
    usage = attempt.get("usage")
    if not isinstance(usage, dict):
        return 0
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    if type(prompt) is not int or type(completion) is not int:
        return 0
    return prompt + completion


def test_sustained_concurrent_principals_keep_counters_and_tokens_isolated(
    load_config: LLMConfig, tmp_path: Path
) -> None:
    db_path = tmp_path / "budget.sqlite3"
    spans_path = tmp_path / "spans.jsonl"
    # Initialise le schéma une fois avant la course des threads.
    DailyUsageBudget(
        db_path,
        daily_call_limit=CALL_LIMIT,
        daily_token_limit=TOKEN_LIMIT,
        worst_case_tokens=WORST_CASE_TOKENS,
    )

    def work(principal: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for index in range(CALLS_PER_PRINCIPAL):
            budget = DailyUsageBudget(
                db_path,
                daily_call_limit=CALL_LIMIT,
                daily_token_limit=TOKEN_LIMIT,
                worst_case_tokens=WORST_CASE_TOKENS,
            )
            recorder = SpanRecorder(spans_path)
            client = OpenAICompatibleLLM(load_config)
            traced = TracedLLM(
                client,
                recorder,
                run_id=f"{principal}-{index}",
                budget=budget,
                principal_id=principal,
                request_id=f"{principal}-{index}",
                attempt=1,
            )
            started = time.perf_counter()
            try:
                response = traced.complete_json(
                    'Réponds uniquement avec un objet JSON {"ok": true}.',
                    f"Appel {index + 1} de la charge concurrente {principal}.",
                )
                error = None
            except Exception as exc:  # noqa: BLE001 - archivé puis vérifié
                response = None
                error = f"{type(exc).__name__}: {exc}"
            results.append(
                {
                    "principal": principal,
                    "call_index": index + 1,
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                    "response": response,
                    "error": error,
                    "last_model": client.last_model,
                    "fallback_used": client.last_fallback_used,
                    "attempts": list(client.last_attempts),
                }
            )
        return results

    with ThreadPoolExecutor(max_workers=len(PRINCIPALS)) as executor:
        per_principal = list(executor.map(work, PRINCIPALS))
    results = [item for group in per_principal for item in group]

    budget = DailyUsageBudget(
        db_path,
        daily_call_limit=CALL_LIMIT,
        daily_token_limit=TOKEN_LIMIT,
        worst_case_tokens=WORST_CASE_TOKENS,
    )
    snapshots = {principal: budget.snapshot(principal) for principal in PRINCIPALS}
    spans = [
        json.loads(line)
        for line in spans_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    total_attempts = sum(len(item["attempts"]) for item in results)
    total_reported = sum(
        snapshot["tokens_reported"] for snapshot in snapshots.values()
    )
    reported_by_call = sum(
        sum(_attempt_tokens(attempt) for attempt in item["attempts"])
        for item in results
    )

    errors = [item["error"] for item in results if item["error"]]
    failures: list[str] = []
    if errors:
        failures.append(f"erreurs fournisseur : {errors[:3]}")
    if any(item["response"] != {"ok": True} for item in results):
        failures.append("réponse JSON inattendue")
    if any(item["fallback_used"] for item in results):
        failures.append("repli inattendu")
    if any(len(item["attempts"]) != 1 for item in results):
        failures.append("une tentative par appel attendue")
    for principal in PRINCIPALS:
        snapshot = snapshots[principal]
        if snapshot["calls"] != CALLS_PER_PRINCIPAL:
            failures.append(
                f"{principal}: calls={snapshot['calls']} != {CALLS_PER_PRINCIPAL}"
            )
        if snapshot["tokens_estimated"] != 0:
            failures.append(f"{principal}: jetons estimés inattendus")
        expected_tokens = sum(
            sum(_attempt_tokens(attempt) for attempt in item["attempts"])
            for item in results
            if item["principal"] == principal
        )
        if snapshot["tokens_reported"] != expected_tokens:
            failures.append(
                f"{principal}: tokens_reported={snapshot['tokens_reported']} "
                f"!= {expected_tokens}"
            )
        if snapshot["remaining"]["calls"] != CALL_LIMIT - CALLS_PER_PRINCIPAL:
            failures.append(f"{principal}: restant d'appels incohérent")
    if total_reported != reported_by_call:
        failures.append(
            f"total des jetons ventilés {total_reported} != usage rapporté {reported_by_call}"
        )
    if any(span["attributes"].get("cost_usd") is not None for span in spans):
        # Sans tarifs configurés, aucun coût n'est inventé.
        if load_config.price_input_per_m is None:
            failures.append("coût USD inventé sans tarif configuré")
    if len(spans) != total_attempts:
        failures.append(f"spans={len(spans)} != tentatives={total_attempts}")
    span_principals = {
        principal
        for principal in PRINCIPALS
        if any(
            span["attributes"].get("principal_id") == principal
            for span in spans
        )
    }
    if span_principals != set(PRINCIPALS):
        failures.append("span manquante ou mal rattachée à un principal")

    archive_dir = os.environ.get("D4_LOAD_EVIDENCE_DIR", "").strip()
    if archive_dir:
        target = Path(archive_dir)
        target.mkdir(parents=True, exist_ok=True)
        (target / "result.json").write_text(
            json.dumps(
                {
                    "model": load_config.model,
                    "principals": PRINCIPALS,
                    "calls_per_principal": CALLS_PER_PRINCIPAL,
                    "snapshots": snapshots,
                    "results": results,
                    "failures": failures,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    assert not failures, "\n".join(failures)
