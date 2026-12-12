"""Traces locales, sans service externe (ADR-011).

Sémantique alignée sur OpenTelemetry (nom, parent, statut, attributs, durée) pour
pouvoir exporter plus tard vers n'importe quel backend, sans dépendance
obligatoire aujourd'hui.

Sécurité : les attributs sont filtrés avant écriture. Une chaîne de connexion ou
un secret ne doit jamais se retrouver dans une trace (`docs/security.md`).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

# Clés dont la valeur n'est jamais écrite dans une trace.
_REDACTED_KEYS = frozenset(
    {
        "dsn",
        "dsn_env",
        "database_url",
        "password",
        "secret",
        "api_key",
        "token",
        "authorization",
    }
)

# Motif générique : toute chaîne de connexion ou clé au format connu.
_SENSITIVE_PATTERN = re.compile(
    r"(postgres(?:ql)?://\S+|nvidia[-_ ]?nim[-_ ]?api[-_ ]?key\s*[:=]\s*\S+)",
    re.IGNORECASE,
)

REDACTED = "[redacted]"


def sanitize(value: Any) -> Any:
    """Retire les secrets d'une valeur avant de la tracer."""
    if isinstance(value, str):
        return _SENSITIVE_PATTERN.sub(REDACTED, value)
    if isinstance(value, dict):
        return {
            key: (REDACTED if str(key).lower() in _REDACTED_KEYS else sanitize(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    return value


@dataclass
class Span:
    """Une unité de travail tracée : run, étape ou outil."""

    name: str
    run_id: str | None = None
    parent_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    status: str = "running"
    span_id: str = field(default_factory=lambda: uuid4().hex[:16])
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None

    @property
    def duration_ms(self) -> int | None:
        if self.ended_at is None:
            return None
        return int((self.ended_at - self.started_at) * 1000)

    def finish(self, status: str = "ok", **attributes: Any) -> Span:
        """Clôt la span et fixe son statut final."""
        self.attributes.update(attributes)
        self.status = status
        self.ended_at = time.time()
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "run_id": self.run_id,
            "name": self.name,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "attributes": sanitize(self.attributes),
        }


class SpanRecorder:
    """Collecte les spans et les écrit en JSONL (une ligne par span)."""

    def __init__(self, path: str | Path | None = None, *, echo: bool = False) -> None:
        self.path = Path(path) if path is not None else None
        self.echo = echo
        self.spans: list[Span] = []
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def start(self, name: str, *, run_id: str | None = None, parent_id: str | None = None, **attributes: Any) -> Span:
        span = Span(name=name, run_id=run_id, parent_id=parent_id, attributes=dict(attributes))
        self.spans.append(span)
        return span

    def record(self, span: Span) -> None:
        """Écrit une span terminée."""
        payload = span.to_dict()
        self.spans = [item for item in self.spans if item is not span]
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        if self.echo:
            print(json.dumps(payload, ensure_ascii=False))

    def span(self, name: str, **attributes: Any) -> "SpanContext":
        """Context manager : trace un bloc et écrit la span à la sortie."""
        return SpanContext(self, name, attributes)


class SpanContext:
    """Contexte `with recorder.span(...)`."""

    def __init__(self, recorder: SpanRecorder, name: str, attributes: dict[str, Any]) -> None:
        self.recorder = recorder
        self.name = name
        self.attributes = attributes
        self.span: Span | None = None

    def __enter__(self) -> Span:
        self.span = self.recorder.start(self.name, **self.attributes)
        return self.span

    def __exit__(self, exc_type, exc, traceback) -> bool:
        assert self.span is not None
        if exc is not None:
            self.span.finish(status="error", error=f"{exc_type.__name__}: {exc}")
        elif self.span.status == "running":
            self.span.finish(status="ok")
        self.recorder.record(self.span)
        return False

    def __iter__(self) -> Iterator[Span]:
        return iter([self.span] if self.span else [])
