"""API FastAPI : expose la découverte des sources et le parcours US1.

L'API ne calcule rien elle-même : elle traduit des requêtes HTTP en appels aux
outils `agent/core/` et `agent/packs/`, et retourne leurs résultats, traces et
avertissements tels quels. C'est la règle d'ADR-010 : le frontend n'a aucun
calcul métier.

Lancement (depuis la racine du projet, `src` sur le PYTHONPATH) :

    PYTHONPATH=src DATABASE_URL=postgresql://… \\
        .venv/bin/uvicorn api.main:app --reload --port 8000

Documentation interactive : http://127.0.0.1:8000/api/docs
"""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from pydantic import BaseModel, Field

from agent import load_packs
from agent.core import capabilities, registry, semantic
from agent.core.chart_selection import build_public_chart
from agent.core.conversation import DEFAULT_RECENT_LIMIT, ConversationStore
from agent.core.postgres import resolve_dsn, close_all_pools
from agent.core.telemetry.span import sanitize, SpanRecorder
from agent.core.types import (
    SourceUnavailable,
    SqlSafetyError,
    ToolInputError,
    UnknownSourceError,
)
from agent.packs.olist import schema
from agent.core.orchestration import Runner, RunState, RunStore
from api.budget import BudgetExceeded, DailyUsageBudget
from api.security import Principal, get_principal, require_admin
from agent.packs.olist.workflows.revenue_change import RevenueComparisonStep

# ---------------------------------------------------------------------------
# Observabilité : tout passage par le runner laisse une trace persistée
# ---------------------------------------------------------------------------

RUNS_DB = os.environ.get("RUNS_DB", "data/runs.sqlite3")
SPANS_FILE = os.environ.get("SPANS_FILE", "data/spans.jsonl")
CONVERSATIONS_DB = os.environ.get("CONVERSATIONS_DB", "data/conversations.sqlite3")
BUDGET_DB = os.environ.get("BUDGET_DB", "data/budget.sqlite3")
MAX_QUESTION_LENGTH = 4000

logger = logging.getLogger("onda.api")

# Cause d'échec → code HTTP. Une panne fournisseur n'est pas une question invalide.
FAILURE_STATUS: dict[str, int] = {
    "provider_timeout": 504,
    "provider_unavailable": 503,
    "provider_auth": 502,
    "provider_invalid_response": 502,
    "provider_not_configured": 503,
    "source_unavailable": 503,
    "validation": 422,
}

for _path in (RUNS_DB, SPANS_FILE, CONVERSATIONS_DB):
    os.makedirs(os.path.dirname(_path) or ".", exist_ok=True)
run_store = RunStore(RUNS_DB)
span_recorder = SpanRecorder(SPANS_FILE)
conversation_store = ConversationStore(CONVERSATIONS_DB)
usage_budget = DailyUsageBudget(BUDGET_DB)


def _runner(steps: dict[str, Any], router) -> Runner:
    """Runner partagé : chaque exécution est persistée et tracée."""
    return Runner(steps, router, store=run_store, telemetry=span_recorder)


def _selected_capability(state) -> Any:
    """Nom de la capacité choisie, ou `None` pour un run antérieur à la trace."""
    selected = state.data.get("capability")
    return selected.get("name") if isinstance(selected, dict) else selected


