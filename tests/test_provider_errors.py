"""FR-02 / FR-06 : erreurs fournisseur normalisées et usage honnête."""

from __future__ import annotations

import sqlite3

import pytest

from agent.core.llm.base import (
    LLMAuthError,
    LLMInvalidResponse,
    LLMTimeout,
    LLMUnavailable,
)
from api.budget import BudgetExceeded, DailyUsageBudget


@pytest.mark.parametrize(
    ("error", "status", "calls"),
    [
        (LLMUnavailable("fournisseur en 500"), 503, 3),
        (LLMTimeout("pas de réponse"), 504, 3),
        (LLMInvalidResponse("pas de JSON"), 502, 1),
        (LLMAuthError("clé refusée"), 502, 1),
    ],
)
def test_provider_failures_get_their_own_status(
    api, monkeypatch, make_llm, error, status, calls
) -> None:
    fake = make_llm(error=error)
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask", json={"question": "compare le revenu du T1 2017 et du T1 2018"}
    )

    assert response.status_code == status, response.text
    assert len(fake.calls) == calls, "seule une panne transitoire est rejouée"
    body = response.json()
    assert str(error) in body["detail"]
    assert "sk-" not in response.text and "Bearer" not in response.text
    assert response.headers.get("X-Request-ID")


def test_validation_failure_stays_422(api) -> None:
    response = api.post("/api/ask", json={"question": "a"})
    assert response.status_code == 422


def test_usage_endpoint_exposes_limits_without_estimating(tmp_path) -> None:
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=1000,
        worst_case_tokens=100,
    )
    budget.reserve_call("alice")
    budget.record_tokens("alice", 100, 40, usage_estimated=True)
    budget.record_tokens("alice", 20, 10, usage_estimated=False)

    snapshot = budget.snapshot("alice")

    assert snapshot["calls"] == 1
    assert snapshot["tokens_total"] == 170
    assert snapshot["tokens_estimated"] == 140
    assert snapshot["tokens_reported"] == 30
    assert snapshot["limits"] == {"calls": 10, "tokens": 1000}
    assert snapshot["remaining"] == {"calls": 9, "tokens": 830}


def test_usage_endpoint_is_served(api) -> None:
    payload = api.get("/api/usage").json()

    assert payload["calls"] >= 0
    assert payload["tokens_reported"] >= 0
    assert payload["tokens_estimated"] >= 0
    assert payload["limits"]["tokens"] > 0


def test_concurrent_call_reservations_do_not_exceed_the_daily_limit(
    tmp_path,
) -> None:
    """D4 : la réservation d'appel est atomique sous concurrence locale."""
    from concurrent.futures import ThreadPoolExecutor

    from api.budget import BudgetExceeded

    db = tmp_path / "budget.sqlite3"
    DailyUsageBudget(
        db,
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=100,
    )

    def reserve(_index: int) -> str:
        budget = DailyUsageBudget(
            db,
            daily_call_limit=10,
            daily_token_limit=100_000,
            worst_case_tokens=100,
        )
        try:
            budget.reserve_call("alice")
        except BudgetExceeded:
            return "blocked"
        return "ok"

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(reserve, range(40)))

    assert results.count("ok") == 10
    assert results.count("blocked") == 30
    snapshot = DailyUsageBudget(
        db,
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=100,
    ).snapshot("alice")
    assert snapshot["calls"] == 10
    assert snapshot["remaining"]["calls"] == 0


def test_concurrent_principals_have_isolated_quotas_and_token_accounting(
    tmp_path,
) -> None:
    """D4 : des principals concurrents ne partagent ni appels ni jetons."""
    from concurrent.futures import ThreadPoolExecutor

    from api.budget import BudgetExceeded

    db = tmp_path / "budget.sqlite3"
    DailyUsageBudget(
        db,
        daily_call_limit=5,
        daily_token_limit=100_000,
        worst_case_tokens=100,
    )
    principals = [f"principal-{index}" for index in range(4)]

    def work(index: int) -> tuple[str, str]:
        principal = principals[index % len(principals)]
        budget = DailyUsageBudget(
            db,
            daily_call_limit=5,
            daily_token_limit=100_000,
            worst_case_tokens=100,
        )
        try:
            budget.reserve_call(principal)
        except BudgetExceeded:
            return principal, "blocked"
        budget.record_tokens(principal, 10, 5, usage_estimated=False)
        return principal, "ok"

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(work, range(40)))

    assert results.count(("principal-0", "ok")) == 5
    assert results.count(("principal-1", "ok")) == 5
    assert results.count(("principal-2", "ok")) == 5
    assert results.count(("principal-3", "ok")) == 5
    budget = DailyUsageBudget(
        db,
        daily_call_limit=5,
        daily_token_limit=100_000,
        worst_case_tokens=100,
    )
    for principal in principals:
        snapshot = budget.snapshot(principal)
        assert snapshot["calls"] == 5
        assert snapshot["tokens_reported"] == 75
        assert snapshot["tokens_estimated"] == 0
        assert snapshot["remaining"] == {"calls": 0, "tokens": 100_000 - 75}


