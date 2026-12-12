"""Décomposition d'une variation par dimension (US2, T015) — calcul pur.

Une décomposition répond à « **où** la variation s'est produite », pas à
« pourquoi ». Aucune ligne de ce module ne parle de causalité.

Règle de réconciliation : la somme des segments doit égaler le total de période à
0,01 BRL près. Si ce n'est pas le cas, on le dit avec les deux montants — on ne
répartit pas l'écart en silence et on ne masque pas un segment inconnu.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

TOLERANCE = 0.01


@dataclass(frozen=True)
class Segment:
    """Un segment de la décomposition : deux périodes, un écart."""

    key: str
    label: str
    base: float
    current: float
    change: float
    change_share: float | None
    current_share: float | None
    unknown: bool = False
    aggregated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "base": self.base,
            "current": self.current,
            "change": self.change,
            "change_share_percent": self.change_share,
            "current_share_percent": self.current_share,
            "unknown": self.unknown,
            "aggregated": self.aggregated,
        }


@dataclass(frozen=True)
class Decomposition:
    """Résultat complet : segments triés, total, réconciliation et limites."""

    dimension: str
    dimension_version: int
    base_total: float
    current_total: float
    change: float
    segments: tuple[Segment, ...]
    others: Segment | None
    reconciled: bool
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "dimension_version": self.dimension_version,
            "base_total": self.base_total,
            "current_total": self.current_total,
            "change": self.change,
            "segments": [segment.to_dict() for segment in self.segments],
            "others": self.others.to_dict() if self.others else None,
            "reconciled": self.reconciled,
            "warnings": list(self.warnings),
        }


def _revenue(row: Mapping[str, Any]) -> float:
    return round(float(row.get("revenu_produits") or 0), 2)


def _label(row: Mapping[str, Any]) -> str:
    label = row.get("segment")
    return str(label).strip() if label not in (None, "") else "inconnu"


def _merge(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    merged: dict[str, float] = {}
    for row in rows:
        label = _label(row)
        merged[label] = round(merged.get(label, 0.0) + _revenue(row), 2)
    return merged


def build_decomposition(
    *,
    dimension: str,
    dimension_version: int,
    base_rows: Sequence[Mapping[str, Any]],
    current_rows: Sequence[Mapping[str, Any]],
    base_total: float,
    current_total: float,
    unknown_bucket: str | None = None,
    top: int = 12,
) -> Decomposition:
    """Fusionne deux répartitions et calcule les contributions à la variation."""
    if top < 1:
        raise ValueError("top doit être un entier positif.")

    base_map = _merge(base_rows)
    current_map = _merge(current_rows)
    change_total = round(current_total - base_total, 2)

    segments: list[Segment] = []
    for key in set(base_map) | set(current_map):
        base_value = base_map.get(key, 0.0)
        current_value = current_map.get(key, 0.0)
        change = round(current_value - base_value, 2)
        segments.append(
            Segment(
                key=key,
                label=key,
                base=base_value,
                current=current_value,
                change=change,
                change_share=(
                    round(change / change_total * 100, 2) if change_total else None
                ),
                current_share=(
                    round(current_value / current_total * 100, 2)
                    if current_total
                    else None
                ),
                unknown=bool(unknown_bucket) and key == unknown_bucket,
            )
        )

    # Tri : contribution absolue décroissante, puis poids courant, puis libellé.
    segments.sort(key=lambda item: (-abs(item.change), -item.current, item.label))

    others: Segment | None = None
    if len(segments) > top:
        head = segments[:top]
        tail = segments[top:]

        # Un seau inconnu ne doit jamais être enterré dans « autres » : il
        # explique une partie du total et doit rester lisible.
        unknown = next((item for item in tail if item.unknown), None)
        if unknown is not None and not any(item.unknown for item in head):
            tail.append(head.pop())
            tail.remove(unknown)
            head.append(unknown)
            head.sort(key=lambda item: (-abs(item.change), -item.current, item.label))

        others = Segment(
            key="autres",
            label=f"autres ({len(tail)} segments)",
            base=round(sum(item.base for item in tail), 2),
            current=round(sum(item.current for item in tail), 2),
            change=round(sum(item.change for item in tail), 2),
            change_share=(
                round(sum(item.change for item in tail) / change_total * 100, 2)
                if change_total
                else None
            ),
            current_share=(
                round(sum(item.current for item in tail) / current_total * 100, 2)
                if current_total
                else None
            ),
            aggregated=True,
        )
        segments = head

    sum_base = round(sum(item.base for item in segments) + (others.base if others else 0.0), 2)
    sum_current = round(
        sum(item.current for item in segments) + (others.current if others else 0.0), 2
    )
    gap = round(sum_current - current_total, 2)
    reconciled = abs(sum_current - current_total) <= TOLERANCE and abs(
        sum_base - base_total
    ) <= TOLERANCE

    warnings: list[str] = []
    if not reconciled:
        warnings.append(
            "Décomposition non réconciliée : somme des segments = "
            f"{sum_current:.2f} BRL, total de période = {current_total:.2f} BRL "
            f"(écart {gap:+.2f} BRL). L'écart n'est pas réparti arbitrairement."
        )
    unknown = [item for item in segments if item.unknown]
    if unknown:
        warnings.append(
            f"Le segment {unknown[0].label!r} est conservé : le retirer ferait "
            "perdre la réconciliation avec le total."
        )

    return Decomposition(
        dimension=dimension,
        dimension_version=dimension_version,
        base_total=round(base_total, 2),
        current_total=round(current_total, 2),
        change=change_total,
        segments=tuple(segments),
        others=others,
        reconciled=reconciled,
        warnings=tuple(warnings),
    )
