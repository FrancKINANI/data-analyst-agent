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
from agent.core.conversation import DEFAULT_RECENT_LIMIT, ConversationStore
from agent.core.postgres import resolve_dsn
from agent.core.telemetry.span import sanitize
from agent.core.types import SqlSafetyError, ToolInputError, UnknownSourceError
from agent.packs.olist import schema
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
CONVERSATIONS_DB = os.environ.get("CONVERSATIONS_DB", "data/conversations.sqlite3")

for _path in (RUNS_DB, SPANS_FILE, CONVERSATIONS_DB):
    os.makedirs(os.path.dirname(_path) or ".", exist_ok=True)
run_store = RunStore(RUNS_DB)
span_recorder = SpanRecorder(SPANS_FILE)
conversation_store = ConversationStore(CONVERSATIONS_DB)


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
    thread_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9._-]+$",
        description=(
            "Conversation à poursuivre ; absent = question isolée. "
            "Le client choisit l'identifiant, le serveur ne l'invente pas."
        ),
    )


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

    Avec un `thread_id`, la question est replacée dans son historique
    (ADR-013) : une question de suivi est réécrite en question autoportante
    avant d'être interprétée. Le modèle ne produit que des paramètres ; ils sont
    validés contre le domaine avant toute requête. Si la question reste ambiguë,
    l'API renvoie une demande de clarification plutôt que de deviner.
    """
    from agent.core.llm import LLMNotConfigured, OpenAICompatibleLLM
    from agent.core.orchestration import Runner, RunState
    from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
    from agent.packs.olist.workflows.resolve_followup import FollowupResolutionStep
    from agent.packs.olist.workflows.revenue_change import RevenueComparisonStep

    try:
        llm = OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    history: list[dict[str, Any]] = []
    summary = None
    if request.thread_id:
        conversation = conversation_store.get_conversation(request.thread_id)
        summary = conversation.summary
        history = [
            turn.to_dict()
            for turn in conversation_store.recent_turns(
                request.thread_id, limit=DEFAULT_RECENT_LIMIT
            )
        ]

    runner = _runner(
        {
            "resolve_followup": FollowupResolutionStep(
                llm=llm, telemetry=span_recorder
            ),
            "interpret_question": QuestionInterpreterStep(
                llm=llm, telemetry=span_recorder
            ),
            "revenue_comparison": RevenueComparisonStep(),
        },
        lambda state: state.data.get(
            "next", "resolve_followup" if history else "interpret_question"
        ),
    )
    state = runner.run(
        RunState(
            question=request.question,
            data={"history": history, "conversation_summary": summary},
        )
    )

    if state.status.value == "needs_input":
        return {
            "status": "needs_input",
            "question": state.pending_question,
            "run_id": state.run_id,
            "thread_id": request.thread_id,
            "interpretation": state.data.get("interpretation"),
        }
    if state.status.value != "done":
        raise HTTPException(
            status_code=422,
            detail=state.error or "La question n'a pas pu être traitée.",
        )

    comparison = state.data.get("comparison", {})

    if request.thread_id:
        conversation_store.append_turn(
            request.thread_id,
            request.question,
            rewritten_question=state.data.get("rewritten_question"),
            periods=state.data.get("periods"),
            result={
                "metric": comparison.get("metric"),
                "currency": comparison.get("currency"),
                "change": comparison.get("change"),
                "base": (comparison.get("base") or {}).get("comparable_revenue"),
                "current": (comparison.get("current") or {}).get("comparable_revenue"),
            },
            run_id=state.run_id,
        )

    return sanitize(_ask_payload(state, comparison, request))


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


@app.get("/api/conversations/{thread_id}", tags=["mémoire"])
def get_conversation(thread_id: str, limit: int = 20) -> dict[str, Any]:
    """Tours conservés d'une conversation : question, réécriture, périodes, run.

    Un `thread_id` inconnu est un objet vide valide, pas une erreur : le client
    peut l'utiliser pour vérifier qu'une conversation existe.
    """
    conversation = conversation_store.get_conversation(thread_id)
    turns = conversation_store.recent_turns(thread_id, limit=limit)
    return sanitize(
        {
            "thread_id": conversation.thread_id,
            "summary": conversation.summary,
            "turns": [turn.to_dict() for turn in turns],
        }
    )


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


def _ask_payload(
    state: RunState, comparison: dict[str, Any], request: AskRequest
) -> dict[str, Any]:
    """Assemble la réponse de `/api/ask` au format d'ADR-008.

    Les champs de preuve sont construits à partir du résultat du parcours, pas
    devinés : la formule et le grain viennent du pack Olist, les tables et
    colonnes des traces SQL réellement exécutées.
    """
    base = comparison.get("base") or {}
    current = comparison.get("current") or {}
    traces = list(comparison.get("traces") or ())
    warnings = list(comparison.get("warnings") or ())
    periods = state.data.get("periods") or {}

    def _range(period: dict[str, Any]) -> str:
        return f"{period.get('start')} → {period.get('end')}"

    status = comparison.get("status_filter")
    if status is None:
        status_filter = ", ".join(schema.EXCLUDED_STATUSES) + " exclus"
    else:
        status_filter = f"seul le statut {status!r} est retenu"

    main_value = current.get("comparable_revenue")
    formatted_value = (
        f"{main_value:,.2f}".replace(",", " ").replace(".", ",")
        + f" {schema.CURRENCY}"
        if isinstance(main_value, (int, float))
        else None
    )

    durations = [
        int(trace["execution_time_ms"])
        for trace in traces
        if isinstance(trace.get("execution_time_ms"), (int, float))
    ]
    rows = [
        int(trace["row_count"])
        for trace in traces
        if isinstance(trace.get("row_count"), (int, float))
    ]

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "response": comparison.get("answer"),
        "evidence": {
            "indicator": comparison.get("metric", "revenue"),
            "formula": comparison.get("definition"),
            "grain": "ligne d'article (order_id, order_item_id)",
            "tables_used": ["olist.orders", "olist.order_items"],
            "columns_used": ["purchase_ts", "price", "order_status"],
            "filters_applied": {
                "period": f"{_range(base)} ; {_range(current)}",
                "status": status_filter,
                "region": "aucun filtre",
                "category": "aucun filtre",
            },
            "sql_query": "\n\n".join(
                str(trace["sql_generated"])
                for trace in traces
                if trace.get("sql_generated")
            ),
            "limitations": warnings,
        },
        "result": {
            "valeur_principale": formatted_value,
            "unite": schema.CURRENCY,
            "valeurs_annexes": {
                "base": base,
                "current": current,
                "change": comparison.get("change"),
            },
        },
        "trace": {
            "tool": "get_monthly_revenue",
            "input": {"periods": periods},
            "execution_time_ms": sum(durations) if durations else None,
            "row_count": sum(rows) if rows else None,
            "tools": traces,
            "steps": [
                event
                for event in state.event_log
                if event.get("type") == "step_started"
            ],
        },
        "limitations_globales": {
            "hors_couverture": (
                f"Les données Olist couvrent {schema.COVERAGE_START} → "
                f"{schema.COVERAGE_END}."
            ),
            # Ce parcours n'inspecte pas les NULL : ne pas prétendre l'avoir fait.
            "donnees_manquantes": (
                "Non évalué par ce parcours ; voir evidence.limitations."
            ),
            "hypotheses": (
                "Montant produit hors fret, fret présenté séparément ; "
                f"statuts appliqués : {status_filter}."
            ),
        },
        "interpretation": state.data.get("interpretation"),
        # ADR-012 : aucune visualisation n'est encore produite. Le champ reste
        # présent et vide pour que le contrat ne soit pas inventé côté client.
        "charts": [],
        "visualization": None,
    }


def _payload(result) -> dict[str, Any]:
    """Sérialise un ToolResult en filtrant les secrets par précaution."""
    return sanitize(result.to_dict())
