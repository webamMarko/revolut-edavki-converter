"""Revolut savings CSV adapter."""

from __future__ import annotations

import csv
import logging
import re

import pandas as pd

from .base import CsvAdapter, ParsedTrade
from .utils import _parse_crypto_date

logger = logging.getLogger(__name__)


def _parse_savings_amount(value) -> float | None:
    """Parse a savings amount that may have commas as thousands separators."""
    if pd.isna(value) or value == "" or value is None:
        return None
    s = str(value).strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


class RevolutSavingsAdapter(CsvAdapter):
    """Parses Revolut savings (money market fund) CSV exports."""

    @property
    def broker_name(self) -> str:
        return "revolut_savings"

    def detect(self, df: pd.DataFrame) -> bool:
        columns = set(df.columns)
        if "Description" not in columns or "Symbol" in columns or "Ticker" in columns:
            return False
        # Savings: Description contains fund class info like "BUY USD Class R IE000H9J0QX4"
        return bool(df["Description"].str.contains("Class", na=False).any())

    def parse(self, file_path: str) -> list[ParsedTrade]:
        """Parse a (possibly multi-section) savings statement.

        Revolut concatenates one section per currency class (USD/GBP/EUR),
        each with its own header row, and the column set differs per section
        (the EUR section has no ``FX Rate`` column; newer exports may contain
        only an EUR section). Columns are therefore resolved *by header name per
        section*, never by position.
        """
        trades: list[ParsedTrade] = []
        header: list[str] | None = None
        with open(file_path, newline="", encoding="utf-8-sig") as fh:
            for cells in csv.reader(fh):
                if not cells or not any(c.strip() for c in cells):
                    continue
                if cells[0].strip().lower() == "date":
                    header = [c.strip().lower() for c in cells]
                    continue
                if header is None:
                    continue
                parsed = self._parse_row(self._row_dict(header, cells))
                if parsed is not None:
                    trades.append(parsed)
        return trades

    # Header layout of a headerless EUR section row (Date, Description, Value, EUR,
    # Price per share, Quantity of shares) -- used only when a row is shorter than
    # its header, i.e. section header was missing.
    _EUR_SHORT_LAYOUT = ["date", "description", "value, eur", "price per share", "quantity of shares"]

    @classmethod
    def _row_dict(cls, header: list[str], cells: list[str]) -> dict[str, str]:
        if len(cells) < len(header) and len(cells) == len(cls._EUR_SHORT_LAYOUT):
            header = cls._EUR_SHORT_LAYOUT
        return {h: (cells[i].strip() if i < len(cells) else "") for i, h in enumerate(header)}

    # Ordered; matched case-insensitively as prefixes of the description.
    _TYPE_PATTERNS = [
        ("buy", "BUY"),
        ("sell", "SELL"),
        ("interest reinvested", "INTEREST REINVESTED"),
        ("interest withdrawn", "INTEREST WITHDRAWN"),
        ("interest paid", "INTEREST PAID"),
        ("interest earned", "INTEREST PAID"),
        # Newer Revolut exports renamed "Interest" to "Return".
        ("return reinvested", "INTEREST REINVESTED"),
        ("return withdrawn", "INTEREST WITHDRAWN"),
        ("return paid", "INTEREST PAID"),
        ("service fee", "SERVICE FEE"),
    ]

    @staticmethod
    def _local_value_col(row: dict[str, str]) -> tuple[str | None, str | None]:
        """Return (currency, header-name) of the non-EUR ``Value, XXX`` column."""
        for name in row:
            m = re.fullmatch(r"value,\s*([a-z]{3})", name)
            if m and m.group(1) != "eur":
                return m.group(1).upper(), name
        return None, None

    def _parse_row(self, row: dict[str, str]) -> ParsedTrade | None:
        date_str = row.get("date", "")
        if not date_str:
            return None
        date = _parse_crypto_date(date_str)  # same date format as crypto
        if not date:
            return None

        desc = row.get("description", "")
        if not desc:
            return None
        desc_l = desc.lower()

        tx_type = None
        for pattern, mapped in self._TYPE_PATTERNS:
            if desc_l.startswith(pattern):
                tx_type = mapped
                break
        if not tx_type:
            logger.warning("revolut_savings: unrecognised row type, skipping: %r", desc)
            return None

        local_ccy, local_col = self._local_value_col(row)
        currency = local_ccy
        if currency is None:
            if re.search(r"\bgbp\b", desc_l):
                currency = "GBP"
            elif re.search(r"\busd\b", desc_l):
                currency = "USD"
            else:
                currency = "EUR"

        isin_match = re.search(r"\b(IE\w+)\b", desc)
        ticker = isin_match.group(1) if isin_match else currency

        value_eur = _parse_savings_amount(row.get("value, eur"))
        local_val = _parse_savings_amount(row.get(local_col)) if local_col else None
        fx = _parse_savings_amount(row.get("fx rate"))
        if value_eur is None and local_val is not None:
            value_eur = local_val * (fx or 1.0) if currency != "EUR" else local_val
        qty = _parse_savings_amount(row.get("quantity of shares"))
        pps = _parse_savings_amount(row.get("price per share"))

        abs_value = abs(value_eur) if value_eur else None
        abs_qty = abs(qty) if qty else None
        # Money-market units trade at ~1.00 in fund currency; derive qty if absent.
        if abs_qty is None and tx_type in ("BUY", "SELL"):
            ref = abs(local_val) if local_val else abs_value
            if ref:
                abs_qty = ref / pps if pps else ref

        if abs_qty and abs_value:
            pps_eur = abs_value / abs_qty
        else:
            pps_eur = 1.0

        return ParsedTrade(
            date=date,
            ticker=ticker,
            type=tx_type,
            quantity=abs_qty,
            price_per_share=pps_eur,
            total_amount=abs_value,
            currency="EUR",
            fx_rate=1.0,
            asset_class="savings",
            broker_source="revolut",
            raw_row=dict(row),
        )