def capability_metadata(
    name: str,
    *,
    dimension: str | None = None,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Métadonnée `capability` d'ADR-008, identique sur tous les endpoints.

    Le nom, le type, la source et les mesures viennent du registre : l'API ne
    recopie pas le catalogue. Les arguments effectivement retenus sont joints
    quand la capacité en reçoit.
    """
    capability = capabilities.get_capability(name)
    # La source réellement visée prime sur la valeur déclarative du registre.
    source_id = (arguments or {}).get("source_id") or capability.source_id
    return {
        "name": capability.name,
        "kind": capability.kind,
        "source_id": source_id,
        "measures": list(capability.measures),
        "dimension": dimension,
        "executable": capability.handler is not None,
        "arguments": dict(arguments or {}),
    }


def canonical_definition(definition: semantic.MeasureDefinition) -> dict[str, Any]:
    """Définition de référence, telle qu'elle est écrite dans `measures.json`."""
    return {
        "measure": definition.id,
        "version": definition.version,
        "status": definition.status,
        "text": definition.definition,
        "formula": definition.formula,
        "unit": definition.unit,
        "default_filters": dict(definition.default_filters),
        "source": "measures.json",
    }


def effective_calculation(
    definition: semantic.MeasureDefinition,
    *,
    status_filter: str | None,
    period: str,
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    """Population réellement calculée : filtre effectif, formule appliquée, portée.

    N3 : un filtre fourni à l'exécution ne réécrit jamais la définition de
    référence. Cette vue dit ce qui a été filtré, et rappelle que la définition
    citée par ailleurs reste la définition par défaut.
    """
    default_exclusions = list(definition.default_filters.get("exclude_status") or ())
    if status_filter is None:
        status_scope = (
            "population par défaut de la mesure"
            + (
                " (statuts exclus : " + ", ".join(default_exclusions) + ")"
                if default_exclusions
                else " (aucun statut exclu par défaut)"
            )
        )
        exclusions = default_exclusions
        formula_applied = definition.formula
        if default_exclusions:
            quoted = ", ".join(f"'{status}'" for status in default_exclusions)
            formula_applied += f" WHERE orders.status NOT IN ({quoted})"
    else:
        status_scope = (
            f"population restreinte au statut {status_filter!r} ; les autres "
            "statuts ne sont pas comptés, y compris ceux que la définition de "
            "référence exclut"
        )
        exclusions = [
            status for status in schema.ORDER_STATUSES if status != status_filter
        ]
        formula_applied = f"{definition.formula} WHERE orders.status = '{status_filter}'"

    effective_limitations = list(limitations or ())
    if status_filter is not None:
        note = (
            f"Le filtre de statut effectif ({status_filter!r}) diffère du filtre "
            "par défaut de la mesure : la définition de référence est citée "
            "mais ne décrit pas cette population."
        )
        if note not in effective_limitations:
            effective_limitations.insert(0, note)

    return {
        "status_filter": status_filter,
        "status_exclusions": list(exclusions),
        "status_scope": status_scope,
        "formula_applied": formula_applied,
        "period": period,
        "scope": "lignes d'article de olist.orders jointes à olist.order_items",
        "limitations": effective_limitations,
    }


def _describe_run(state) -> dict[str, Any]:
    """Vue lisible d'un run : étapes, événements, résultat, erreur."""
    return sanitize(
        {
            "run_id": state.run_id,
            "question": state.question,
            "status": state.status.value,
            "capability": _selected_capability(state),
            "step_index": state.step_index,
            "attempts": state.attempts,
            "pending_question": state.pending_question,
            "error": state.error,
            "events": state.event_log,
            "data_keys": sorted(state.data),
            # Décision de visualisation : motif stable, utile à la supervision.
            "visualization_decision": state.data.get("visualization_decision"),
        }
    )

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Enregistre les packs au démarrage : sans eux, aucun outil n'existe."""
    load_packs()
    yield
    close_all_pools()


app = FastAPI(
    title="Enterprise Data Intelligence API",
    version="0.1.0",
    description=(
        "Découverte des sources de données et parcours analytiques. "
        "Les réponses portent toujours la trace de l'exécution et ses limites."
    ),
    docs_url=None,
    openapi_url=None,
    redoc_url=None,
    lifespan=lifespan,
    dependencies=[Depends(get_principal)],
)

# CORS is for direct API clients only; it is not an authorization boundary.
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

    question: str = Field(
        min_length=3,
        max_length=MAX_QUESTION_LENGTH,
        description="Question en langage naturel.",
    )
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
    objective: Literal["decomposition", "composition", "segment_comparison"] | None = Field(
        default=None,
        description=(
            "Intention de graphique explicite pour une décomposition "
            "(`composition` ou `segment_comparison`) ; absente = objectif "
            "déduit de la question par l'interpréteur (défaut `decomposition`)."
        ),
    )


class ConversationUpdate(BaseModel):
    """Corps de `PATCH /api/conversations/{thread_id}`."""

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Nouveau titre ; les espaces de début et de fin sont retirés.",
    )
    archived: bool | None = Field(
        default=None,
        description="`true` archive (masque de la liste active), `false` restaure.",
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


class RevenueEvolutionRequest(BaseModel):
    """Corps de `POST /api/revenue/evolution` (courbe mensuelle)."""

    start_date: date = Field(description="Début de la période (ISO).")
    end_date: date = Field(description="Fin de la période, incluse.")
    status_filter: str | None = Field(
        default=None,
        description="Statut unique à retenir ; absent = tous sauf canceled et unavailable.",
    )


class RevenueDriversRequest(RevenueCompareRequest):
    """Corps de `POST /api/revenue/drivers` (US2)."""

    dimension: Literal["category", "customer_state"] = Field(
        default="category",
        description="Axe de décomposition déclaré dans le registre sémantique.",
    )
    top: int = Field(
        default=12,
        ge=1,
        le=50,
        description="Nombre de segments détaillés ; le reste est agrégé en « autres ».",
    )
    objective: Literal["decomposition", "composition", "segment_comparison"] = Field(
        default="decomposition",
        description=(
            "Intention de graphique : contributions (`bar`, défaut), "
            "composition empilée (`stacked_bar`) ou comparaison par segment "
            "(`grouped_bar`)."
        ),
    )


# ---------------------------------------------------------------------------
# Erreurs
# ---------------------------------------------------------------------------


def _failure_status(state: RunState) -> int:
    """Code HTTP d'un run échoué : une panne de dépendance n'est pas un 422."""
    failure = state.data.get("failure") or {}
    kind = failure.get("kind") if isinstance(failure, dict) else None
    return FAILURE_STATUS.get(str(kind), 422)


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


@app.exception_handler(SourceUnavailable)
def _source_unavailable(_request, error: SourceUnavailable):
    """Base arrêtée ou pool saturé : erreur de dépendance, pas une question invalide.

    Aucun DSN, aucune trace SQL n'est renvoyée. Le client peut réessayer : le
    pool se rétablit de lui-même dès que la base répond.
    """
    from fastapi.responses import JSONResponse

    logger.warning(json.dumps({"event": "source_unavailable", "error": str(error)}))
    return JSONResponse(status_code=503, content={"detail": str(error)})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/openapi.json", include_in_schema=False)
def openapi_schema(principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Expose the API schema only to an authenticated principal."""
    return app.openapi()


@app.get("/api/docs", include_in_schema=False)
def api_docs(principal: Principal = Depends(get_principal)):
    """Serve interactive docs through the authenticated same-origin proxy."""
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} - Swagger UI",
    )


@app.get("/api/redoc", include_in_schema=False)
def api_redoc(principal: Principal = Depends(get_principal)):
    """Serve ReDoc through the authenticated same-origin proxy."""
    return get_redoc_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} - ReDoc",
    )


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


@app.get("/api/sources/{source_id}/schema", tags=["découverte"])
def describe_source_schema(
    source_id: str, table: str | None = None
) -> dict[str, Any]:
    """Métadonnées réelles d'une source autorisée : colonnes, types, clés, commentaires.

    Lecture seule, bornée aux tables déclarées, aucune ligne métier. Distinct du
    registre, qui dit seulement ce que le système a le droit de connaître.
    """
    from agent.core.introspection import describe_schema

    return _payload(describe_schema(source_id, table=table, dsn=None))


@app.get("/api/capabilities", tags=["découverte"])
def list_capabilities() -> dict[str, Any]:
    """Mesures calculables et capacités sélectionnables par le modèle.

    `rows` décrit la matrice mesure × source × outil ; `selectable` est le
    catalogue fermé que le modèle peut choisir, introspection comprise.
    """
    from agent.core.discovery import list_capabilities as _list

    payload = _payload(_list())
    payload["selectable"] = capabilities.catalogue_payload()
    return payload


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
            },
            # N6 : la capacité est inscrite dans l'exécution, pas seulement dans
            # la réponse HTTP ; la supervision la retrouve comme pour /api/ask.
            "capability": capability_metadata("revenue_comparison"),
        },
    )
    runner = _runner(
        {"revenue_comparison": RevenueComparisonStep()},
        lambda s: s.data.get("next", "revenue_comparison"),
    )
    state = runner.run(state)

    if state.status.value != "done":
        raise HTTPException(
            status_code=_failure_status(state),
            detail=state.error or "La comparaison n'a pas abouti.",
        )

    comparison = state.data.get("comparison")
    if comparison is None:  # garde-fou : une réponse sans résultat serait un bug
        raise HTTPException(status_code=500, detail="Run terminé sans comparaison.")

    chart = _visualization(state, "revenue_comparison", comparison)
    return sanitize(
        {
            **comparison,
            "run_id": state.run_id,
            "capability": capability_metadata("revenue_comparison"),
            "charts": [chart] if chart else [],
            "visualization": chart,
        }
    )


@app.post("/api/revenue/evolution", tags=["analyse"])
def revenue_evolution(request: RevenueEvolutionRequest) -> dict[str, Any]:
    """Expose le revenu mensuel (série existante de `get_monthly_revenue`).

    Aucune nouvelle formule, aucune période fabriquée : seuls les mois présents
    sont renvoyés, et la preuve de complétude signale mois partiels, manquants
    ou résultat tronqué.
    """
    from agent.packs.olist.workflows.revenue_evolution import RevenueEvolutionStep

    state = RunState(
        question=(
            f"évolution mensuelle du revenu {request.start_date}→{request.end_date}"
        ),
        data={
            "evolution_request": {
                "start": request.start_date.isoformat(),
                "end": request.end_date.isoformat(),
                "status_filter": request.status_filter,
            },
            "capability": capability_metadata("revenue_evolution"),
        },
    )
    runner = _runner(
        {"revenue_evolution": RevenueEvolutionStep()},
        lambda s: s.data.get("next", "revenue_evolution"),
    )
    state = runner.run(state)
    if state.status.value != "done":
        raise HTTPException(
            status_code=_failure_status(state),
            detail=state.error or "La série mensuelle n'a pas abouti.",
        )

    evolution = state.data.get("evolution")
    if evolution is None:
        raise HTTPException(status_code=500, detail="Run terminé sans série mensuelle.")

    chart = _visualization(state, "revenue_evolution", evolution)
    return sanitize(
        {
            **evolution,
            "run_id": state.run_id,
            "capability": capability_metadata("revenue_evolution"),
            "charts": [chart] if chart else [],
            "visualization": chart,
        }
    )


@app.post("/api/revenue/drivers", tags=["analyse"])
def revenue_drivers(request: RevenueDriversRequest) -> dict[str, Any]:
    """Décompose la variation de revenu par catégorie ou par État (US2).

    La somme des segments réconcilie le total de période à 0,01 BRL près ; un
    écart éventuel est renvoyé, jamais réparti en silence. La réponse précise
    qu'une décomposition décrit où la variation s'est produite, pas pourquoi.
    """
    from agent.packs.olist.workflows.revenue_drivers import RevenueDriversStep

    state = RunState(
        question=(
            "décompose la variation de revenu "
            f"{request.base_start}→{request.base_end} vs "
            f"{request.current_start}→{request.current_end} par {request.dimension}"
        ),
        data={
            "periods": {
                "base": [request.base_start.isoformat(), request.base_end.isoformat()],
                "current": [
                    request.current_start.isoformat(),
                    request.current_end.isoformat(),
                ],
                "status_filter": request.status_filter,
            },
            "dimension": request.dimension,
            "top": request.top,
            "capability": capability_metadata(
                "revenue_drivers", dimension=request.dimension
            ),
        },
    )
    runner = _runner(
        {"revenue_drivers": RevenueDriversStep()},
        lambda s: s.data.get("next", "revenue_drivers"),
    )
    state = runner.run(state)

    if state.status.value != "done":
        raise HTTPException(
            status_code=_failure_status(state),
            detail=state.error or "La décomposition n'a pas abouti.",
        )

    decomposition = state.data.get("decomposition")
    if decomposition is None:  # garde-fou : une réponse sans résultat serait un bug
        raise HTTPException(status_code=500, detail="Run terminé sans décomposition.")

    chart = _visualization(
        state, "revenue_drivers", decomposition, objective=request.objective
    )
    return sanitize(
        {
            **decomposition,
            "run_id": state.run_id,
            "capability": capability_metadata(
                "revenue_drivers", dimension=request.dimension
            ),
            "charts": [chart] if chart else [],
            "visualization": chart,
        }
    )


@app.post("/api/ask", tags=["analyse"])
def ask(
    request: AskRequest,
    response: Response,
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Question en langage naturel → comparaison de revenu (US1).

    Avec un `thread_id`, la question est replacée dans son historique
    (ADR-013) : une question de suivi est réécrite en question autoportante
    avant d'être interprétée. Le modèle ne produit que des paramètres ; ils sont
    validés contre le domaine avant toute requête. Si la question reste ambiguë,
    l'API renvoie une demande de clarification plutôt que de deviner.
    """
    from agent.core.capabilities import CapabilityStep
    from agent.core.llm import LLMNotConfigured, OpenAICompatibleLLM
    from agent.core.orchestration import Runner, RunState
    from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
    from agent.packs.olist.workflows.resolve_followup import FollowupResolutionStep
    from agent.packs.olist.workflows.converse import DialogueStep
    from agent.packs.olist.workflows.order_count import OrderCountStep
    from agent.packs.olist.workflows.revenue_change import RevenueComparisonStep
    from agent.packs.olist.workflows.revenue_drivers import RevenueDriversStep
    from agent.packs.olist.workflows.revenue_evolution import RevenueEvolutionStep
    from agent.packs.olist.workflows.temporal import TemporalFollowupStep

    request_id = uuid4().hex[:12]
    response.headers["X-Request-ID"] = request_id

    history: list[dict[str, Any]] = []
    summary = None
    if request.thread_id:
        conversation = conversation_store.get_conversation(
            request.thread_id,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation inconnue.")
        summary = conversation.summary
        history = [
            turn.to_dict(include_response=False)
            for turn in conversation_store.recent_turns(
                request.thread_id,
                limit=DEFAULT_RECENT_LIMIT,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        ]

    try:
        llm = OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    runner = _runner(
        {
            "resolve_followup": FollowupResolutionStep(
                llm=llm,
                telemetry=span_recorder,
                usage_budget=usage_budget,
                principal_id=principal.audit_id,
            ),
            "interpret_question": QuestionInterpreterStep(
                llm=llm,
                telemetry=span_recorder,
                usage_budget=usage_budget,
                principal_id=principal.audit_id,
            ),
            "resolve_temporal_followup": TemporalFollowupStep(),
            "capability": CapabilityStep(),
            "converse": DialogueStep(
                llm=llm,
                telemetry=span_recorder,
                usage_budget=usage_budget,
                principal_id=principal.audit_id,
            ),
            "revenue_comparison": RevenueComparisonStep(),
            "revenue_drivers": RevenueDriversStep(),
            "revenue_evolution": RevenueEvolutionStep(),
            "order_count": OrderCountStep(),
        },
        lambda state: state.data.get(
            "next", "resolve_temporal_followup" if history else "interpret_question"
        ),
    )
    try:
        state = runner.run(
            RunState(
                question=request.question,
                data={
                    "history": history,
                    "conversation_summary": summary,
                    "request_id": request_id,
                    "visualization_objective": request.objective,
                },
            )
        )
    except BudgetExceeded as error:
        raise HTTPException(status_code=429, detail=str(error)) from error

    if state.status.value == "needs_input":
        return {
            "status": "needs_input",
            "question": state.pending_question,
            "run_id": state.run_id,
            "thread_id": request.thread_id,
            "interpretation": state.data.get("interpretation"),
        }
    if state.status.value != "done":
        failure = state.data.get("failure") or {}
        kind = failure.get("kind") if isinstance(failure, dict) else None
        status_code = _failure_status(state)
        # Journal structuré : identifiants et cause, jamais le prompt ni la clé.
        logger.warning(
            json.dumps(
                {
                    "event": "ask_failed",
                    "request_id": request_id,
                    "run_id": state.run_id,
                    "status": status_code,
                    "kind": kind,
                    "step": failure.get("step") if isinstance(failure, dict) else None,
                }
            )
        )
        raise HTTPException(
            status_code=status_code,
            detail=state.error or "La question n'a pas pu être traitée.",
            headers={"X-Request-ID": request_id},
        )

    if state.data.get("dialogue"):
        payload = sanitize(_dialogue_payload(state, request))
        if request.thread_id:
            conversation_store.append_turn(
                request.thread_id,
                request.question,
                rewritten_question=state.data.get("rewritten_question"),
                result={"capability": "converse"},
                run_id=state.run_id,
                response=payload,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        return payload

    if state.data.get("capability_result"):
        payload = sanitize(_capability_payload(state, request))
        if request.thread_id:
            conversation_store.append_turn(
                request.thread_id,
                request.question,
                rewritten_question=state.data.get("rewritten_question"),
                result={
                    "capability": (state.data.get("capability") or {}).get("name")
                },
                run_id=state.run_id,
                response=payload,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        return payload

    if state.data.get("decomposition"):
        decomposition = state.data["decomposition"]
        payload = sanitize(_drivers_payload(state, decomposition, request))
        if request.thread_id:
            conversation_store.append_turn(
                request.thread_id,
                request.question,
                rewritten_question=state.data.get("rewritten_question"),
                periods=state.data.get("periods"),
                result={
                    "capability": "revenue_drivers",
                    "metric": decomposition.get("metric"),
                    "dimension": decomposition.get("dimension"),
                    "change": decomposition.get("change"),
                    "reconciled": decomposition.get("reconciled"),
                },
                run_id=state.run_id,
                response=payload,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        return payload

    if state.data.get("order_count"):
        order_count = state.data["order_count"]
        payload = sanitize(_order_count_payload(state, order_count, request))
        if request.thread_id:
            conversation_store.append_turn(
                request.thread_id,
                request.question,
                rewritten_question=state.data.get("rewritten_question"),
                periods={"order_count": order_count.get("period")},
                result={
                    "capability": "order_count",
                    "metric": order_count.get("metric"),
                    "value": order_count.get("value"),
                },
                run_id=state.run_id,
                response=payload,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        return payload

    if state.data.get("evolution"):
        evolution = state.data["evolution"]
        payload = sanitize(_evolution_payload(state, evolution, request))
        if request.thread_id:
            conversation_store.append_turn(
                request.thread_id,
                request.question,
                rewritten_question=state.data.get("rewritten_question"),
                periods={"evolution": evolution.get("period")},
                result={
                    "capability": "revenue_evolution",
                    "metric": evolution.get("metric"),
                    "period": evolution.get("period"),
                    "completeness": evolution.get("completeness"),
                },
                run_id=state.run_id,
                response=payload,
                user_id=principal.user_id,
                tenant_id=principal.tenant_id,
            )
        return payload

    comparison = state.data.get("comparison", {})
    payload = sanitize(_ask_payload(state, comparison, request))

    if request.thread_id:
        conversation_store.append_turn(
            request.thread_id,
            request.question,
            rewritten_question=state.data.get("rewritten_question"),
            periods=state.data.get("periods"),
            result={
                "capability": "revenue_comparison",
                "metric": comparison.get("metric"),
                "currency": comparison.get("currency"),
                "change": comparison.get("change"),
                "base": (comparison.get("base") or {}).get("comparable_revenue"),
                "current": (comparison.get("current") or {}).get("comparable_revenue"),
            },
            run_id=state.run_id,
            response=payload,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        )

    return payload


@app.get("/api/metrics", tags=["référentiel"])
def metrics() -> dict[str, Any]:
    """Registre sémantique : définitions complètes, versionnées et statuées.

    L'API ne recopie aucune définition : elle sérialise le registre unique. Les
    outils sont rattachés à chaque indicateur pour rendre la capacité visible.
    """
    tools = registry.all_tools()
    measures = {
        definition.id: semantic.with_tools(
            definition.id,
            [spec.name for spec in tools if definition.id in spec.measures],
        ).to_dict()
        for definition in semantic.all_measures()
    }
    dimensions = {
        definition.id: definition.to_dict()
        for definition in semantic.all_dimensions()
    }
    return {
        "measures": measures,
        "count": len(measures),
        "dimensions": dimensions,
    }


@app.get("/api/runs", tags=["monitoring"], dependencies=[Depends(require_admin)])
def list_runs(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
    """Derniers runs : c'est la vue d'entrée du monitoring."""
    return {"runs": sanitize(run_store.list_runs(limit=limit))}


@app.get("/api/runs/{run_id}", tags=["monitoring"], dependencies=[Depends(require_admin)])
def get_run(run_id: str) -> dict[str, Any]:
    """Détail d'un run : étapes, événements, tentatives, erreur."""
    state = run_store.load(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Run inconnu : {run_id}.")
    return _describe_run(state)


@app.get(
    "/api/runs/{run_id}/result",
    tags=["monitoring"],
    dependencies=[Depends(require_admin)],
)
def get_run_result(run_id: str) -> dict[str, Any]:
    """Résultat produit par un run, tel qu'il a été présenté à l'utilisateur."""
    state = run_store.load(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Run inconnu : {run_id}.")
    return sanitize({"run_id": run_id, "data": state.data})


@app.get("/api/conversations", tags=["mémoire"])
def list_conversations(
    include_archived: bool = Query(default=False),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Conversations du principal, de la plus récemment active à la plus ancienne."""
    conversations = conversation_store.list_conversations(
        include_archived=include_archived,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    return sanitize({"conversations": [item.to_dict() for item in conversations]})


@app.get("/api/conversations/{thread_id}", tags=["mémoire"])
def get_conversation(
    thread_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Tours conservés d'une conversation : question, réécriture, périodes, run.

    Un `thread_id` inconnu est un objet vide valide, pas une erreur : le client
    peut l'utiliser pour vérifier qu'une conversation existe.
    """
    conversation = conversation_store.get_conversation(
        thread_id,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation inconnue.")
    turns = conversation_store.recent_turns(
        thread_id,
        limit=limit,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    return sanitize(
        {
            "thread_id": conversation.thread_id,
            "title": conversation.title,
            "summary": conversation.summary,
            "archived": conversation.archived,
            "updated_at": conversation.updated_at,
            "turns": [turn.to_dict() for turn in turns],
        }
    )


@app.patch("/api/conversations/{thread_id}", tags=["mémoire"])
def update_conversation(
    thread_id: str,
    request: ConversationUpdate,
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Renomme et/ou archive une conversation détenue par le principal."""
    if request.title is None and request.archived is None:
        raise HTTPException(status_code=422, detail="Aucune modification demandée.")
    if request.title is not None:
        title = request.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Le titre ne peut pas être vide.")
        if not conversation_store.rename_conversation(
            thread_id,
            title,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        ):
            raise HTTPException(status_code=404, detail="Conversation inconnue.")
    if request.archived is not None:
        if not conversation_store.set_archived(
            thread_id,
            request.archived,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        ):
            raise HTTPException(status_code=404, detail="Conversation inconnue.")
    conversation = conversation_store.get_conversation(
        thread_id,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation inconnue.")
    return sanitize(
        {
            "thread_id": thread_id,
            "title": conversation.title,
            "archived": conversation.archived,
            "updated_at": conversation.updated_at,
        }
    )


@app.delete("/api/conversations/{thread_id}", tags=["mémoire"])
def delete_conversation(
    thread_id: str,
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Supprime une conversation et ses tours ; inconnue ou étrangère = 404."""
    deleted = conversation_store.delete_conversation(
        thread_id,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation inconnue.")
    return {"deleted": True, "thread_id": thread_id}


@app.post("/api/conversations/{thread_id}/summary", tags=["mémoire"])
def refresh_conversation_summary(
    thread_id: str,
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    """Génère et conserve le résumé de session d'une conversation.

    Explicite : la génération coûte un appel au modèle, on ne l'impose pas à
    chaque tour. Le résumé produit est ensuite relu par la réécriture des
    questions de suivi. Un échec du modèle conserve l'ancien résumé.
    """
    from agent.core.conversation.summary import generate_summary
    from agent.core.llm import LLMNotConfigured, OpenAICompatibleLLM
    from agent.core.llm.tracing import TracedLLM

    conversation = conversation_store.get_conversation(
        thread_id,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation inconnue.")

    try:
        llm = OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    if not conversation.turns:
        raise HTTPException(
            status_code=422, detail="Aucun tour à résumer pour ce thread."
        )

    try:
        summary = generate_summary(
            TracedLLM(
                llm,
                span_recorder,
                budget=usage_budget,
                principal_id=principal.audit_id,
            ),
            conversation.turns,
            conversation.summary,
        )
    except BudgetExceeded as error:
        raise HTTPException(status_code=429, detail=str(error)) from error
    if summary is None:
        raise HTTPException(
            status_code=502,
            detail=(
                "Le modèle n'a pas produit de résumé exploitable ; "
                "l'ancien résumé est conservé."
            ),
        )

    conversation_store.set_summary(
        thread_id,
        summary,
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
    )
    return sanitize(
        {
            "thread_id": thread_id,
            "summary": summary,
            "turns_covered": len(conversation.turns),
        }
    )


@app.get("/api/spans", tags=["monitoring"], dependencies=[Depends(require_admin)])
def list_spans(limit: int = Query(default=200, ge=1, le=500)) -> dict[str, Any]:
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


@app.get("/api/usage", tags=["monitoring"], dependencies=[Depends(require_admin)])
def llm_usage(principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Usage LLM du jour : réel rapporté, estimé, plafonds et restant.

    Les tokens estimés (fournisseur sans usage) sont comptés à part : un plafond
    de sécurité n'est pas une consommation mesurée.
    """
    return usage_budget.snapshot(principal.audit_id)


@app.get("/api/stats", tags=["monitoring"], dependencies=[Depends(require_admin)])
def stats(principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Indicateurs d'exploitation : volumes, durées, erreurs, budget LLM.

    Le budget est exposé ici pour qu'une campagne ne s'arrête pas en 429 sans
    préavis (D4) ; le détail réel/estimé reste disponible sur `/api/usage`.
    """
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
    usage = usage_budget.snapshot(principal.audit_id)
    return {
        "runs": len(runs),
        "by_status": dict(statuses),
        "durations_ms": {
            "count": len(durations),
            "median": median,
            "max": durations[-1] if durations else None,
        },
        "llm_usage": {
            "date": usage["date"],
            "calls": usage["calls"],
            "remaining": usage["remaining"],
            "tokens_reported": usage["tokens_reported"],
            "tokens_estimated": usage["tokens_estimated"],
            "tokens_reserved": usage["tokens_reserved"],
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

    definition = semantic.get_measure(comparison.get("metric") or "revenue")
    tables_used = sorted(
        {f"olist.{column.split('.')[0]}" for column in definition.required_columns}
    )
    columns_used = [column.split(".")[-1] for column in definition.required_columns]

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
    chart = _visualization(state, "revenue_comparison", comparison)
    effective = effective_calculation(
        definition,
        status_filter=status,
        period=f"{_range(base)} ; {_range(current)}",
        limitations=warnings,
    )

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "response": comparison.get("answer"),
        "capability": capability_metadata("revenue_comparison"),
        "evidence": {
            "indicator": definition.id,
            "indicator_version": definition.version,
            # Formule mathématique de la mesure : stable, jamais réécrite par un
            # filtre d'exécution (N3).
            "formula": definition.formula,
            "definition": definition.definition,
            "canonical_definition": canonical_definition(definition),
            "effective_calculation": effective,
            "limitations": effective["limitations"],
            "grain": definition.grain_description or definition.grain,
            "tables_used": tables_used,
            "columns_used": columns_used,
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
            "completeness": comparison.get("completeness"),
        },
        "result": {
            "valeur_principale": formatted_value,
            "unite": schema.CURRENCY,
            "valeurs_annexes": {
                "base": base,
                "current": current,
                "change": comparison.get("change"),
                "completeness": comparison.get("completeness"),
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
        # ADR-012 : spec déclaratif, aucun code exécuté. Le champ reste présent
        # et vide si aucune donnée ne permet de le construire.
        "charts": _charts(chart),
        "visualization": chart,
    }


def _visualization(
    state: RunState,
    capability: str,
    result: dict[str, Any],
    *,
    objective: str | None = None,
) -> dict[str, Any] | None:
    """Applique la politique de sélection puis l'adaptateur public.

    La décision est conservée dans l'état du run (motif stable) avant d'être
    persistée, sans être exposée dans le contrat public de la réponse.
    """
    executed = (state.data.get("capability") or {}).get("name") or capability
    objective = objective or state.data.get("visualization_objective")
    chart, decision = build_public_chart(
        capability,
        result,
        executed_capability=executed,
        objective=objective,
    )
    state.data["visualization_decision"] = decision.to_dict()
    run_store.save(state)
    return chart


def _charts(chart: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [chart] if chart else []


def _evolution_payload(
    state: RunState, evolution: dict[str, Any], request: AskRequest
) -> dict[str, Any]:
    """Réponse d'évolution mensuelle, au format ADR-008."""
    definition = semantic.get_measure(evolution.get("metric") or "revenue")
    traces = list(evolution.get("traces") or ())
    warnings = list(evolution.get("warnings") or ())
    period = evolution.get("period") or {}
    points = list(evolution.get("points") or ())
    chart = _visualization(state, "revenue_evolution", evolution)

    status = evolution.get("status_filter")
    if status is None:
        status_filter = ", ".join(schema.EXCLUDED_STATUSES) + " exclus"
    else:
        status_filter = f"seul le statut {status!r} est retenu"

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
    span = f"{period.get('start')} → {period.get('end')}"

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "capability": capability_metadata("revenue_evolution"),
        "response": evolution.get("answer"),
        "evidence": {
            "indicator": definition.id,
            "indicator_version": definition.version,
            "formula": definition.formula,
            "definition": definition.definition,
            "canonical_definition": canonical_definition(definition),
            "effective_calculation": effective_calculation(
                definition,
                status_filter=status,
                period=span,
                limitations=warnings,
            ),
            "grain": definition.grain_description or definition.grain,
            "tables_used": sorted(
                {f"olist.{column.split('.')[0]}" for column in definition.required_columns}
            ),
            "columns_used": [
                column.split(".")[-1] for column in definition.required_columns
            ],
            "filters_applied": {
                "period": span,
                "status": status_filter,
                "region": "aucun filtre",
                "category": "aucun filtre",
            },
            "sql_query": "\n\n".join(
                str(trace.get("sql_generated"))
                for trace in traces
                if trace.get("sql_generated")
            ),
            "limitations": warnings,
            "completeness": evolution.get("completeness"),
        },
        "result": {
            "valeur_principale": None,
            "unite": schema.CURRENCY,
            "valeurs_annexes": {
                "period": period,
                "points": points,
                "partial_months": evolution.get("partial_months") or [],
                "missing_months": evolution.get("missing_months") or [],
                "completeness": evolution.get("completeness"),
            },
        },
        "trace": {
            "tool": "get_monthly_revenue",
            "input": {"periods": state.data.get("evolution_request")},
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
            "donnees_manquantes": (
                "Non évalué par ce parcours ; voir evidence.completeness et "
                "evidence.limitations."
            ),
            "hypotheses": (
                "Série mensuelle descriptive, sans prévision ; mois absents non "
                f"fabriqués ; statuts appliqués : {status_filter}."
            ),
        },
        "interpretation": state.data.get("interpretation"),
        "charts": _charts(chart),
        "visualization": chart,
    }


def _drivers_payload(
    state: RunState, decomposition: dict[str, Any], request: AskRequest
) -> dict[str, Any]:
    """Réponse d'une décomposition sélectionnée par le modèle, au format ADR-008."""
    definition = semantic.get_measure(decomposition.get("metric") or "revenue")
    base = decomposition.get("base") or {}
    current = decomposition.get("current") or {}
    traces = list(decomposition.get("traces") or ())
    warnings = list(decomposition.get("warnings") or ())
    chart = _visualization(state, "revenue_drivers", decomposition)

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "capability": capability_metadata(
            "revenue_drivers", dimension=decomposition.get("dimension")
        ),
        "response": decomposition.get("answer"),
        "evidence": {
            "indicator": definition.id,
            "indicator_version": definition.version,
            "formula": definition.formula,
            "definition": definition.definition,
            "canonical_definition": canonical_definition(definition),
            "effective_calculation": effective_calculation(
                definition,
                status_filter=decomposition.get("status_filter"),
                period=(
                    f"{base.get('start')} → {base.get('end')} ; "
                    f"{current.get('start')} → {current.get('end')}"
                ),
                limitations=warnings,
            ),
            "grain": definition.grain_description or definition.grain,
            "dimension": decomposition.get("dimension"),
            "dimension_version": decomposition.get("dimension_version"),
            "tables_used": ["olist.orders", "olist.order_items"],
            "filters_applied": {
                "period": (
                    f"{base.get('start')} → {base.get('end')} ; "
                    f"{current.get('start')} → {current.get('end')}"
                ),
                "status": decomposition.get("status_filter") or "exclus par défaut",
            },
            "sql_query": "\n\n".join(
                str(trace.get("sql_generated"))
                for trace in traces
                if trace.get("sql_generated")
            ),
            "limitations": warnings,
            "reconciled": decomposition.get("reconciled"),
            "completeness": decomposition.get("completeness"),
        },
        "result": {
            "valeur_principale": None,
            "unite": decomposition.get("currency"),
            "valeurs_annexes": {
                "base": base,
                "current": current,
                "change": decomposition.get("change"),
                "segments": decomposition.get("segments"),
                "others": decomposition.get("others"),
                "completeness": decomposition.get("completeness"),
            },
        },
        "trace": {
            "tool": "get_dimension_distribution",
            "input": {"periods": state.data.get("periods")},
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
            "donnees_manquantes": "Non évalué par ce parcours ; voir evidence.limitations.",
            "hypotheses": (
                "Décomposition descriptive de la variation : aucune causalité."
            ),
        },
        "interpretation": state.data.get("interpretation"),
        "charts": _charts(chart),
        "visualization": chart,
    }


def _dialogue_payload(state: RunState, request: AskRequest) -> dict[str, Any]:
    """Réponse conversationnelle : aucun chiffre, aucune preuve SQL."""
    dialogue = state.data.get("dialogue") or {}
    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "capability": capability_metadata("converse"),
        "response": dialogue.get("reply"),
        "suggestions": list(dialogue.get("suggestions") or ()),
        "evidence": {
            "capability": "converse",
            "context": "registre des sources, définitions et limites",
            "sql_query": None,
            "limitations": [],
        },
        "result": {"valeur_principale": None, "unite": None, "valeurs_annexes": {}},
        "trace": {
            "tool": None,
            "tools": [],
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
            "donnees_manquantes": "Aucune ligne métier n'a été lue pour ce tour.",
            "hypotheses": (
                "Réponse construite à partir du registre des sources et des "
                "définitions versionnées, sans calcul."
            ),
        },
        "interpretation": state.data.get("interpretation"),
        "charts": [],
        "visualization": None,
    }


def _capability_payload(state: RunState, request: AskRequest) -> dict[str, Any]:
    """Réponse d'une capacité non analytique, au format d'ADR-008.

    Aucun texte n'est inventé par le modèle : la phrase de réponse est construite
    à partir du résultat structuré (nombre de tables, de sources, d'indicateurs).
    """
    selection = state.data.get("capability") or {}
    result = state.data.get("capability_result") or {}
    trace = result.get("trace") or {}
    rows = result.get("rows") or []
    warnings = list(result.get("warnings") or ())
    name = selection.get("name")
    arguments = {key: value for key, value in selection.items() if key != "name"}
    metadata = capability_metadata(
        str(name),
        dimension=selection.get("dimension"),
        arguments=arguments,
    )

    if name == "describe_schema":
        if not rows:
            sentence = "Aucune table déclarée n'a été trouvée pour ce périmètre."
        elif len(rows) == 1:
            table = rows[0]
            sentence = (
                f"La table {table.get('table')} contient "
                f"{len(table.get('columns') or [])} colonnes et "
                f"{len(table.get('constraints') or [])} contraintes. "
                "Métadonnées uniquement : aucune ligne de données n'a été lue."
            )
        else:
            sentence = (
                f"{len(rows)} tables décrites, avec leurs colonnes, types et clés. "
                "Métadonnées uniquement : aucune ligne de données n'a été lue."
            )
    elif name == "list_data_sources":
        sentence = f"{len(rows)} source(s) de données déclarée(s)."
    elif name == "describe_data_source" and rows:
        sentence = f"Source {rows[0].get('id')} : {rows[0].get('label')}."
    elif name == "list_capabilities":
        sentence = f"{len(rows)} indicateur(s) déclaré(s) dans le registre."
    else:
        sentence = f"Capacité {name} exécutée : {len(rows)} résultat(s)."

    if warnings:
        sentence += " " + " ".join(warnings)

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "capability": metadata,
        "response": sentence,
        "evidence": {
            "capability": name,
            "source": selection.get("source_id"),
            "arguments": arguments,
            "sql_query": None,
            "limitations": warnings,
        },
        "result": {
            "valeur_principale": None,
            "unite": None,
            "valeurs_annexes": {"capability": name, "rows": rows},
        },
        "trace": {
            "tool": trace.get("tool"),
            "input": trace.get("input"),
            "execution_time_ms": trace.get("execution_time_ms"),
            "row_count": trace.get("row_count"),
            "row_limit": trace.get("row_limit"),
            "truncated": trace.get("truncated"),
            "steps": [
                event
                for event in state.event_log
                if event.get("type") == "step_started"
            ],
        },
        "limitations_globales": {
            "hors_couverture": None,
            "donnees_manquantes": "Aucune ligne métier n'a été lue pour cette capacité.",
            "hypotheses": (
                "Capacité choisie par le modèle et validée contre le catalogue fermé."
            ),
        },
        "interpretation": state.data.get("interpretation"),
        "charts": [],
        "visualization": None,
    }


def _order_count_payload(
    state: RunState, order_count: dict[str, Any], request: AskRequest
) -> dict[str, Any]:
    """Réponse d'un décompte de commandes, au format ADR-008."""
    definition = semantic.get_measure("order_count")
    traces = list(order_count.get("traces") or ())
    period = order_count.get("period") or {}
    count = int(order_count.get("value") or 0)
    formatted = f"{count:,}".replace(",", " ")
    tables_used = sorted(
        {f"olist.{column.split('.')[0]}" for column in definition.required_columns}
    )
    columns_used = [column.split(".")[-1] for column in definition.required_columns]
    status = order_count.get("status_filter")
    default_period = bool(period.get("default"))
    period_label = f"{period.get('start')} → {period.get('end')}"
    if default_period:
        period_label += " (couverture complète : aucune période précisée)"
    warnings = list(order_count.get("warnings") or ())

    return {
        "status": "done",
        "run_id": state.run_id,
        "thread_id": request.thread_id,
        "question": state.question,
        "rewritten_question": state.data.get("rewritten_question"),
        "capability": capability_metadata("order_count"),
        "response": order_count.get("answer"),
        "evidence": {
            "indicator": definition.id,
            "indicator_version": definition.version,
            "formula": definition.formula,
            "definition": definition.definition,
            "canonical_definition": canonical_definition(definition),
            "effective_calculation": effective_calculation(
                definition,
                status_filter=status,
                period=period_label,
                limitations=warnings,
            ),
            "grain": definition.grain_description or definition.grain,
            "tables_used": tables_used,
            "columns_used": columns_used,
            "filters_applied": {
                "period": period_label,
                "status": (
                    f"seul le statut {status!r} est retenu"
                    if status
                    else ", ".join(schema.EXCLUDED_STATUSES) + " exclus"
                ),
            },
            "sql_query": "\n\n".join(
                str(trace.get("sql_generated"))
                for trace in traces
                if trace.get("sql_generated")
            ),
            "limitations": warnings,
        },
        "result": {
            "valeur_principale": f"{formatted} commandes",
            "unite": "commandes",
            "valeurs_annexes": {
                "period": period,
                "value": count,
                "default_period": default_period,
                "coverage": {
                    "start": schema.COVERAGE_START.isoformat(),
                    "end": schema.COVERAGE_END.isoformat(),
                },
            },
        },
        "trace": {
            "tool": "get_order_count",
            "input": {"periods": state.data.get("order_count_request")},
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
            "donnees_manquantes": "Non évalué par ce parcours.",
            "hypotheses": (
                "Une commande est comptée si elle a au moins une ligne d'article ; "
                "une commande sans ligne d'article n'est donc pas comptée. "
                "canceled et unavailable sont exclus par défaut."
                + (
                    " Aucune période n'ayant été précisée, le décompte porte sur "
                    f"toute la couverture disponible ({schema.COVERAGE_START} → "
                    f"{schema.COVERAGE_END})."
                    if default_period
                    else ""
                )
            ),
        },
        "interpretation": state.data.get("interpretation"),
        "charts": [],
        "visualization": None,
    }


def _payload(result) -> dict[str, Any]:
    """Sérialise un ToolResult en filtrant les secrets par précaution."""
    return sanitize(result.to_dict())
