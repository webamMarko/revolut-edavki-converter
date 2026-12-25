"""Regression: savings parser must resolve columns by header per section (SAA-1203)."""

from pathlib import Path

from src.parsers.revolut_savings import RevolutSavingsAdapter

FIX = Path(__file__).parent.parent / "fixtures" / "revolut_savings_eur_only"


def _parse(name):
    return RevolutSavingsAdapter().parse(str(FIX / name))


def test_eur_only_statement_has_quantity_and_value():
    trades = _parse("statement.csv")
    by_type = {}
    for t in trades:
        by_type.setdefault(t.type, []).append(t)
    assert len(trades) == 6
    buy = by_type["BUY"][0]
    assert buy.quantity == 1000.0
    assert buy.total_amount == 1000.0
    assert buy.ticker == "IE000TEST0001"
    sell = by_type["SELL"][0]
    assert sell.quantity == 250.0 and sell.total_amount == 250.0


def test_eur_only_statement_keeps_interest_rows_with_values():
    trades = _parse("statement.csv")
    paid = [t for t in trades if t.type == "INTEREST PAID"]
    fees = [t for t in trades if t.type == "SERVICE FEE"]
    reinv = [t for t in trades if t.type == "INTEREST REINVESTED"]
    assert [t.total_amount for t in paid] == [0.72]
    assert [t.total_amount for t in fees] == [0.05]
    assert [t.total_amount for t in reinv] == [0.67]


def test_multi_section_each_currency_parsed():
    trades = _parse("multi_section.csv")
    assert len(trades) == 6
    assert all(t.total_amount for t in trades)
    usd_buy = next(t for t in trades if t.ticker == "IE000TEST0002" and t.type == "BUY")
    assert (usd_buy.quantity, usd_buy.total_amount) == (100.0, 85.0)
    gbp_buy = next(t for t in trades if t.ticker == "IE000TEST0003" and t.type == "BUY")
    assert (gbp_buy.quantity, gbp_buy.total_amount) == (50.0, 60.0)
    eur_int = next(t for t in trades if t.ticker == "IE000TEST0004" and t.type == "INTEREST PAID")
    assert eur_int.total_amount == 0.72


def test_case_insensitive_type_matching(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text(
        'Date,Description,"Value, EUR",Price per share,Quantity of shares\n'
        '"Nov 2, 2023, 9:29:41 AM",Interest Paid EUR Class R IE000TEST0001,0.72,,\n'
    )
    trades = RevolutSavingsAdapter().parse(str(p))
    assert [t.type for t in trades] == ["INTEREST PAID"]


def test_return_wording_maps_to_interest_types(tmp_path):
    """Newer Revolut exports say 'Return PAID/Reinvested/WITHDRAWN' (narrow NBSP in time)."""
    p = tmp_path / "s.csv"
    p.write_text(
        'Date,Description,"Value, EUR",Price per share,Quantity of shares\n'
        '"Nov 2, 2023, 9:29:41 AM",Return PAID EUR Class R IE000TEST0001,0.08,,\n'
        '"Nov 2, 2023, 9:29:41 AM",Return Reinvested Class R IE000TEST0001,0.5,,\n'
        '"Nov 2, 2023, 9:29:41 AM",Return WITHDRAWN EUR Class R IE000TEST0001,0.3,,\n'
        '"Nov 2, 2023, 9:29:41 AM",Service Fee Charged EUR Class IE000TEST0001,-0.02,,\n',
        encoding="utf-8",
    )
    trades = RevolutSavingsAdapter().parse(str(p))
    assert [t.type for t in trades] == [
        "INTEREST PAID", "INTEREST REINVESTED", "INTEREST WITHDRAWN", "SERVICE FEE",
    ]
