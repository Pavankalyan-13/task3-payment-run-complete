"""Payment routing and beneficiary-name cleanup."""
from __future__ import annotations

import re
from typing import Optional

from .bill import GrowerBill
from .loaders import Grower

_ACCOUNT_RE = re.compile(r"^\d{9,16}$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def clean_account(account_no: str) -> str:
    """Remove spaces and hyphens from a beneficiary account number."""
    return re.sub(r"[\s-]", "", account_no or "")


def clean_ifsc(ifsc: str) -> str:
    """Strip whitespace and uppercase an IFSC."""
    return "".join((ifsc or "").split()).upper()


def route_payment(bill: GrowerBill, grower: Grower) -> Optional[tuple[str, str]]:
    """Set payment mode and return (reason, detail) when an exception is needed."""
    bill.account_last4 = ""
    if bill.paid == 0:
        bill.payment_mode = "none"
        return ("nothing_to_pay", "")

    if (grower.payment_mode or "").strip().lower() == "cash":
        bill.payment_mode = "cash"
        return None

    account = clean_account(grower.account_no)
    ifsc = clean_ifsc(grower.ifsc)
    account_ok = bool(_ACCOUNT_RE.fullmatch(account))
    ifsc_ok = bool(_IFSC_RE.fullmatch(ifsc))
    if account_ok and ifsc_ok:
        bill.payment_mode = "bank"
        bill.account_last4 = account[-4:]
        return None

    bill.payment_mode = "cash"
    failed = []
    if not account_ok:
        failed.append("account_no")
    if not ifsc_ok:
        failed.append("ifsc")
    return ("invalid_bank_details", ";".join(failed))


def bank_name(display_name: str, grower_code: str) -> str:
    """Return an ASCII, normalized, 30-character beneficiary name."""
    cleaned = re.sub(r"[^A-Z0-9 ]", " ", (display_name or "").upper())
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        cleaned = f"MEMBER {grower_code}"
    return cleaned[:30].ljust(30)
