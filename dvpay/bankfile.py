"""Build the NSB-BULK v1 fixed-width bank upload file."""
from __future__ import annotations

from datetime import date

from .bill import GrowerBill
from .cycle import Cycle
from .loaders import Grower
from .money import to_paise
from .payments import bank_name, clean_account, clean_ifsc

DEBIT_ACCOUNT = "0004012000172635"


def _digits(value: int, width: int, field: str) -> str:
    text = str(value)
    if len(text) > width:
        raise ValueError(f"{field} does not fit in {width} digits")
    return text.zfill(width)


def build_bank_file(bills: list[GrowerBill], growers: dict[str, Grower], cycle: Cycle, pay_date: date) -> str:
    """Return header, bank details and trailer with CRLF endings (80 chars each)."""
    reference = "DVPAY" + cycle.id.replace("-", "")
    if len(reference) > 16:
        raise ValueError("cycle reference does not fit bank batch-reference field")
    header = (
        "H" + pay_date.strftime("%Y%m%d") + DEBIT_ACCOUNT
        + reference.ljust(16) + " " * 39
    )

    bank_bills = [bill for bill in bills if bill.payment_mode == "bank" and bill.paid > 0]
    bank_bills.sort(key=lambda bill: (bill.centre_id, bill.grower_code))
    details: list[str] = []
    total_paise = 0
    for sequence, bill in enumerate(bank_bills, start=1):
        grower = growers[bill.grower_code]
        account = clean_account(grower.account_no)
        ifsc = clean_ifsc(grower.ifsc)
        if len(account) > 16:
            raise ValueError(f"account number for {bill.grower_code} exceeds 16 digits")
        if len(ifsc) != 11:
            raise ValueError(f"invalid IFSC reached bank-file builder for {bill.grower_code}")
        amount_paise = to_paise(bill.paid)
        total_paise += amount_paise
        detail = (
            "D" + _digits(sequence, 5, "sequence")
            + account.zfill(16)
            + ifsc
            + _digits(amount_paise, 12, "amount in paise")
            + bank_name(grower.display_name, grower.grower_code)
            + bill.grower_code[:5].ljust(5)
        )
        if len(detail) != 80:
            raise AssertionError(f"bank detail line for {bill.grower_code} is {len(detail)} characters")
        details.append(detail)

    trailer = "T" + _digits(len(details), 5, "detail count") + _digits(total_paise, 15, "total paise") + " " * 59
    lines = [header, *details, trailer]
    if any(len(line) != 80 for line in lines):
        raise AssertionError("bank file contains a line that is not exactly 80 characters")
    return "\r\n".join(lines) + "\r\n"
