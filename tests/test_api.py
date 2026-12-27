"""API FastAPI : contrat HTTP minimal, sans dépendre de la base.

L'API ne calcule rien : elle relaie des outils. Les tests vérifient donc les
codes de retour, la présence des preuves et l'absence de simulation quand le
modèle n'est pas configuré.
"""

from __future__ import annotations

import pytest

from agent.packs.olist import schema


def test_health_reports_registered_packs(api) -> None:
    payload = api.get("/api/health").json()
    assert payload["status"] == "ok"
    assert payload["sources"] >= 1
    assert payload["tools"] >= 4


def test_run_detail_exposes_the_selected_capability(api_module) -> None:
    """N4 : la supervision peut nommer la capacité, y compris dans le détail."""
    from agent.core.orchestration import RunState

    state = RunState(
        question="compare le revenu du T1 2017 et du T1 2018",
        data={"capability": {"name": "revenue_comparison", "dimension": None}},
    )
    assert api_module._describe_run(state)["capability"] == "revenue_comparison"

    legacy = RunState(question="question antérieure au 2026-12-14")
    assert api_module._describe_run(legacy)["capability"] is None


def test_metrics_expose_the_versioned_registry(api) -> None:
    payload = api.get("/api/metrics").json()
    revenue = payload["measures"]["revenue"]

    assert payload["count"] == len(payload["measures"])
    assert revenue["status"] == "implemented"
    assert revenue["version"] >= 1
    assert revenue["formula"] == "SUM(order_items.price)"
    assert revenue["unit"] == "BRL"
    assert revenue["definition"] == schema.MEASURES["revenue"]
    assert "get_monthly_revenue" in revenue["tools"]

    # Un indicateur sans outil ne peut pas être présenté comme implémenté.
    assert payload["measures"]["gross_margin"]["status"] == "unavailable"
    assert payload["measures"]["gross_margin"]["tools"] == []


def test_ask_refuses_an_unavailable_indicator_without_calling_the_model(
    api, monkeypatch, make_llm
) -> None:
    fake = make_llm(payload={})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask", json={"question": "compare la marge brute du T1 2017 et du T2 2017"}
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "needs_input"
    assert "n'est pas disponible" in payload["question"]
    assert "gross_margin" in payload["question"]
    assert fake.calls == [], "un indicateur indisponible ne doit pas être improvisé"


def test_capabilities_map_measures_to_tools(api) -> None:
    rows = api.get("/api/capabilities").json()["rows"]
    revenue = next(row for row in rows if row["measure"] == "revenue")
    assert revenue["tools"]
    assert "olist_postgres" in revenue["sources"]


def test_capabilities_expose_the_selectable_catalogue(api) -> None:
    selectable = api.get("/api/capabilities").json()["selectable"]
    by_name = {entry["name"]: entry for entry in selectable}

    assert by_name["describe_schema"]["kind"] == "inspection"
    assert by_name["describe_schema"]["executable"] is True
    assert "source_id" in by_name["describe_schema"]["inputs"]
    assert by_name["revenue_comparison"]["kind"] == "analysis"
    assert by_name["revenue_evolution"]["kind"] == "analysis"
    assert by_name["revenue_evolution"]["measures"] == ["revenue"]
    assert by_name["revenue_evolution"]["executable"] is False
    assert by_name["order_count"]["kind"] == "analysis"
    assert by_name["order_count"]["executable"] is False