def test_concurrent_token_reservations_do_not_exceed_the_daily_token_budget(
    tmp_path,
) -> None:
    """D4 : le pire cas de tokens est réservé atomiquement avant le réseau."""
    from concurrent.futures import ThreadPoolExecutor

    from api.budget import BudgetExceeded

    db = tmp_path / "budget.sqlite3"
    DailyUsageBudget(
        db,
        daily_call_limit=100,
        daily_token_limit=250,
        worst_case_tokens=100,
    )

    def reserve(_index: int) -> str:
        budget = DailyUsageBudget(
            db,
            daily_call_limit=100,
            daily_token_limit=250,
            worst_case_tokens=100,
        )
        try:
            budget.reserve_call("alice")
        except BudgetExceeded:
            return "blocked"
        return "ok"

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(reserve, range(30)))

    assert results.count("ok") == 2
    assert results.count("blocked") == 28
    budget = DailyUsageBudget(
        db,
        daily_call_limit=100,
        daily_token_limit=250,
        worst_case_tokens=100,
    )
    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 2
    assert snapshot["tokens_total"] == 0
    assert snapshot["tokens_reserved"] == 200
    assert snapshot["remaining"]["tokens"] == 50

    # La régularisation libère le pire cas et ne débite que l'usage réel.
    budget.record_tokens("alice", 10, 5, usage_estimated=False)
    budget.record_tokens("alice", 10, 5, usage_estimated=False)
    snapshot = budget.snapshot("alice")
    assert snapshot["tokens_total"] == 30
    assert snapshot["tokens_reserved"] == 0
    assert snapshot["remaining"]["tokens"] == 220

    # Le budget libéré peut être réservé par une nouvelle tentative.
    budget.reserve_call("alice")
    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 3
    assert snapshot["tokens_reserved"] == 100
    assert snapshot["remaining"]["tokens"] == 120


def test_reserve_call_uses_one_utc_date_across_midnight(
    tmp_path, monkeypatch
) -> None:
    """La lecture et l'écriture de la réservation visent le même compteur."""
    dates = iter(["2026-12-26", "2026-12-27"])
    seen: list[str] = []

    def fake_today() -> str:
        value = next(dates)
        seen.append(value)
        return value

    monkeypatch.setattr(DailyUsageBudget, "_today", staticmethod(fake_today))
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=10_000,
        worst_case_tokens=100,
    )

    budget.reserve_call("alice")

    assert len(seen) == 1
    with sqlite3.connect(budget.path) as connection:
        row = connection.execute(
            """
            SELECT calls, reserved_tokens FROM daily_usage
            WHERE principal_id = ? AND usage_date = ?
            """,
            ("alice", "2026-12-26"),
        ).fetchone()
    assert row == (1, 100)


