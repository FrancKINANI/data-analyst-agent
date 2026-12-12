"""Capacité `order_count` : un compteur, une période, la même définition.

La vérité terrain est recalculée en SQL, sans passer par l'outil, pour éviter de
comparer l'outil à lui-même.
"""

from __future__ import annotations

import pytest

from agent.packs.olist.workflows.order_count import count_orders


def _oracle(dsn: str, start: str, end: str) -> int:
    import psycopg

    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT count(DISTINCT i.order_id) "
            "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
            f"WHERE o.purchase_ts >= '{start}'::timestamp "
            f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
            "AND o.status NOT IN ('canceled', 'unavailable')"
        ).fetchone()
    return int(rows[0] or 0)


@pytest.mark.db
def test_order_count_matches_the_oracle(olist_dsn: str) -> None:
    result = count_orders("2017-01-01", "2017-12-31", dsn=olist_dsn)

    assert result.count == _oracle(olist_dsn, "2017-01-01", "2017-12-31")
    assert "commande" in result.answer
    assert "order_count v1" in result.answer
    assert "causalité" not in result.answer
    assert result.traces[0]["tool"] == "get_order_count"
    assert result.to_dict()["metric"] == "order_count"


@pytest.mark.db
def test_order_count_honours_a_single_status(olist_dsn: str) -> None:
    result = count_orders(
        "2017-01-01", "2017-12-31", status_filter="delivered", dsn=olist_dsn
    )
    assert result.status_filter == "delivered"
    assert result.count >= 0
    assert "delivered" in result.answer
