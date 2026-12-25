"""SAA-1203: every asset class in the data must show up in positions and totals."""

import tempfile
from pathlib import Path

import pytest

from src import db
from src.analytics import compute_analytics
from src.html_report import query_real_estate
from src.importer import import_csv
from src.realestate import create_property

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def conn():
    with tempfile.TemporaryDirectory() as tmpdir:
        c = db.get_connection(Path(tmpdir) / "t.db")
        for name in ("revolut_stock", "revolut_cfd", "revolut_crypto"):
            import_csv(c, str(FIX / name / "trades.csv"), portfolio_id=1)
        import_csv(c, str(FIX / "revolut_savings_eur_only" / "statement.csv"), portfolio_id=1)
        create_property(c, {
            "property_type": "apartment", "address_line_1": "Testna ulica 1",
            "city": "Ljubljana", "postal_code": "1000", "country": "SI",
            "municipality": "Ljubljana", "area_m2": 55,
            "purchase_date": "2020-01-15", "acquisition_price": 150000,
        }, portfolio_id=1)
        yield c
        c.close()


def test_savings_import_has_quantity_and_amount(conn):
    rows = conn.execute(
        "SELECT type, quantity, total_amount FROM transactions WHERE asset_class='savings'"
    ).fetchall()
    types = {r[0] for r in rows}
    assert {"BUY", "SELL", "INTEREST PAID", "SERVICE FEE"} <= types
    assert all(r[2] is not None for r in rows)
    assert all(r[1] is not None for r in rows if r[0] in ("BUY", "SELL"))


def test_savings_position_and_value_in_totals(conn):
    res = compute_analytics(conn, scope="savings", portfolio_id=1)
    assert len(res.positions) == 1
    pos = res.positions[0]
    assert pos.quantity == pytest.approx(1000 + 0.67 - 250)
    assert res.portfolio_value_eur > 700


def test_all_scope_contains_every_non_realestate_class(conn):
    res = compute_analytics(conn, scope="all", portfolio_id=1)
    tickers = {p.ticker for p in res.positions}
    assert any(t.startswith("SAVINGS:") for t in tickers), tickers
    assert "AAPL" in tickers, tickers  # stock
    savings_val = compute_analytics(conn, scope="savings", portfolio_id=1).portfolio_value_eur
    assert res.portfolio_value_eur >= savings_val > 0


def test_real_estate_property_has_values_and_class_listed(conn):
    classes = {r[0] for r in conn.execute(
        "SELECT DISTINCT asset_class FROM transactions WHERE portfolio_id = 1").fetchall()}
    assert {"stock", "cfd", "crypto", "savings", "realestate"} <= classes
    re_data = query_real_estate(conn, portfolio_id=1)
    assert len(re_data["properties"]) == 1
    prop = re_data["properties"][0]
    assert prop["purchase_price_eur"] == 150000
    assert prop["estimated_value_eur"] > 0
    assert re_data["total_purchase_eur"] == 150000
    assert re_data["total_estimated_eur"] >= prop["estimated_value_eur"]


def test_real_estate_prefers_recent_manual_value_and_skips_deleted(conn):
    from src.realestate import soft_delete_property
    _, prop = create_property(conn, {
        "property_type": "house", "address_line_1": "Druga 2", "city": "Maribor",
        "postal_code": "2000", "country": "SI", "municipality": "Maribor",
        "area_m2": 100, "purchase_date": "2021-03-01", "acquisition_price": 200000,
        "current_market_value": 260000,
    }, portfolio_id=1)
    data = query_real_estate(conn, portfolio_id=1)
    house = next(p for p in data["properties"] if p["name"] == "Druga 2")
    assert house["estimated_value_eur"] == 260000
    assert house["unrealized_gain_eur"] == 60000
    soft_delete_property(conn, prop["id"], portfolio_id=1)
    data = query_real_estate(conn, portfolio_id=1)
    assert all(p["name"] != "Druga 2" for p in data["properties"])
