"""Introspection de schéma bornée (ADR-004, incrément 1).

Deux mécanismes distincts, à ne pas confondre :

  - le **registre** dit ce que le système a le droit de connaître (livré) ;
  - l'**introspection** dit ce qui existe réellement dans une source autorisée.

Cet outil ne lit que des métadonnées (`pg_catalog`) : noms, types, nullabilité,
valeurs par défaut, commentaires, clés. Il ne lit **aucune ligne métier**.

Bornes appliquées, indépendantes du registre :

  1. la source doit être enregistrée ;
  2. seules ses tables autorisées sont interrogées — le filtre est passé en
     paramètre, jamais construit par concaténation ;
  3. le SQL est une constante du module, pas une chaîne générée par un modèle ;
  4. la transaction est `READ ONLY`, avec `statement_timeout` ;
  5. le nombre de lignes de métadonnées est plafonné, et la troncature signalée.

L'appel passe par `agent.core.postgres.connect` (la primitive sûre) et non par
`execute`, car le linter borne les tables métier : `pg_catalog` n'est pas dans
l'allowlist, et il ne doit pas y être ajouté.
"""

from __future__ import annotations

import time
from typing import Any

from agent.core.postgres import connect
from agent.core.registry import get_source
from agent.core.types import ToolInputError, ToolResult

PROVIDER = "introspection"

_COLUMNS_SQL = """
SELECT n.nspname                                         AS schema_name,
       c.relname                                         AS table_name,
       a.attname                                         AS column_name,
       format_type(a.atttypid, a.atttypmod)              AS data_type,
       a.attnotnull                                      AS not_null,
       pg_get_expr(d.adbin, d.adrelid)                    AS default_expr,
       col_description(c.oid, a.attnum)                  AS comment,
       EXISTS (
           SELECT 1 FROM pg_index i
           WHERE i.indrelid = c.oid
             AND i.indisprimary
             AND a.attnum = ANY (i.indkey)
       )                                                 AS is_primary_key
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
WHERE c.relkind IN ('r', 'p', 'v', 'm')
  AND (n.nspname || '.' || c.relname) = ANY (%(tables)s::text[])
  AND (%(table)s::text IS NULL OR (n.nspname || '.' || c.relname) = %(table)s::text)
ORDER BY n.nspname, c.relname, a.attnum
LIMIT %(limit)s
"""

_CONSTRAINTS_SQL = """
SELECT n.nspname                        AS schema_name,
       c.relname                        AS table_name,
       con.conname                      AS constraint_name,
       con.contype                      AS constraint_type,
       pg_get_constraintdef(con.oid)    AS definition
FROM pg_constraint con
JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE con.contype IN ('p', 'f', 'u')
  AND (n.nspname || '.' || c.relname) = ANY (%(tables)s::text[])
  AND (%(table)s::text IS NULL OR (n.nspname || '.' || c.relname) = %(table)s::text)
ORDER BY n.nspname, c.relname, con.contype, con.conname
LIMIT %(limit)s
"""

_CONSTRAINT_LABELS = {"p": "primary_key", "f": "foreign_key", "u": "unique"}


def describe_schema(
    source_id: str,
    *,
    table: str | None = None,
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Décrit les tables déclarées d'une source : colonnes, types, clés, commentaires.

    Args:
        source_id: source déjà autorisée par le registre.
        table: nom complet d'une table autorisée (`olist.orders`) ; absent = toutes.
        max_rows: plafond de lignes de métadonnées (défaut : celui de la source).

    Raises:
        UnknownSourceError: source absente du registre.
        ToolInputError: table hors du périmètre autorisé.
    """
    source = get_source(source_id)
    allowed = sorted(source.allowed_tables)
    if not allowed:
        raise ToolInputError(
            f"La source {source_id!r} ne déclare aucune table interrogeable : "
            "l'introspection n'a rien à décrire."
        )
    if table is not None and table not in source.allowed_tables:
        raise ToolInputError(
            f"Table {table!r} hors du périmètre autorisé de {source_id!r}. "
            "Tables déclarées : " + ", ".join(allowed) + "."
        )

    limit = source.max_rows if max_rows is None else max_rows
    if limit < 1:
        raise ToolInputError("max_rows doit être un entier positif.")

    params: dict[str, Any] = {"tables": allowed, "table": table, "limit": limit}
    started = time.perf_counter()

    with connect(source, dsn) as connection:
        column_rows = connection.execute(_COLUMNS_SQL, params).fetchall()
        constraint_rows = connection.execute(_CONSTRAINTS_SQL, params).fetchall()
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    tables: dict[str, dict[str, Any]] = {}
    for row in column_rows:
        name = f"{row[0]}.{row[1]}"
        entry = tables.setdefault(
            name, {"table": name, "columns": [], "constraints": []}
        )
        entry["columns"].append(
            {
                "name": row[2],
                "type": row[3],
                "not_null": bool(row[4]),
                "default": row[5],
                "comment": row[6],
                "primary_key": bool(row[7]),
            }
        )

    for row in constraint_rows:
        name = f"{row[0]}.{row[1]}"
        entry = tables.setdefault(
            name, {"table": name, "columns": [], "constraints": []}
        )
        entry["constraints"].append(
            {
                "name": row[2],
                "type": _CONSTRAINT_LABELS.get(row[3], row[3]),
                "definition": row[4],
            }
        )

    rows = [tables[name] for name in sorted(tables)]
    total_metadata_rows = len(column_rows) + len(constraint_rows)
    truncated = total_metadata_rows > limit or len(column_rows) >= limit

    warnings: list[str] = []
    if truncated:
        warnings.append(
            f"Métadonnées tronquées à {limit} lignes : la description est partielle."
        )
    declared_but_absent = [
        name for name in (table,) if table is not None and name not in tables
    ]
    if declared_but_absent:
        warnings.append(
            "Table déclarée au registre mais absente de la base : "
            + ", ".join(declared_but_absent)
            + ". Le registre et le schéma physique divergent."
        )
    if not rows:
        warnings.append("Aucune métadonnée retournée pour ce périmètre.")

    return ToolResult(
        tool="describe_schema",
        rows=rows,
        trace={
            "tool": "describe_schema",
            "provider": source.id,
            # Aucune requête métier n'a été exécutée : rien à montrer comme preuve SQL.
            "sql_generated": None,
            "input": {"source_id": source_id, "table": table},
            "execution_time_ms": elapsed_ms,
            "row_count": len(rows),
            "row_limit": limit,
            "truncated": truncated,
        },
        warnings=tuple(warnings),
    )
