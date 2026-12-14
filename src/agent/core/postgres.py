"""Exécution PostgreSQL générique, en lecture seule et bornée.

Défenses appliquées à chaque appel, dans cet ordre :

  1. **Linter** : une seule instruction, SELECT/WITH, mots-clés d'écriture refusés,
     tables limitées à `source.allowed_tables`.
  2. **Transaction READ ONLY** : même si le linter se trompe, le serveur refuse
     toute écriture.
  3. **statement_timeout** : la requête ne peut pas bloquer indéfiniment.
  4. **Plafond de lignes** appliqué côté SQL, pas après coup.

Aucun identifiant de connexion n'est écrit dans la trace ni dans les logs : la
chaîne complète (qui peut contenir un mot de passe) ne quitte jamais ce module.
"""

from __future__ import annotations

import os
import re
import time
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Iterator

from agent.core.guard import validate_query
from agent.core.registry import DataSource
from agent.core.types import SourceUnavailable, ToolInputError, ToolResult, jsonable

__all__ = [
    "connect",
    "execute",
    "fetch_one",
    "resolve_dsn",
    "render_sql",
    "get_pool",
    "close_all_pools",
]


# Connection pool management (psycopg_pool)
_POOLS: dict[str, Any] = {}


def _pool_key(source: DataSource, dsn: str | None) -> str:
    return f"{source.id}:{dsn or os.environ.get(source.dsn_env) or source.default_dsn}"


def get_pool(source: DataSource, dsn: str | None = None) -> Any:
    """Get or create a connection pool for the given source."""
    import psycopg_pool

    key = _pool_key(source, dsn)
    if key not in _POOLS:
        resolved_dsn = resolve_dsn(source, dsn)
        min_size = int(os.environ.get("PG_POOL_MIN_SIZE", "1"))
        max_size = int(os.environ.get("PG_POOL_MAX_SIZE", "10"))
        timeout = float(os.environ.get("PG_POOL_TIMEOUT", "30.0"))
        # Une base arrêtée ne doit pas immobiliser un emplacement du pool pendant
        # le délai TCP du système : la tentative de connexion elle-même est bornée.
        connect_timeout = int(os.environ.get("PG_CONNECT_TIMEOUT", "5"))
        _POOLS[key] = psycopg_pool.ConnectionPool(
            resolved_dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=timeout,
            kwargs={
                "autocommit": False,
                "application_name": f"data-agent:{source.id}",
                "connect_timeout": connect_timeout,
            },
            open=True,
        )
    return _POOLS[key]


def close_all_pools() -> None:
    """Close all connection pools. Call on application shutdown."""
    for pool in _POOLS.values():
        pool.close()
    _POOLS.clear()


def resolve_dsn(source: DataSource, dsn: str | None = None) -> str:
    """Chaîne de connexion : argument explicite, puis variable d'environnement, puis défaut.

    Le secret n'est jamais lu depuis un fichier par ce module ; il vient de
    l'environnement du processus, au nom déclaré par la source (`dsn_env`).
    """
    if dsn:
        return dsn
    return os.environ.get(source.dsn_env) or source.default_dsn


@contextmanager
def connect(source: DataSource, dsn: str | None = None) -> Iterator[Any]:
    """Ouvre une transaction PostgreSQL strictement en lecture seule.

    Uses connection pooling when available (PG_POOL_MAX_SIZE > 1), otherwise
    creates a direct connection.
    """
    import psycopg

    pool = get_pool(source, dsn)
    # If pool has min_size=1 and max_size=1, it's effectively a single connection
    # In that case, we can still use pool.connection() which handles lifecycle
    try:
        with pool.connection() as connection:
            with connection.transaction():
                # Fixed transaction-mode statement; it contains no user input.
                connection.execute("SET TRANSACTION READ ONLY")  # nosemgrep
                connection.execute(
                    "SELECT set_config('statement_timeout', %s, true)",
                    (str(source.statement_timeout_ms),),
                )
                yield connection
    except psycopg.OperationalError as error:
        # `PoolTimeout` en est une sous-classe : base arrêtée, pool saturé, ou
        # connexion perdue en cours de requête. Ce n'est pas une entrée invalide.
        raise SourceUnavailable(
            "La source de données n'a pas répondu (indisponible, saturée ou délai dépassé)."
        ) from error


def fetch_one(
    source: DataSource,
    sql: str,
    params: dict[str, Any],
    *,
    dsn: str | None = None,
) -> tuple[Any, ...] | None:
    """Exécute une requête de vérification et retourne la première ligne."""
    validated = validate_query(sql, source.allowed_tables)
    with connect(source, dsn) as connection:
        return connection.execute(validated, params).fetchone()


def render_sql(sql: str, params: dict[str, Any]) -> str:
    """Rend le SQL lisible avec ses paramètres, pour la trace uniquement.

    Les valeurs ont été validées en amont (dates, vocabulaires fermés, noms
    résolus) : la substitution ne sert qu'à la lisibilité de la preuve.
    """

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = params.get(key)
        if value is None:
            return "NULL"
        if isinstance(value, (date, datetime)):
            return f"'{value.isoformat()}'"
        return "'" + str(value).replace("'", "''") + "'"

    return re.sub(r"%\((\w+)\)s", replace, sql).strip()


def execute(
    source: DataSource,
    sql: str,
    params: dict[str, Any] | None = None,
    *,
    tool: str,
    payload: dict[str, Any] | None = None,
    warnings: tuple[str, ...] = (),
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Valide, borne et exécute une requête ; construit la trace.

    Returns:
        Un `ToolResult` dont la trace contient : outil, provider, entrées, SQL
        exécuté (paramètres rendus), durée, nombre de lignes, plafond, troncature.
    """
    limit = source.max_rows if max_rows is None else max_rows
    if limit < 1:
        raise ToolInputError("max_rows doit être un entier positif.")

    validated = validate_query(sql, source.allowed_tables)
    parameters = params or {}

    # Plafond appliqué par le serveur, pas par le client.
    # validate_query() restricts the query to SELECT/WITH and allowed tables.
    bounded = (
        f"SELECT * FROM (\n{validated}\n) AS guard_result LIMIT {int(limit) + 1}"
    )

    started = time.perf_counter()
    with connect(source, dsn) as connection:
        # Defense in depth: lexical validation above and a READ ONLY transaction.
        cursor = connection.execute(bounded, parameters)  # nosemgrep
        columns = [description.name for description in cursor.description or ()]
        raw_rows = cursor.fetchall()
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    truncated = len(raw_rows) > limit
    if truncated:
        raw_rows = raw_rows[:limit]

    rows = [jsonable(dict(zip(columns, row, strict=True))) for row in raw_rows]

    trace = {
        "tool": tool,
        "provider": source.id,
        "input": jsonable(payload or {}),
        "sql_generated": render_sql(validated, parameters),
        "execution_time_ms": elapsed_ms,
        "row_count": len(rows),
        "row_limit": limit,
        "truncated": truncated,
    }

    extra = list(warnings)
    if truncated:
        extra.append(f"Résultat tronqué à {limit} lignes : la réponse est partielle.")

    return ToolResult(tool=tool, rows=rows, trace=trace, warnings=tuple(extra))