"""API FastAPI : expose la découverte des sources et le parcours US1.

L'API ne calcule rien elle-même : elle traduit des requêtes HTTP en appels aux
outils `agent/core/` et `agent/packs/`, et retourne leurs résultats, traces et
avertissements tels quels. C'est la règle d'ADR-010 : le frontend n'a aucun
calcul métier.

Lancement (depuis la racine du projet, `src` sur le PYTHONPATH) :

    PYTHONPATH=src DATABASE_URL=postgresql://… \\
        .venv/bin/uvicorn api.main:app --reload --port 8000

Documentation interactive : http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agent import load_packs
from agent.core import discovery, registry
from agent.core.postgres import resolve_dsn
from agent.core.telemetry.span import sanitize
from agent.core.types import SqlSafetyError, ToolInputError, UnknownSourceError
from agent.packs.olist.schema import MEASURES
from agent.core.orchestration import Runner, RunState, RunStore
from agent.core.telemetry.span import SpanRecorder
from agent.packs.olist.workflows.revenue_change import (
    RevenueComparisonStep,
    compare_revenue_periods,
)

# ---------------------------------------------------------------------------
# Observabilité : tout passage par le runner laisse une trace persistée
# ---------------------------------------------------------------------------

RUNS_DB = os.environ.get("RUNS_DB", "data/runs.sqlite3")
SPANS_FILE = os.environ.get("SPANS_FILE", "data/spans.jsonl")

os.makedirs(os.path.dirname(RUNS_DB) or ".", exist_ok=True)
run_store = RunStore(RUNS_DB)
span_recorder = SpanRecorder(SPANS_FILE)


def _runner(steps: dict[str, Any], router) -> Runner:
    """Runner partagé : chaque exécution est persistée et tracée."""
    return Runner(steps, router, store=run_store, telemetry=span_recorder)


def _describe_run(state) -> dict[str, Any]:
    """Vue lisible d'un run : étapes, événements, résultat, erreur."""
    return sanitize(
        {
            "run_id": state.run_id,
            "question": state.question,
            "status": state.status.value,
            "step_index": state.step_index,
            "attempts": state.attempts,
            "pending_question": state.pending_question,
            "error": state.error,
            "events": state.event_log,
            "data_keys": sorted(state.data),
        }
    )

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Enregistre les packs au démarrage : sans eux, aucun outil n'existe."""
    load_packs()
    yield


app = FastAPI(
    title="Enterprise Data Intelligence API",
    version="0.1.0",
    description=(
        "Découverte des sources de données et parcours analytiques. "
        "Les réponses portent toujours la trace de l'exécution et ses limites."
    ),
    lifespan=lifespan,
)

# Le frontend Next.js tourne sur un autre port en développement.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get(
        "API_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Modèles de requête
# ---------------------------------------------------------------------------


class AskRequest(BaseModel):
    """Corps de `POST /api/ask`."""

    question: str = Field(min_length=3, description="Question en langage naturel.")


class RevenueCompareRequest(BaseModel):
    """Corps de `POST /api/revenue/compare`."""

    base_start: date = Field(description="Début de la période de référence (ISO).")
    base_end: date = Field(description="Fin de la période de référence, incluse.")
    current_start: date = Field(description="Début de la période comparée.")
    current_end: date = Field(description="Fin de la période comparée, incluse.")
    status_filter: str | None = Field(
        default=None,
        description="Statut unique à retenir ; absent = tous sauf canceled et unavailable.",
    )


# ---------------------------------------------------------------------------
# Erreurs
# ---------------------------------------------------------------------------


@app.exception_handler(ToolInputError)
def _tool_input_error(_request, error: ToolInputError):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=422, content={"detail": str(error)})


@app.exception_handler(SqlSafetyError)
def _safety_error(_request, error: SqlSafetyError):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=403, content={"detail": str(error)})


@app.exception_handler(UnknownSourceError)
def _unknown_source(_request, error: UnknownSourceError):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=404, content={"detail": str(error)})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health", tags=["système"])
def health() -> dict[str, Any]:
    """État du service et de son enregistrement de packs."""
    sources = registry.all_sources()
    return {
        "status": "ok",
        "sources": len(sources),
        "tools": len(registry.all_tools()),
        "database_configured": bool(resolve_dsn(sources[0])) if sources else False,
    }


@app.get("/api/sources", tags=["découverte"])
def list_sources(probe: bool = True) -> dict[str, Any]:
    """Sources de données déclarées, avec vérification d'accès optionnelle."""
    from agent.core.discovery import list_data_sources

    result = list_data_sources(probe=probe, dsn=None)
    return _payload(result)


@app.get("/api/sources/{source_id}", tags=["découverte"])
def describe_source(source_id: str, probe: bool = True) -> dict[str, Any]:
    """Contenu, grain, mesures, vocabulaires et outils d'une source."""
    from agent.core.discovery import describe_data_source

    return _payload(describe_data_source(source_id, probe=probe, dsn=None))


@app.get("/api/capabilities", tags=["découverte"])
def list_capabilities() -> dict[str, Any]:
    """Quelle mesure peut être calculée depuis quelle source, par quel outil."""
    from agent.core.discovery import list_capabilities as _list

    return _payload(_list())


