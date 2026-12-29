"""Exact Decimal helpers used throughout dvpay."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

PAISE = Decimal("0.01")
RUPEE = Decimal("1")
ZERO = Decimal("0.00")


def to_money(text: str | Decimal) -> Decimal:
    """Convert a value to rupees with exactly two decimal places."""
    value = text if isinstance(text, Decimal) else Decimal(str(text).strip())
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def round_paise(value: Decimal) -> Decimal:
    """Round to paise using commercial half-up rounding."""
    return Decimal(value).quantize(PAISE, rounding=ROUND_HALF_UP)


def round_rupee(value: Decimal) -> Decimal:
    """Round to whole rupees using ROUND_HALF_UP; keep two decimal places."""
    return Decimal(value).quantize(RUPEE, rounding=ROUND_HALF_UP).quantize(PAISE)


def fmt(value: Decimal) -> str:
    """Format a rupee value with exactly two decimal places."""
    return f"{Decimal(value).quantize(PAISE, rounding=ROUND_HALF_UP):.2f}"


def to_paise(value: Decimal) -> int:
    """Convert rupees to an integer number of paise."""
    return int((Decimal(value) * 100).to_integral_value(rounding=ROUND_HALF_UP))
