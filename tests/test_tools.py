"""Validation des entrées d'outils Olist, sans base.

Les validations sont testées directement : elles décident si une requête part
ou non, et c'est exactement là qu'une régression coûterait cher.
"""

from __future__ import annotations

from datetime import date, datetime

import pytest

from agent.core.types import ToolInputError, ToolResult
from agent.packs.olist import schema, tools as olist_tools
from agent.packs.olist.tools import (
    _ends_month,
    _parse_date,
    _starts_month,
    _validate_period,
    _validate_state,
    _validate_status,
    get_monthly_revenue,
)


# ---------------------------------------------------------------------------
# Dates et bornes de mois
# ---------------------------------------------------------------------------


def test_parse_date_accepts_iso_string_date_and_datetime() -> None:
    assert _parse_date("2017-03-31", "x") == date(2017, 3, 31)
    assert _parse_date(date(2017, 3, 31), "x") == date(2017, 3, 31)
    assert _parse_date(datetime(2017, 3, 31, 12, 0), "x") == date(2017, 3, 31)


@pytest.mark.parametrize("value", ["31/03/2017", "2017-02-30", 20170331, None])
def test_parse_date_rejects_non_iso_values(value) -> None:
    with pytest.raises(ToolInputError):
        _parse_date(value, "start_date")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (date(2018, 2, 28), True),
        (date(2018, 2, 27), False),
        (date(2016, 2, 29), True),
        (date(2018, 4, 30), True),
        (date(2018, 4, 29), False),
        (date(2018, 1, 31), True),
    ],
)
def test_ends_month_handles_leap_years_and_month_lengths(value: date, expected: bool) -> None:
    assert _ends_month(value) is expected


def test_starts_month_checks_the_first_day() -> None:
    assert _starts_month(date(2017, 1, 1)) is True
    assert _starts_month(date(2017, 1, 2)) is False


# ---------------------------------------------------------------------------
# Périodes
# ---------------------------------------------------------------------------


def test_complete_quarter_has_no_warning() -> None:
    start, end, warnings = _validate_period("2017-01-01", "2017-03-31")
    assert (start, end) == (date(2017, 1, 1), date(2017, 3, 31))
    assert warnings == ()


def test_period_cut_inside_a_month_is_flagged() -> None:
    _, _, warnings = _validate_period("2017-01-15", "2017-03-31")
    assert any("cours de mois" in warning for warning in warnings)


def test_period_before_coverage_start_is_widened_with_a_warning() -> None:
    _, end, warnings = _validate_period("2016-01-01", "2016-12-31")
    assert end == date(2016, 12, 31)
    assert any("ne commencent que" in warning for warning in warnings)


def test_reversed_period_is_refused() -> None:
    with pytest.raises(ToolInputError, match="postérieure"):
        _validate_period("2017-03-31", "2017-01-01")


def test_period_entirely_outside_coverage_is_refused() -> None:
    with pytest.raises(ToolInputError, match="hors couverture"):
        _validate_period("2020-01-01", "2020-03-31")


# ---------------------------------------------------------------------------
# Vocabulaires fermés
# ---------------------------------------------------------------------------


def test_status_is_optional_and_normalised() -> None:
    assert _validate_status(None) is None
    assert _validate_status(" DELIVERED ") == "delivered"


def test_unknown_or_non_string_status_is_refused() -> None:
    for value in ("refunded", "", 3):
        with pytest.raises(ToolInputError):
            _validate_status(value)


def test_state_is_optional_and_uppercased() -> None:
    assert _validate_state(None) is None
    assert _validate_state(" sp ") == "SP"


def test_unknown_state_is_refused() -> None:
    for value in ("XX", "S", 1):
        with pytest.raises(ToolInputError):
            _validate_state(value)


# ---------------------------------------------------------------------------
# Ordre des contrôles : on valide avant de toucher la base
# ---------------------------------------------------------------------------


def test_invalid_period_fails_before_any_sql(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("execute() ne doit pas être appelé pour une entrée invalide")

    monkeypatch.setattr(olist_tools, "execute", forbidden)

    with pytest.raises(ToolInputError):
        get_monthly_revenue("2020-01-01", "2020-03-31")


def test_monthly_revenue_excludes_cancelled_orders_by_default(monkeypatch) -> None:
    captured: dict = {}

    def fake_execute(source, sql, params, **kwargs):
        captured.update(source=source, sql=sql, params=params, kwargs=kwargs)
        return ToolResult(tool=kwargs["tool"], rows=[], trace={})

    monkeypatch.setattr(olist_tools, "execute", fake_execute)
    get_monthly_revenue("2017-01-01", "2017-03-31")

    assert "NOT IN ('canceled', 'unavailable')" in captured["sql"]
    assert captured["params"] == {"start": date(2017, 1, 1), "end": date(2017, 3, 31)}
    assert captured["kwargs"]["tool"] == "get_monthly_revenue"
    assert captured["kwargs"]["payload"]["status_filter"] is None


def test_monthly_revenue_honours_an_explicit_status(monkeypatch) -> None:
    captured: dict = {}

    def fake_execute(source, sql, params, **kwargs):
        captured.update(sql=sql, params=params)
        return ToolResult(tool=kwargs["tool"], rows=[], trace={})

    monkeypatch.setattr(olist_tools, "execute", fake_execute)
    get_monthly_revenue("2017-01-01", "2017-03-31", "delivered")

    assert "o.status = %(status)s" in captured["sql"]
    assert captured["params"]["status"] == "delivered"


def test_category_resolution_is_case_insensitive(monkeypatch) -> None:
    monkeypatch.setattr(
        olist_tools, "fetch_one", lambda *args, **kwargs: ("beleza_saude", "health_beauty")
    )
    monkeypatch.setattr(
        olist_tools,
        "execute",
        lambda source, sql, params, **kwargs: ToolResult(
            tool=kwargs["tool"], rows=[], trace={}
        ),
    )

    result = olist_tools.get_revenue_by_category("Health_Beauty", "2017-01-01", "2017-03-31")

    assert result.rows == []
    assert any("aucune vente" in warning for warning in result.warnings)


def test_unknown_category_is_refused_before_querying(monkeypatch) -> None:
    monkeypatch.setattr(olist_tools, "fetch_one", lambda *args, **kwargs: None)

    with pytest.raises(ToolInputError, match="Catégorie inconnue"):
        olist_tools.get_revenue_by_category("inexistante", "2017-01-01", "2017-03-31")


def test_schema_and_source_agree_on_the_same_domain() -> None:
    """Une table ou un statut ajouté au schéma doit rester cohérent avec la source."""
    from agent.packs.olist.source import OLIST

    assert OLIST.vocabularies["order_status"] == schema.ORDER_STATUSES
    assert OLIST.allowed_tables == frozenset(schema.TABLES)
    assert OLIST.metadata["coverage_start"] == schema.COVERAGE_START.isoformat()