@app.post("/api/revenue/compare", tags=["analyse"])
def revenue_compare(request: RevenueCompareRequest) -> dict[str, Any]:
    """Compare le revenu approuvé de deux périodes (US1).

    Retourne valeur, variation absolue et relative, définition, filtres, limites
    et la trace SQL des deux requêtes exécutées.
    """
    state = RunState(
        question=(
            f"compare le revenu {request.base_start}→{request.base_end} "
            f"avec {request.current_start}→{request.current_end}"
        ),
        data={
            "periods": {
                "base": [request.base_start.isoformat(), request.base_end.isoformat()],
                "current": [request.current_start.isoformat(), request.current_end.isoformat()],
                "status_filter": request.status_filter,
            }
        },
    )
    runner = _runner(
        {"revenue_comparison": RevenueComparisonStep()},
        lambda s: s.data.get("next", "revenue_comparison"),
    )
    state = runner.run(state)

    if state.status.value != "done":
        raise HTTPException(
            status_code=422, detail=state.error or "La comparaison n'a pas abouti."
        )

    comparison = state.data.get("comparison")
    if comparison is None:  # garde-fou : une réponse sans résultat serait un bug
        raise HTTPException(status_code=500, detail="Run terminé sans comparaison.")

    return sanitize({**comparison, "run_id": state.run_id})


@app.post("/api/ask", tags=["analyse"])
def ask(request: AskRequest) -> dict[str, Any]:
    """Question en langage naturel → comparaison de revenu (US1).

    Le modèle ne produit que des paramètres ; ils sont validés contre le domaine
    avant toute requête. Si la question est ambiguë, l'API renvoie une demande de
    clarification plutôt que de deviner.
    """
    from agent.core.llm import LLMNotConfigured, OpenAICompatibleLLM
    from agent.core.orchestration import Runner, RunState
    from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
    from agent.packs.olist.workflows.revenue_change import RevenueComparisonStep

    try:
        llm = OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    runner = _runner(
        {
            "interpret_question": QuestionInterpreterStep(
                llm=llm, telemetry=span_recorder
            ),
            "revenue_comparison": RevenueComparisonStep(),
        },
        lambda state: state.data.get("next", "interpret_question"),
    )
    state = runner.run(RunState(question=request.question))

    if state.status.value == "needs_input":
        return {
            "status": "needs_input",
            "question": state.pending_question,
            "run_id": state.run_id,
        }
    if state.status.value != "done":
        raise HTTPException(
            status_code=422,
            detail=state.error or "La question n'a pas pu être traitée.",
        )

    comparison = state.data.get("comparison", {})
    return sanitize(
        {
            "status": "done",
            "run_id": state.run_id,
            "response": comparison.get("answer"),
            "result": {
                "base": comparison.get("base"),
                "current": comparison.get("current"),
                "change": comparison.get("change"),
            },
            "evidence": comparison.get("traces", []),
            "limitations_globales": comparison.get("warnings", []),
            "interpretation": state.data.get("interpretation"),
            "trace": {
                "steps": [
                    event
                    for event in state.event_log
                    if event.get("type") == "step_started"
                ]
            },
        }
    )


@app.get("/api/metrics", tags=["référentiel"])
def metrics() -> dict[str, Any]:
    """Mesures approuvées et leur définition, indépendamment des sources."""
    return {"measures": MEASURES}


@app.get("/api/runs", tags=["monitoring"])
def list_runs(limit: int = 50) -> dict[str, Any]:
    """Derniers runs : c'est la vue d'entrée du monitoring."""
    return {"runs": sanitize(run_store.list_runs(limit=limit))}


@app.get("/api/runs/{run_id}", tags=["monitoring"])
def get_run(run_id: str) -> dict[str, Any]:
    """Détail d'un run : étapes, événements, tentatives, erreur."""
    state = run_store.load(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Run inconnu : {run_id}.")
    return _describe_run(state)


@app.get("/api/runs/{run_id}/result", tags=["monitoring"])
def get_run_result(run_id: str) -> dict[str, Any]:
    """Résultat produit par un run, tel qu'il a été présenté à l'utilisateur."""
    state = run_store.load(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Run inconnu : {run_id}.")
    return sanitize({"run_id": run_id, "data": state.data})


@app.get("/api/spans", tags=["monitoring"])
def list_spans(limit: int = 200) -> dict[str, Any]:
    """Spans écrites (run et étapes), du plus récent au plus ancien."""
    import json
    from pathlib import Path

    path = Path(SPANS_FILE)
    if not path.exists():
        return {"spans": [], "count": 0}
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    spans = []
    for line in reversed(lines):
        try:
            spans.append(json.loads(line))
        except ValueError:
            continue
    return {"spans": sanitize(spans), "count": len(spans)}


@app.get("/api/stats", tags=["monitoring"])
def stats() -> dict[str, Any]:
    """Indicateurs d'exploitation : volumes, durées, erreurs."""
    import json
    from collections import Counter
    from pathlib import Path

    runs = run_store.list_runs(limit=500)
    statuses = Counter(run["status"] for run in runs)

    durations: list[int] = []
    path = Path(SPANS_FILE)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                span = json.loads(line)
            except ValueError:
                continue
            if span.get("name") == "run" and span.get("duration_ms") is not None:
                durations.append(int(span["duration_ms"]))

    durations.sort()
    median = durations[len(durations) // 2] if durations else None
    return {
        "runs": len(runs),
        "by_status": dict(statuses),
        "durations_ms": {
            "count": len(durations),
            "median": median,
            "max": durations[-1] if durations else None,
        },
    }


def _payload(result) -> dict[str, Any]:
    """Sérialise un ToolResult en filtrant les secrets par précaution."""
    return sanitize(result.to_dict())