def test_ask_refuses_an_unknown_capability(api, monkeypatch, make_llm) -> None:
    fake = make_llm(
        payload={
            "capability": "write_everything",
            "clarification_required": False,
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/ask", json={"question": "supprime toutes les commandes"})

    assert response.status_code == 422
    assert "Capacité inconnue" in response.json()["detail"]


def test_sources_can_be_listed_without_touching_the_database(api) -> None:
    payload = api.get("/api/sources", params={"probe": "false"}).json()
    assert payload["rows"]
    assert payload["warnings"], "l'absence de sonde doit être annoncée"


def test_unknown_source_returns_404(api) -> None:
    response = api.get("/api/sources/inconnue", params={"probe": "false"})
    assert response.status_code == 404
    assert "Source inconnue" in response.json()["detail"]


def test_monitoring_starts_empty(api) -> None:
    assert api.get("/api/runs").json() == {"runs": []}
    assert api.get("/api/spans").json() == {"spans": [], "count": 0}
    stats = api.get("/api/stats").json()
    assert stats["runs"] == 0
    assert stats["durations_ms"]["median"] is None


def test_unknown_run_returns_404(api) -> None:
    assert api.get("/api/runs/inexistant").status_code == 404
    assert api.get("/api/runs/inexistant/result").status_code == 404


def test_ask_without_model_key_returns_503(api, monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)

    response = api.post("/api/ask", json={"question": "compare le revenu T1 et T2 2017"})

    assert response.status_code == 503
    assert "Aucune clé" in response.json()["detail"]


def test_ask_rejects_too_short_questions(api) -> None:
    assert api.post("/api/ask", json={"question": "ok"}).status_code == 422


def test_revenue_compare_rejects_reversed_dates_before_any_query(api) -> None:
    response = api.post(
        "/api/revenue/compare",
        json={
            "base_start": "2017-03-31",
            "base_end": "2017-01-01",
            "current_start": "2017-04-01",
            "current_end": "2017-06-30",
        },
    )
    assert response.status_code == 422
    assert "postérieure" in response.json()["detail"]


def test_revenue_compare_rejects_unknown_status_before_any_query(api) -> None:
    response = api.post(
        "/api/revenue/compare",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2017-04-01",
            "current_end": "2017-06-30",
            "status_filter": "refunded",
        },
    )
    assert response.status_code == 422
    assert "Statut inconnu" in response.json()["detail"]


@pytest.mark.db
def test_revenue_drivers_endpoint_reconciles(api, monkeypatch, olist_dsn) -> None:
    monkeypatch.setenv("DATABASE_URL", olist_dsn)

    response = api.post(
        "/api/revenue/drivers",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2017-04-01",
            "current_end": "2017-06-30",
            "dimension": "category",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["reconciled"] is True
    assert payload["dimension"] == "category"
    assert payload["dimension_version"] == 1
    assert payload["segments"]
    expected_relative = round(
        (
            payload["current"]["comparable_revenue"]
            - payload["base"]["comparable_revenue"]
        )
        / payload["base"]["comparable_revenue"]
        * 100,
        2,
    )
    assert payload["change"]["relative_percent"] == pytest.approx(
        expected_relative, abs=0.01
    )
    total = sum(segment["current"] for segment in payload["segments"])
    if payload.get("others"):
        total += payload["others"]["current"]
    assert total == pytest.approx(payload["current"]["comparable_revenue"], abs=0.01)
    assert "aucune causalité" in payload["answer"]
    chart = payload["visualization"]
    assert chart["type"] == "bar"
    assert chart["y"]["unit"] == "BRL"
    assert len(chart["series"][0]["points"]) == len(payload["segments"]) + (
        1 if payload.get("others") else 0
    )

    monitored = api.get(f"/api/runs/{payload['run_id']}").json()
    assert monitored["status"] == "done"
    assert any(
        event.get("step") == "revenue_drivers" or "revenue_drivers" in str(event)
        for event in monitored["events"]
    )


@pytest.mark.db
def test_ask_can_select_order_count(
    api, monkeypatch, make_llm, olist_dsn
) -> None:
    import psycopg

    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    fake = make_llm(
        payload={
            "capability": "order_count",
            "clarification_required": False,
            "start_date": "2017-01-01",
            "end_date": "2017-12-31",
            "status_filter": None,
            "reasoning": "décompte annuel",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask", json={"question": "combien de commandes en 2017 ?"}
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["capability"]["name"] == "order_count"
    assert payload["evidence"]["indicator"] == "order_count"
    assert payload["result"]["unite"] == "commandes"
    assert payload["result"]["valeur_principale"].endswith("commandes")
    assert payload["trace"]["tool"] == "get_order_count"

    with psycopg.connect(olist_dsn) as connection:
        expected = connection.execute(
            "SELECT count(DISTINCT i.order_id) "
            "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
            "WHERE o.purchase_ts >= '2017-01-01' "
            "AND o.purchase_ts < '2018-01-01' "
            "AND o.status NOT IN ('canceled', 'unavailable')"
        ).fetchone()[0]
    assert payload["result"]["valeurs_annexes"]["value"] == expected


@pytest.mark.db
def test_ask_defaults_a_missing_period_to_the_full_coverage(
    api, monkeypatch, make_llm, olist_dsn
) -> None:
    """D3 : « le total des commandes » doit répondre, pas demander une période."""
    # Sans ce DSN, l'étape interroge le socket PostgreSQL local par défaut et
    # échoue en 503 : le test ne prouverait rien du défaut de période.
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    fake = make_llm(
        payload={
            "capability": "order_count",
            "clarification_required": False,
            "reasoning": "total historique",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/ask", json={"question": "combien de commandes ?"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["result"]["valeurs_annexes"]["default_period"] is True
    assert payload["evidence"]["filters_applied"]["period"].startswith(
        schema.COVERAGE_START.isoformat()
    )
    assert schema.COVERAGE_END.isoformat() in payload["response"]
    assert "order_count v1" in payload["response"]
    assert "n'est pas comptée" in payload["response"]


@pytest.mark.db
def test_ask_can_select_revenue_drivers(
    api, monkeypatch, make_llm, olist_dsn
) -> None:
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    fake = make_llm(
        payload={
            "capability": "revenue_drivers",
            "dimension": "category",
            "clarification_required": False,
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2017-04-01",
            "current_end": "2017-06-30",
            "reasoning": "décomposition par catégorie",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask",
        json={"question": "quelles catégories expliquent la variation du revenu ?"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["capability"]["name"] == "revenue_drivers"
    assert payload["capability"]["dimension"] == "category"
    assert payload["evidence"]["dimension_version"] == 1
    assert payload["evidence"]["reconciled"] is True
    assert "aucune causalité" in payload["response"]
    assert payload["charts"] and payload["charts"][0] == payload["visualization"]
    assert payload["result"]["valeurs_annexes"]["segments"]


def test_ask_infers_composition_objective_and_bounds_top(
    api, monkeypatch, make_llm
) -> None:
    """Une question de répartition produit un empilé, avec un top compatible."""
    from types import SimpleNamespace

    seen: list[int] = []
    decomposition = _decomposition_payload(
        segments=[
            {"label": "A", "base": 100.0, "current": 150.0, "change": 50.0, "unknown": False},
            {"label": "catégorie inconnue", "base": 10.0, "current": 15.0, "change": 5.0, "unknown": True},
            {"label": "B", "base": 20.0, "current": 18.0, "change": -2.0, "unknown": False},
        ],
        others={"label": "autres", "base": 50.0, "current": 62.0, "change": 12.0},
    )

    def fake_compare(*args, **kwargs):
        seen.append(kwargs["top"])
        return SimpleNamespace(
            decomposition=SimpleNamespace(
                dimension="category",
                dimension_version=1,
                reconciled=True,
                segments=decomposition["segments"],
            ),
            answer="décomposition factice",
            to_dict=lambda: decomposition,
        )

    fake = make_llm(
        payload={
            "capability": "revenue_drivers",
            "dimension": "category",
            "objective": "composition",
            "clarification_required": False,
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "reasoning": "composition du revenu par catégorie",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )
    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_drivers.compare_revenue_drivers",
        fake_compare,
    )

    response = api.post(
        "/api/ask",
        json={
            "question": (
                "quelle est la répartition du revenu par catégorie "
                "entre le T1 2017 et le T1 2018 ?"
            )
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert seen == [7]
    assert payload["visualization"]["type"] == "stacked_bar"
    assert payload["charts"] == [payload["visualization"]]
    assert payload["interpretation"]["objective"] == "composition"


@pytest.mark.db
def test_ask_can_select_schema_introspection(api, monkeypatch, make_llm, olist_dsn) -> None:
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    fake = make_llm(
        payload={
            "capability": "describe_schema",
            "source_id": "olist_postgres",
            "table": "olist.orders",
            "clarification_required": False,
            "reasoning": "colonnes de la table des commandes",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask", json={"question": "quelles colonnes dans olist.orders ?"}
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["capability"] == {
        "name": "describe_schema",
        "kind": "inspection",
        "source_id": "olist_postgres",
        "measures": [],
        "dimension": None,
        "executable": True,
        "arguments": {"source_id": "olist_postgres", "table": "olist.orders"},
    }
    assert "Métadonnées uniquement" in payload["response"]
    assert payload["evidence"]["capability"] == "describe_schema"
    assert payload["evidence"]["sql_query"] is None
    assert payload["trace"]["tool"] == "describe_schema"
    assert payload["trace"]["truncated"] is False

    [table] = payload["result"]["valeurs_annexes"]["rows"]
    assert table["table"] == "olist.orders"
    assert any(column["name"] == "order_id" for column in table["columns"])

    monitored = api.get(f"/api/runs/{payload['run_id']}").json()
    assert monitored["status"] == "done"
    names = {span["name"] for span in api.get("/api/spans").json()["spans"]}
    assert {"run", "step.interpret_question", "step.capability"} <= names


@pytest.mark.db
def test_ask_end_to_end_with_a_fake_model(api, monkeypatch, make_llm, olist_dsn) -> None:
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    fake = make_llm(
        payload={
            "clarification_required": False,
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2017-04-01",
            "current_end": "2017-06-30",
            "status_filter": None,
            "reasoning": "deux trimestres",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/ask", json={"question": "compare le revenu T1 et T2 2017"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["run_id"]
    assert payload["evidence"]["indicator"] == "revenue"
    assert payload["evidence"]["indicator_version"] >= 1
    assert payload["evidence"]["formula"]
    assert payload["evidence"]["grain"].startswith("ligne d'article")
    assert set(payload["evidence"]["tables_used"]) == {
        "olist.orders",
        "olist.order_items",
    }
    assert payload["evidence"]["filters_applied"]["status"]
    assert payload["evidence"]["sql_query"]
    assert len(payload["trace"]["tools"]) == 2
    assert payload["result"]["unite"] == "BRL"
    assert payload["result"]["valeur_principale"].endswith("BRL")
    assert payload["limitations_globales"]["hors_couverture"]
    assert payload["interpretation"]["reasoning"] == "deux trimestres"

    monitored = api.get(f"/api/runs/{payload['run_id']}").json()
    assert monitored["status"] == "done"
    assert monitored["question"] == "compare le revenu T1 et T2 2017"

    spans = api.get("/api/spans").json()["spans"]
    names = {span["name"] for span in spans}
    assert {"run", "step.interpret_question", "llm.complete_json"} <= names
    llm_span = next(span for span in spans if span["name"] == "llm.complete_json")
    assert llm_span["status"] == "ok"
    assert llm_span["run_id"] == payload["run_id"]


def test_drivers_route_passes_top_to_the_workflow(api, monkeypatch) -> None:
    """Régression : `top` du corps HTTP doit atteindre `state.data["top"]`.

    Sans base de données : l'étape est remplacée par un enregistreur, ce qui
    prouve le passage des paramètres et non le calcul.
    """
    from agent.core.orchestration.step import StepOutcome

    seen: dict = {}

    class RecordingStep:
        name = "revenue_drivers"

        def run(self, state):
            seen.update(state.data)
            state.data["next"] = None
            state.data["decomposition"] = {
                "metric": "revenue",
                "dimension": state.data.get("dimension"),
                "dimension_version": 1,
                "base": {"start": "2017-01-01", "end": "2017-03-31"},
                "current": {"start": "2018-01-01", "end": "2018-03-31"},
                "change": {"absolute": 0.0, "relative_percent": None},
                "segments": [],
                "others": None,
                "reconciled": True,
                "answer": "décomposition factice",
                "traces": [],
                "warnings": [],
                "currency": "BRL",
            }
            return StepOutcome(state)

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_drivers.RevenueDriversStep",
        lambda: RecordingStep(),
    )

    response = api.post(
        "/api/revenue/drivers",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "dimension": "category",
            "top": 7,
        },
    )

    assert response.status_code == 200, response.text
    assert seen["top"] == 7
    assert seen["dimension"] == "category"

    # N6 : la capacité est exposée au même format que sur /api/ask.
    capability = response.json()["capability"]
    assert capability["name"] == "revenue_drivers"
    assert capability["kind"] == "analysis"
    assert capability["measures"] == ["revenue"]
    assert capability["dimension"] == "category"
    assert capability["executable"] is False


# ---------------------------------------------------------------------------
# N6 : métadonnée `capability` identique sur les trois endpoints
# ---------------------------------------------------------------------------


def test_revenue_compare_exposes_the_same_capability_metadata(api, monkeypatch) -> None:
    from agent.core.orchestration.step import StepOutcome

    class RecordingStep:
        name = "revenue_comparison"

        def run(self, state):
            state.data["comparison"] = {
                "metric": "revenue",
                "metric_version": 1,
                "definition": schema.MEASURES["revenue"],
                "currency": "BRL",
                "status_filter": None,
                "base": {
                    "label": "base",
                    "start": "2017-01-01",
                    "end": "2017-03-31",
                    "revenue": 100.0,
                    "comparable_revenue": 100.0,
                    "freight": 0.0,
                    "orders": 1,
                    "partial_months": [],
                },
                "current": {
                    "label": "current",
                    "start": "2018-01-01",
                    "end": "2018-03-31",
                    "revenue": 150.0,
                    "comparable_revenue": 150.0,
                    "freight": 0.0,
                    "orders": 1,
                    "partial_months": [],
                },
                "change": {
                    "absolute": 50.0,
                    "relative_percent": 50.0,
                    "direction": "hausse",
                    "comparable": True,
                },
                "completeness": {
                    "complete": True,
                    "partial_periods": [],
                    "missing_periods": [],
                    "truncated": False,
                },
                "answer": "comparaison factice",
                "warnings": [],
                "traces": [],
            }
            state.data["next"] = None
            return StepOutcome(state)

    import api.main as module

    monkeypatch.setattr(module, "RevenueComparisonStep", lambda: RecordingStep())

    response = api.post(
        "/api/revenue/compare",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
        },
    )

    assert response.status_code == 200, response.text
    capability = response.json()["capability"]
    assert capability == {
        "name": "revenue_comparison",
        "kind": "analysis",
        "source_id": "olist_postgres",
        "measures": ["revenue"],
        "dimension": None,
        "executable": False,
        "arguments": {},
    }


def test_revenue_compare_keeps_legacy_visualization_contract(api, monkeypatch) -> None:
    """La migration interne vers `chart/v1` ne change pas la réponse graphique."""
    from agent.core.orchestration.step import StepOutcome

    class RecordingStep:
        name = "revenue_comparison"

        def run(self, state):
            state.data["comparison"] = {
                "metric": "revenue",
                "metric_version": 1,
                "definition": schema.MEASURES["revenue"],
                "currency": "BRL",
                "status_filter": None,
                "base": {
                    "label": "base",
                    "start": "2017-01-01",
                    "end": "2017-03-31",
                    "revenue": 100.0,
                    "comparable_revenue": 100.0,
                    "freight": 0.0,
                    "orders": 1,
                    "partial_months": [],
                },
                "current": {
                    "label": "current",
                    "start": "2018-01-01",
                    "end": "2018-03-31",
                    "revenue": 150.0,
                    "comparable_revenue": 150.0,
                    "freight": 0.0,
                    "orders": 1,
                    "partial_months": [],
                },
                "change": {
                    "absolute": 50.0,
                    "relative_percent": 50.0,
                    "direction": "hausse",
                    "comparable": True,
                },
                "completeness": {
                    "complete": True,
                    "partial_periods": [],
                    "missing_periods": [],
                    "truncated": False,
                },
                "answer": "comparaison factice",
                "warnings": [],
                "traces": [],
            }
            state.data["next"] = None
            return StepOutcome(state)

    import api.main as module

    monkeypatch.setattr(module, "RevenueComparisonStep", lambda: RecordingStep())

    response = api.post(
        "/api/revenue/compare",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    expected = {
        "type": "bar",
        "title": "Revenu comparable par période",
        "x": {"label": "période", "type": "category"},
        "y": {"label": "revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "revenu comparable",
                "points": [
                    {"label": "référence", "value": 100.0, "emphasis": "neutral"},
                    {"label": "comparée", "value": 150.0, "emphasis": "neutral"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "2017-01-01 → 2017-03-31 vs 2018-01-01 → 2018-03-31",
    }
    assert payload["visualization"] == expected
    assert payload["charts"] == [expected]


def test_revenue_drivers_keeps_legacy_visualization_contract(api, monkeypatch) -> None:
    """Valeurs, libellés, unité et emphase restent identiques après adaptation."""
    from agent.core.orchestration.step import StepOutcome

    class RecordingStep:
        name = "revenue_drivers"

        def run(self, state):
            state.data["decomposition"] = {
                "metric": "revenue",
                "dimension": "category",
                "dimension_label": "catégorie",
                "dimension_version": 1,
                "currency": "BRL",
                "base": {"start": "2017-01-01", "end": "2017-03-31"},
                "current": {"start": "2018-01-01", "end": "2018-03-31"},
                "change": {"absolute": 50.0, "relative_percent": 50.0},
                "segments": [
                    {"label": "A", "change": 50.0, "unknown": False},
                    {"label": "catégorie inconnue", "change": 5.0, "unknown": True},
                    {"label": "B", "change": -2.0, "unknown": False},
                    {"label": "C", "change": 0.0, "unknown": False},
                ],
                "others": {"label": "autres", "change": 12.0},
                "reconciled": True,
                "completeness": {
                    "complete": True,
                    "partial_periods": [],
                    "missing_periods": [],
                    "truncated": False,
                },
                "answer": "décomposition factice",
                "traces": [],
                "warnings": [],
            }
            state.data["next"] = None
            return StepOutcome(state)

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_drivers.RevenueDriversStep",
        lambda: RecordingStep(),
    )

    response = api.post(
        "/api/revenue/drivers",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "dimension": "category",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    expected = {
        "type": "bar",
        "title": "Contribution à la variation de revenu",
        "x": {"label": "segment", "type": "category"},
        "y": {"label": "variation", "unit": "BRL"},
        "series": [
            {
                "name": "contribution",
                "points": [
                    {"label": "A", "value": 50.0, "emphasis": "increase"},
                    {
                        "label": "catégorie inconnue",
                        "value": 5.0,
                        "emphasis": "unknown",
                    },
                    {"label": "B", "value": -2.0, "emphasis": "decrease"},
                    {"label": "C", "value": 0.0, "emphasis": "neutral"},
                    {"label": "autres", "value": 12.0, "emphasis": "increase"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "par catégorie (v1) — décrit où, pas pourquoi",
    }
    assert payload["visualization"] == expected
    assert payload["charts"] == [expected]


# ---------------------------------------------------------------------------
# N3 : définition canonique et calcul effectif sont distincts
# ---------------------------------------------------------------------------


def test_canceled_only_filter_does_not_rewrite_the_canonical_definition(
    api, monkeypatch, make_llm
) -> None:
    """Régression N3 : formule canonique intacte, filtre effectif explicite."""
    from agent.core.types import ToolResult
    from agent.packs.olist.workflows import revenue_change as workflow

    def month(key: str, revenue: float) -> dict:
        return {"mois": key, "revenu_produits": revenue, "fret": 0.0, "commandes": 1}

    def fake_monthly(start, end, status_filter=None, **kwargs):
        rows = (
            [month("2017-01-01", 4_000.0), month("2017-02-01", 4_000.0), month("2017-03-01", 5_019.73)]
            if str(start).startswith("2017")
            else [month("2018-01-01", 9_000.0), month("2018-02-01", 9_000.0), month("2018-03-01", 9_000.0)]
        )
        return ToolResult(
            tool="get_monthly_revenue",
            rows=rows,
            trace={
                "tool": "get_monthly_revenue",
                "sql_generated": "SELECT 1",
                "row_count": len(rows),
                "execution_time_ms": 1,
            },
        )

    monkeypatch.setattr(workflow, "get_monthly_revenue", fake_monthly)
    fake = make_llm(
        payload={
            "capability": "revenue_comparison",
            "clarification_required": False,
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "status_filter": "canceled",
            "reasoning": "commandes annulées seulement",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu du T1 2017 et du T1 2018, annulées seulement"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    evidence = payload["evidence"]

    # La définition de référence n'est pas réécrite par le filtre d'exécution.
    assert evidence["formula"] == "SUM(order_items.price)"
    assert evidence["definition"] == schema.MEASURES["revenue"]
    assert evidence["canonical_definition"]["default_filters"]["exclude_status"] == [
        "canceled",
        "unavailable",
    ]
    assert "canceled" in evidence["canonical_definition"]["text"]

    effective = evidence["effective_calculation"]
    assert effective["status_filter"] == "canceled"
    assert "restreinte au statut 'canceled'" in effective["status_scope"]
    assert "exclus" not in effective["status_scope"]
    assert effective["formula_applied"] == (
        "SUM(order_items.price) WHERE orders.status = 'canceled'"
    )
    assert effective["status_exclusions"]
    assert "canceled" not in effective["status_exclusions"]
    assert any("diffère du filtre" in item for item in effective["limitations"])

    # Le texte distingue la référence du filtre effectif, sans contradiction.
    assert "Définition de référence" in payload["response"]
    assert "seul le statut 'canceled' est retenu" in payload["response"]
    assert "la définition de référence n'est ni modifiée ni applicable" in payload[
        "response"
    ]
    assert any(
        "diffère du filtre" in warning for warning in evidence["limitations"]
    )

    # N6 : la capacité analytique expose la même métadonnée que les autres.
    assert payload["capability"]["name"] == "revenue_comparison"
    assert payload["capability"]["kind"] == "analysis"
    assert payload["capability"]["measures"] == ["revenue"]
    assert payload["capability"]["dimension"] is None


# ---------------------------------------------------------------------------
# D3 : total historique par défaut, exposé comme tel
# ---------------------------------------------------------------------------


def test_order_count_payload_exposes_the_default_coverage(api, monkeypatch, make_llm) -> None:
    from agent.core.orchestration.step import StepOutcome
    from agent.packs.olist.workflows import order_count as order_count_module

    seen: dict = {}

    class RecordingOrderCountStep:
        name = "order_count"

        def __init__(self, dsn=None):
            self.dsn = dsn

        def run(self, state):
            request = state.data["order_count_request"]
            seen.update(request)
            state.data["order_count"] = {
                "metric": "order_count",
                "metric_version": 1,
                "definition": schema.MEASURES["order_count"],
                "unit": "commandes",
                "status_filter": None,
                "period": {
                    "start": request["start"],
                    "end": request["end"],
                    "default": request["default_period"],
                },
                "value": 99_441,
                "answer": (
                    "Aucune période n'ayant été précisée, le décompte porte sur "
                    "toute la couverture disponible."
                ),
                "warnings": [],
                "traces": [],
            }
            state.data["next"] = None
            return StepOutcome(state)

    monkeypatch.setattr(
        order_count_module, "OrderCountStep", RecordingOrderCountStep
    )
    fake = make_llm(
        payload={
            "capability": "order_count",
            "clarification_required": False,
            "reasoning": "total historique",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/ask", json={"question": "le total des commandes"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert seen["default_period"] is True
    assert seen["start"] == schema.COVERAGE_START.isoformat()
    assert seen["end"] == schema.COVERAGE_END.isoformat()
    assert payload["result"]["valeurs_annexes"]["default_period"] is True
    assert payload["result"]["valeurs_annexes"]["coverage"] == {
        "start": schema.COVERAGE_START.isoformat(),
        "end": schema.COVERAGE_END.isoformat(),
    }
    assert payload["evidence"]["filters_applied"]["period"].endswith(
        "(couverture complète : aucune période précisée)"
    )
    assert payload["evidence"]["canonical_definition"]["measure"] == "order_count"
    assert payload["evidence"]["effective_calculation"]["status_exclusions"] == [
        "canceled",
        "unavailable",
    ]
    assert "toute la couverture disponible" in payload["response"]


# ---------------------------------------------------------------------------
# Incrément 2 : politique déterministe de sélection des visualisations
# ---------------------------------------------------------------------------


def _comparison_payload(**overrides) -> dict:
    payload = {
        "metric": "revenue",
        "metric_version": 1,
        "definition": schema.MEASURES["revenue"],
        "currency": "BRL",
        "status_filter": None,
        "base": {
            "label": "base",
            "start": "2017-01-01",
            "end": "2017-03-31",
            "revenue": 100.0,
            "comparable_revenue": 100.0,
            "freight": 0.0,
            "orders": 1,
            "partial_months": [],
        },
        "current": {
            "label": "current",
            "start": "2018-01-01",
            "end": "2018-03-31",
            "revenue": 150.0,
            "comparable_revenue": 150.0,
            "freight": 0.0,
            "orders": 1,
            "partial_months": [],
        },
        "change": {
            "absolute": 50.0,
            "relative_percent": 50.0,
            "direction": "hausse",
            "comparable": True,
        },
        "completeness": {
            "complete": True,
            "partial_periods": [],
            "missing_periods": [],
            "truncated": False,
        },
        "answer": "comparaison factice",
        "warnings": [],
        "traces": [],
    }
    payload.update(overrides)
    return payload


def _decomposition_payload(**overrides) -> dict:
    payload = {
        "metric": "revenue",
        "dimension": "category",
        "dimension_label": "catégorie",
        "dimension_version": 1,
        "currency": "BRL",
        "status_filter": None,
        "base": {"start": "2017-01-01", "end": "2017-03-31"},
        "current": {"start": "2018-01-01", "end": "2018-03-31"},
        "change": {"absolute": 50.0, "relative_percent": 50.0},
        "segments": [
            {"label": "A", "change": 50.0, "unknown": False},
            {"label": "catégorie inconnue", "change": 5.0, "unknown": True},
            {"label": "B", "change": -2.0, "unknown": False},
            {"label": "C", "change": 0.0, "unknown": False},
        ],
        "others": {"label": "autres", "change": 12.0},
        "reconciled": True,
        "completeness": {
            "complete": True,
            "partial_periods": [],
            "missing_periods": [],
            "truncated": False,
        },
        "answer": "décomposition factice",
        "warnings": [],
        "traces": [],
    }
    payload.update(overrides)
    return payload


def _incomplete_proof(
    *, partial=(), missing=(), truncated=False
) -> dict:
    return {
        "complete": False,
        "partial_periods": list(partial),
        "missing_periods": list(missing),
        "truncated": truncated,
    }


def _evolution_payload(**overrides) -> dict:
    payload = {
        "metric": "revenue",
        "metric_version": 1,
        "definition": schema.MEASURES["revenue"],
        "currency": "BRL",
        "status_filter": None,
        "period": {"start": "2017-01-01", "end": "2017-03-31"},
        "points": [
            {
                "month": "2017-01",
                "label": "janv. 2017",
                "revenue": 100.0,
                "freight": 5.0,
                "orders": 2,
            },
            {
                "month": "2017-02",
                "label": "févr. 2017",
                "revenue": 120.0,
                "freight": 6.0,
                "orders": 2,
            },
            {
                "month": "2017-03",
                "label": "mars 2017",
                "revenue": 140.0,
                "freight": 7.0,
                "orders": 3,
            },
        ],
        "partial_months": [],
        "missing_months": [],
        "completeness": {
            "complete": True,
            "partial_periods": [],
            "missing_periods": [],
            "truncated": False,
        },
        "answer": "évolution factice",
        "warnings": [],
        "traces": [],
    }
    payload.update(overrides)
    return payload


def test_revenue_compare_refusal_keeps_analytical_response(api, monkeypatch) -> None:
    from agent.core.orchestration.step import StepOutcome

    class PartialStep:
        name = "revenue_comparison"

        def run(self, state):
            state.data["comparison"] = _comparison_payload(
                change={"absolute": 50.0, "relative_percent": 50.0, "direction": "hausse", "comparable": False},
                completeness=_incomplete_proof(partial=("2017-03",)),
            )
            state.data["comparison"]["base"]["partial_months"] = ["2017-03-01"]
            state.data["next"] = None
            return StepOutcome(state)

    import api.main as module

    monkeypatch.setattr(module, "RevenueComparisonStep", lambda: PartialStep())

    response = api.post(
        "/api/revenue/compare",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["answer"] == "comparaison factice"
    assert payload["base"]["comparable_revenue"] == 100.0
    assert payload["charts"] == []
    assert payload["visualization"] is None

    detail = api.get(f"/api/runs/{payload['run_id']}").json()
    assert detail["visualization_decision"]["status"] == "rejected"
    assert detail["visualization_decision"]["reason"] == "data_incomplete"


def test_revenue_drivers_refusal_keeps_analytical_response(api, monkeypatch) -> None:
    from agent.core.orchestration.step import StepOutcome

    class UnreconciledStep:
        name = "revenue_drivers"

        def run(self, state):
            state.data["decomposition"] = _decomposition_payload(
                reconciled=False,
                completeness=_incomplete_proof(),
            )
            state.data["next"] = None
            return StepOutcome(state)

    import api.main as module

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_drivers.RevenueDriversStep",
        lambda: UnreconciledStep(),
    )

    response = api.post(
        "/api/revenue/drivers",
        json={
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "dimension": "category",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["answer"] == "décomposition factice"
    assert payload["segments"]
    assert payload["charts"] == []
    assert payload["visualization"] is None

    detail = api.get(f"/api/runs/{payload['run_id']}").json()
    assert detail["visualization_decision"]["reason"] == "data_incomplete"


def test_ask_comparison_payload_keeps_chart_contract_and_decision(api_module) -> None:
    from agent.core.orchestration import RunState

    comparison = _comparison_payload()
    state = RunState(
        question="compare le revenu T1 2017 et T1 2018",
        data={
            "capability": {"name": "revenue_comparison"},
            "periods": {
                "base": ["2017-01-01", "2017-03-31"],
                "current": ["2018-01-01", "2018-03-31"],
            },
        },
    )
    payload = api_module._ask_payload(
        state,
        comparison,
        api_module.AskRequest(question="compare le revenu T1 2017 et T1 2018"),
    )

    expected = {
        "type": "bar",
        "title": "Revenu comparable par période",
        "x": {"label": "période", "type": "category"},
        "y": {"label": "revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "revenu comparable",
                "points": [
                    {"label": "référence", "value": 100.0, "emphasis": "neutral"},
                    {"label": "comparée", "value": 150.0, "emphasis": "neutral"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "2017-01-01 → 2017-03-31 vs 2018-01-01 → 2018-03-31",
    }
    assert payload["visualization"] == expected
    assert payload["charts"] == [expected]
    assert payload["response"] == "comparaison factice"
    assert state.data["visualization_decision"]["status"] == "selected"
    assert state.data["visualization_decision"]["reason"] == "selected"


def test_ask_comparison_payload_refusal_keeps_response(api_module) -> None:
    from agent.core.orchestration import RunState

    comparison = _comparison_payload(
        change={"absolute": 50.0, "relative_percent": 50.0, "direction": "hausse", "comparable": False},
        completeness=_incomplete_proof(partial=("2017-03",)),
    )
    state = RunState(
        question="compare le revenu T1 2017 et T1 2018",
        data={"capability": {"name": "revenue_comparison"}},
    )
    payload = api_module._ask_payload(
        state,
        comparison,
        api_module.AskRequest(question="compare le revenu T1 2017 et T1 2018"),
    )

    assert payload["response"] == "comparaison factice"
    assert payload["result"]["valeur_principale"] == "150,00 BRL"
    assert payload["charts"] == []
    assert payload["visualization"] is None
    assert state.data["visualization_decision"]["reason"] == "data_incomplete"


def test_ask_drivers_payload_keeps_chart_contract_and_decision(api_module) -> None:
    from agent.core.orchestration import RunState

    decomposition = _decomposition_payload()
    state = RunState(
        question="quelles catégories expliquent la variation ?",
        data={
            "capability": {"name": "revenue_drivers"},
            "periods": {
                "base": ["2017-01-01", "2017-03-31"],
                "current": ["2018-01-01", "2018-03-31"],
            },
        },
    )
    payload = api_module._drivers_payload(
        state,
        decomposition,
        api_module.AskRequest(question="quelles catégories expliquent la variation ?"),
    )

    expected = {
        "type": "bar",
        "title": "Contribution à la variation de revenu",
        "x": {"label": "segment", "type": "category"},
        "y": {"label": "variation", "unit": "BRL"},
        "series": [
            {
                "name": "contribution",
                "points": [
                    {"label": "A", "value": 50.0, "emphasis": "increase"},
                    {
                        "label": "catégorie inconnue",
                        "value": 5.0,
                        "emphasis": "unknown",
                    },
                    {"label": "B", "value": -2.0, "emphasis": "decrease"},
                    {"label": "C", "value": 0.0, "emphasis": "neutral"},
                    {"label": "autres", "value": 12.0, "emphasis": "increase"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "par catégorie (v1) — décrit où, pas pourquoi",
    }
    assert payload["visualization"] == expected
    assert payload["charts"] == [expected]
    assert payload["response"] == "décomposition factice"
    assert state.data["visualization_decision"]["status"] == "selected"


def test_ask_drivers_payload_refusal_keeps_response(api_module) -> None:
    from agent.core.orchestration import RunState

    decomposition = _decomposition_payload(
        reconciled=False,
        completeness=_incomplete_proof(),
    )
    state = RunState(
        question="quelles catégories expliquent la variation ?",
        data={"capability": {"name": "revenue_drivers"}},
    )
    payload = api_module._drivers_payload(
        state,
        decomposition,
        api_module.AskRequest(question="quelles catégories expliquent la variation ?"),
    )

    assert payload["response"] == "décomposition factice"
    assert payload["result"]["valeurs_annexes"]["segments"]
    assert payload["evidence"]["completeness"] == _incomplete_proof()
    assert payload["charts"] == []
    assert payload["visualization"] is None
    assert state.data["visualization_decision"]["reason"] == "data_incomplete"


def test_ask_drivers_payload_honours_composition_and_segment_objectives(
    api_module,
) -> None:
    from agent.core.orchestration import RunState

    decomposition = _decomposition_payload()
    decomposition["segments"] = [
        {**segment, "base": 100.0, "current": 100.0 + segment["change"]}
        for segment in decomposition["segments"]
    ]
    decomposition["others"] = {
        **decomposition["others"],
        "base": 50.0,
        "current": 62.0,
    }
    for objective, expected_type in (
        ("composition", "stacked_bar"),
        ("segment_comparison", "grouped_bar"),
    ):
        state = RunState(
            question="répartition par catégorie",
            data={
                "capability": {"name": "revenue_drivers"},
                "visualization_objective": objective,
            },
        )
        payload = api_module._drivers_payload(
            state,
            decomposition,
            api_module.AskRequest(question="répartition par catégorie"),
        )

        assert payload["visualization"] is not None
        assert payload["visualization"]["type"] == expected_type
        assert payload["charts"] == [payload["visualization"]]
        assert state.data["visualization_decision"]["status"] == "selected"
        assert state.data["visualization_decision"]["objective"] == objective


# ---------------------------------------------------------------------------
# Incrément 4 : évolution mensuelle (`line`) et preuve de complétude
# ---------------------------------------------------------------------------


def test_revenue_evolution_endpoint_returns_line_chart_and_completeness(
    api, monkeypatch
) -> None:
    from agent.core.orchestration.step import StepOutcome

    class EvolutionStep:
        name = "revenue_evolution"

        def run(self, state):
            state.data["evolution"] = _evolution_payload(
                traces=[
                    {
                        "tool": "get_monthly_revenue",
                        "row_count": 3,
                        "execution_time_ms": 10,
                        "truncated": False,
                        "sql_generated": "SELECT 1",
                    }
                ],
            )
            state.data["next"] = None
            return StepOutcome(state)

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_evolution.RevenueEvolutionStep",
        lambda: EvolutionStep(),
    )

    response = api.post(
        "/api/revenue/evolution",
        json={"start_date": "2017-01-01", "end_date": "2017-03-31"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    expected = {
        "type": "line",
        "title": "Revenu mensuel",
        "subtitle": "2017-01-01 → 2017-03-31",
        "x": {"label": "Mois", "type": "temporal"},
        "y": {"label": "Revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "revenu mensuel",
                "points": [
                    {"label": "janv. 2017", "value": 100.0},
                    {"label": "févr. 2017", "value": 120.0},
                    {"label": "mars 2017", "value": 140.0},
                ],
            }
        ],
        "source": "olist_postgres",
    }
    assert payload["visualization"] == expected
    assert payload["charts"] == [expected]
    assert payload["completeness"]["complete"] is True
    assert payload["capability"]["name"] == "revenue_evolution"


def test_revenue_evolution_endpoint_accepts_declared_partials_and_refuses_missing(
    api, monkeypatch
) -> None:
    from agent.core.orchestration.step import StepOutcome

    class PartialStep:
        name = "revenue_evolution"

        def run(self, state):
            state.data["evolution"] = _evolution_payload(
                partial_months=["2017-03"],
                completeness=_incomplete_proof(partial=("2017-03",)),
            )
            state.data["next"] = None
            return StepOutcome(state)

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_evolution.RevenueEvolutionStep",
        lambda: PartialStep(),
    )
    accepted = api.post(
        "/api/revenue/evolution",
        json={"start_date": "2017-01-01", "end_date": "2017-03-15"},
    )
    assert accepted.status_code == 200, accepted.text
    payload = accepted.json()
    assert payload["visualization"]["type"] == "line"
    assert "mois partiels : 2017-03" in payload["visualization"]["subtitle"]

    class MissingStep:
        name = "revenue_evolution"

        def run(self, state):
            state.data["evolution"] = _evolution_payload(
                missing_months=["2017-02"],
                completeness=_incomplete_proof(missing=("2017-02",)),
            )
            state.data["next"] = None
            return StepOutcome(state)

    monkeypatch.setattr(
        "agent.packs.olist.workflows.revenue_evolution.RevenueEvolutionStep",
        lambda: MissingStep(),
    )
    refused = api.post(
        "/api/revenue/evolution",
        json={"start_date": "2017-01-01", "end_date": "2017-03-31"},
    )
    assert refused.status_code == 200, refused.text
    payload = refused.json()
    assert payload["visualization"] is None
    assert payload["charts"] == []
    assert payload["answer"] == "évolution factice"
    detail = api.get(f"/api/runs/{payload['run_id']}").json()
    assert detail["visualization_decision"]["status"] == "rejected"
    assert detail["visualization_decision"]["reason"] == "data_incomplete"


def test_ask_evolution_payload_keeps_chart_evidence_and_decision(api_module) -> None:
    from agent.core.orchestration import RunState

    evolution = _evolution_payload(
        traces=[
            {
                "tool": "get_monthly_revenue",
                "row_count": 3,
                "execution_time_ms": 10,
                "truncated": False,
                "sql_generated": "SELECT 1",
            }
        ],
    )
    state = RunState(
        question="évolution mensuelle du revenu T1 2017",
        data={
            "capability": {"name": "revenue_evolution"},
            "evolution_request": {
                "start": "2017-01-01",
                "end": "2017-03-31",
                "status_filter": None,
            },
        },
    )
    payload = api_module._evolution_payload(
        state,
        evolution,
        api_module.AskRequest(question="évolution mensuelle du revenu T1 2017"),
    )

    assert payload["response"] == "évolution factice"
    assert payload["visualization"]["type"] == "line"
    assert payload["visualization"]["x"]["type"] == "temporal"
    assert payload["charts"] == [payload["visualization"]]
    assert payload["evidence"]["indicator"] == "revenue"
    assert payload["evidence"]["completeness"]["complete"] is True
    assert payload["result"]["valeurs_annexes"]["points"] == evolution["points"]
    assert payload["result"]["valeurs_annexes"]["completeness"]["complete"] is True
    assert payload["trace"]["tool"] == "get_monthly_revenue"
    assert payload["capability"]["name"] == "revenue_evolution"
    assert state.data["visualization_decision"]["status"] == "selected"
    assert state.data["visualization_decision"]["chart_type"] == "line"


def test_ask_evolution_payload_refusal_keeps_response(api_module) -> None:
    from agent.core.orchestration import RunState

    evolution = _evolution_payload(
        completeness=_incomplete_proof(truncated=True),
    )
    state = RunState(
        question="évolution mensuelle du revenu T1 2017",
        data={"capability": {"name": "revenue_evolution"}},
    )
    payload = api_module._evolution_payload(
        state,
        evolution,
        api_module.AskRequest(question="évolution mensuelle du revenu T1 2017"),
    )

    assert payload["response"] == "évolution factice"
    assert payload["charts"] == []
    assert payload["visualization"] is None
    assert state.data["visualization_decision"]["reason"] == "data_truncated"
