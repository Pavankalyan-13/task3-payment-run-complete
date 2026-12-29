"""Build one grower's bill for one payment cycle."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from .cycle import Cycle, bonus_threshold
from .loaders import Collection, InputSale, Loan, Grower
from .money import ZERO, PAISE, round_paise, round_rupee
from .rates import RateChart

DEDUCTION_ORDER = ("carry_forward", "share_capital", "loan", "inputs")


@dataclass
class LeafLine:
    leaf: str
    kg: Decimal = ZERO
    avg_flc: Optional[Decimal] = None
    avg_moisture: Optional[Decimal] = None
    amount: Decimal = ZERO


@dataclass
class DeductionLine:
    kind: str
    ref: str
    due: Decimal
    recovered: Decimal = ZERO


@dataclass
class GrowerBill:
    grower_code: str
    display_name: str
    centre_id: str
    clonal: LeafLine
    seedling: LeafLine
    below_standard_kg: Decimal
    shifts_supplied: int
    cycle_shifts: int
    bonus_threshold: int
    leaf_value: Decimal
    bonus: Decimal
    gross: Decimal
    deductions: list[DeductionLine]
    net: Decimal
    rounding: Decimal
    paid: Decimal
    carry_forward_closing: Decimal
    loan_balances: list[tuple[str, Decimal]] = field(default_factory=list)
    payment_mode: str = ""
    account_last4: str = ""


def recover(gross: Decimal, deductions: list[DeductionLine]) -> list[DeductionLine]:
    """Recover deductions in list order, never taking more than remaining gross."""
    remaining = max(Decimal(gross), ZERO)
    for line in deductions:
        due = max(Decimal(line.due), ZERO)
        line.recovered = min(due, remaining).quantize(PAISE)
        remaining = (remaining - line.recovered).quantize(PAISE)
    return deductions


def _weighted_average(rows: list[Collection], attr: str, total_kg: Decimal) -> Optional[Decimal]:
    if total_kg == ZERO:
        return None
    weighted = sum((r.kg * getattr(r, attr) for r in rows), Decimal("0"))
    return (weighted / total_kg).quantize(PAISE, rounding=ROUND_HALF_UP)


def compute_bill(
    grower: Grower,
    cycle: Cycle,
    collections: list[Collection],
    loans: list[Loan],
    input_sales: list[InputSale],
    opening_carry_forward: Decimal,
    charts: dict[str, RateChart],
) -> GrowerBill:
    """Calculate leaf value, bonus, ordered deductions, net payment and balances."""
    rows = [r for r in collections if r.grower_code == grower.grower_code and cycle.contains(r.date)]
    cycle_loans = sorted(
        (loan for loan in loans if loan.grower_code == grower.grower_code),
        key=lambda loan: loan.loan_id,
    )
    cycle_sales = [
        sale for sale in input_sales
        if sale.grower_code == grower.grower_code and cycle.contains(sale.date)
    ]

    leaf_lines: dict[str, LeafLine] = {}
    below_standard_kg = ZERO
    for leaf in ("clonal", "seedling"):
        leaf_rows = [row for row in rows if row.leaf == leaf]
        total_kg = sum((row.kg for row in leaf_rows), Decimal("0")).quantize(PAISE)
        amount = ZERO
        for row in leaf_rows:
            rate, below = charts[leaf].rate_for(row.flc, row.moisture)
            amount += round_paise(row.kg * rate)
            if below:
                below_standard_kg += row.kg
        amount = round_paise(amount)
        leaf_lines[leaf] = LeafLine(
            leaf=leaf,
            kg=total_kg,
            avg_flc=_weighted_average(leaf_rows, "flc", total_kg),
            avg_moisture=_weighted_average(leaf_rows, "moisture", total_kg),
            amount=amount,
        )

    below_standard_kg = below_standard_kg.quantize(PAISE)
    leaf_value = round_paise(leaf_lines["clonal"].amount + leaf_lines["seedling"].amount)
    total_kg = (leaf_lines["clonal"].kg + leaf_lines["seedling"].kg).quantize(PAISE)
    shifts_supplied = len({(row.date, row.shift) for row in rows})
    threshold = bonus_threshold(cycle.shifts)
    bonus = round_paise(Decimal("0.50") * total_kg) if shifts_supplied >= threshold else ZERO
    gross = round_paise(leaf_value + bonus)

    deductions: list[DeductionLine] = []
    opening_carry_forward = round_paise(Decimal(opening_carry_forward))
    if opening_carry_forward > ZERO:
        deductions.append(DeductionLine("carry_forward", "", opening_carry_forward))

    days_since_joining = (cycle.end - grower.joined_on).days
    if 0 <= days_since_joining < 365:
        share_due = min(round_paise(leaf_value * Decimal("0.02")), Decimal("150.00"))
        if share_due > ZERO:
            deductions.append(DeductionLine("share_capital", "", share_due))

    for loan in cycle_loans:
        balance = round_paise(loan.balance_before)
        instalment = round_paise(loan.instalment)
        due = min(balance, instalment)
        if balance > ZERO and due > ZERO:
            deductions.append(DeductionLine("loan", loan.loan_id, due))

    inputs_due = round_paise(sum((sale.amount for sale in cycle_sales), ZERO))
    if inputs_due > ZERO:
        deductions.append(DeductionLine("inputs", "", inputs_due))

    recover(gross, deductions)
    total_recovered = sum((line.recovered for line in deductions), ZERO)
    net = round_paise(gross - total_recovered)
    paid = round_rupee(net)
    rounding = round_paise(paid - net)

    closing_carry = ZERO
    for line in deductions:
        if line.kind in {"carry_forward", "share_capital", "inputs"}:
            closing_carry += line.due - line.recovered
    closing_carry = round_paise(closing_carry)

    recovered_by_loan = {line.ref: line.recovered for line in deductions if line.kind == "loan"}
    loan_balances = [
        (loan.loan_id, round_paise(loan.balance_before - recovered_by_loan.get(loan.loan_id, ZERO)))
        for loan in cycle_loans if loan.balance_before > ZERO
    ]

    return GrowerBill(
        grower_code=grower.grower_code,
        display_name=grower.display_name,
        centre_id=grower.centre_id,
        clonal=leaf_lines["clonal"],
        seedling=leaf_lines["seedling"],
        below_standard_kg=below_standard_kg,
        shifts_supplied=shifts_supplied,
        cycle_shifts=cycle.shifts,
        bonus_threshold=threshold,
        leaf_value=leaf_value,
        bonus=bonus,
        gross=gross,
        deductions=deductions,
        net=net,
        rounding=rounding,
        paid=paid,
        carry_forward_closing=closing_carry,
        loan_balances=loan_balances,
    )