def test_record_tokens_and_snapshot_use_one_utc_date_across_midnight(
    tmp_path, monkeypatch
) -> None:
    """La régularisation ne perd ni réservation ni jetons au passage de minuit."""
    current = ["2026-12-26"]
    monkeypatch.setattr(
        DailyUsageBudget, "_today", staticmethod(lambda: current[0])
    )
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=10_000,
        worst_case_tokens=100,
    )
    budget.reserve_call("alice")

    seen: list[str] = []

    def crossing_today() -> str:
        value = current[0]
        seen.append(value)
        current[0] = "2026-12-27"
        return value

    monkeypatch.setattr(
        DailyUsageBudget, "_today", staticmethod(crossing_today)
    )
    budget.record_tokens("alice", 10, 5, usage_estimated=False)

    assert len(seen) == 1
    with sqlite3.connect(budget.path) as connection:
        row = connection.execute(
            """
            SELECT calls, tokens, estimated_tokens, reserved_tokens
            FROM daily_usage
            WHERE principal_id = ? AND usage_date = ?
            """,
            ("alice", "2026-12-26"),
        ).fetchone()
        next_day = connection.execute(
            """
            SELECT 1 FROM daily_usage
            WHERE principal_id = ? AND usage_date = ?
            """,
            ("alice", "2026-12-27"),
        ).fetchone()
    assert row == (1, 15, 0, 0)
    assert next_day is None

    current[0] = "2026-12-26"
    seen.clear()
    snapshot = budget.snapshot("alice")

    assert len(seen) == 1
    assert snapshot["date"] == "2026-12-26"
    assert snapshot["calls"] == 1
    assert snapshot["tokens_total"] == 15
    assert snapshot["tokens_reserved"] == 0


def test_orphan_reservation_expires_into_estimated_charge(
    tmp_path, monkeypatch
) -> None:
    """Un crash entre réservation et réponse ne laisse ni réservation bloquée ni token gratuit."""
    now = [1_000.0]
    monkeypatch.setattr(DailyUsageBudget, "_now", staticmethod(lambda: now[0]))
    path = tmp_path / "budget.sqlite3"
    budget = DailyUsageBudget(
        path,
        daily_call_limit=10,
        daily_token_limit=250,
        worst_case_tokens=100,
    )
    budget.reserve_call("alice")

    # Redémarrage simulé : la réservation survit puis expire selon son âge.
    budget = DailyUsageBudget(
        path,
        daily_call_limit=10,
        daily_token_limit=250,
        worst_case_tokens=100,
    )
    now[0] += budget.RESERVATION_TTL_S - 1
    active = budget.snapshot("alice")
    assert active["calls"] == 1
    assert active["tokens_reserved"] == 100
    assert active["tokens_total"] == 0
    assert active["remaining"]["tokens"] == 150

    now[0] += 1
    expired = budget.snapshot("alice")
    assert expired["calls"] == 1
    assert expired["tokens_reserved"] == 0
    assert expired["tokens_total"] == 100
    assert expired["tokens_estimated"] == 100
    assert expired["tokens_reported"] == 0
    assert expired["remaining"]["tokens"] == 150

    # Le pire cas reste débité : le plafond continue de borner les réservations.
    budget.reserve_call("alice")
    after_new = budget.snapshot("alice")
    assert after_new["calls"] == 2
    assert after_new["tokens_reserved"] == 100
    assert after_new["remaining"]["tokens"] == 50
    with pytest.raises(BudgetExceeded):
        budget.reserve_call("alice")

    # Un autre principal n'est pas affecté par l'expiration.
    other = budget.snapshot("bob")
    assert other["tokens_total"] == 0
    assert other["remaining"]["tokens"] == 250


def test_record_tokens_charges_the_explicit_reservation_date(
    tmp_path, monkeypatch
) -> None:
    """Une réponse reçue après minuit régularise la réservation de la veille."""
    current = ["2026-12-26"]
    monkeypatch.setattr(
        DailyUsageBudget, "_today", staticmethod(lambda: current[0])
    )
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=10_000,
        worst_case_tokens=100,
    )

    reservation_date = budget.reserve_call("alice")
    assert reservation_date == "2026-12-26"

    current[0] = "2026-12-27"
    budget.record_tokens(
        "alice",
        10,
        5,
        usage_estimated=False,
        usage_date=reservation_date,
    )

    with sqlite3.connect(budget.path) as connection:
        rows = connection.execute(
            """
            SELECT usage_date, calls, tokens, estimated_tokens, reserved_tokens
            FROM daily_usage
            WHERE principal_id = ?
            ORDER BY usage_date
            """,
            ("alice",),
        ).fetchall()
    assert rows == [("2026-12-26", 1, 15, 0, 0)]

    snapshot = budget.snapshot("alice")
    assert snapshot["date"] == "2026-12-27"
    assert snapshot["calls"] == 0
    assert snapshot["tokens_total"] == 0
    assert snapshot["tokens_reserved"] == 0
