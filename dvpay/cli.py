"""Command-line interface for a complete Devamalai payment cycle."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from .bankfile import build_bank_file
from .bill import GrowerBill, compute_bill
from .cycle import parse_cycle_id
from .loaders import (
    load_collections, load_input_sales, load_loans, load_growers,
    load_opening_carry_forward,
)
from .money import ZERO, fmt
from .payments import route_payment
from .rates import load_charts
from .statement import render_statement


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dvpay", description="Devamalai ten-day payment run (fictional co-operative).")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="compute bills and write all output files for one cycle")
    run.add_argument("--data", type=Path, default=Path("data"), help="folder with input CSV files")
    run.add_argument("--cycle", required=True, help="cycle id, for example 2026-11-C2")
    run.add_argument("--out", type=Path, default=Path("out"), help="output root")
    run.add_argument("--pay-date", type=date.fromisoformat, default=None, help="payment date YYYY-MM-DD")
    compare = sub.add_parser("compare", help="compare two payment-run output folders")
    compare.add_argument("--old", type=Path, required=True, help="old output cycle folder")
    compare.add_argument("--new", type=Path, required=True, help="new output cycle folder")
    return parser


def _write_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def run_cycle(data_dir: Path, cycle_id: str, out_root: Path, pay_date: date | None) -> int:
    """Load the cycle inputs, calculate bills and write all required deliverables."""
    try:
        cycle = parse_cycle_id(cycle_id)
        collections_path = data_dir / f"collections_{cycle_id}.csv"
        required = [
            data_dir / "growers.csv", collections_path, data_dir / "loan_ledger.csv",
            data_dir / "input_sales.csv", data_dir / "opening_carry_forward.csv",
            data_dir / "rate_chart_clonal.csv", data_dir / "rate_chart_seedling.csv",
        ]
        missing = [path for path in required if not path.is_file()]
        if missing:
            raise FileNotFoundError("missing input file(s): " + ", ".join(str(p) for p in missing))

        growers = load_growers(data_dir / "growers.csv")
        collections = load_collections(collections_path)
        loans = load_loans(data_dir / "loan_ledger.csv")
        sales = load_input_sales(data_dir / "input_sales.csv")
        opening_cf = load_opening_carry_forward(data_dir / "opening_carry_forward.csv")
        charts = load_charts(data_dir)
        payment_date = pay_date or cycle.default_pay_date

        collections_by_grower: dict[str, list] = {}
        loans_by_grower: dict[str, list] = {}
        sales_by_grower: dict[str, list] = {}
        for row in collections:
            collections_by_grower.setdefault(row.grower_code, []).append(row)
        for row in loans:
            loans_by_grower.setdefault(row.grower_code, []).append(row)
        for row in sales:
            sales_by_grower.setdefault(row.grower_code, []).append(row)

        eligible_codes = set()
        for code in growers:
            has_collection = any(cycle.contains(row.date) for row in collections_by_grower.get(code, []))
            has_cf = opening_cf.get(code, ZERO) > ZERO
            has_open_loan = any(loan.balance_before > ZERO for loan in loans_by_grower.get(code, []))
            has_sale = any(cycle.contains(row.date) for row in sales_by_grower.get(code, []))
            if has_collection or has_cf or has_open_loan or has_sale:
                eligible_codes.add(code)

        bills: list[GrowerBill] = []
        exceptions: list[list[str]] = []
        for code in sorted(eligible_codes):
            grower = growers[code]
            bill = compute_bill(
                grower, cycle,
                collections_by_grower.get(code, []),
                loans_by_grower.get(code, []),
                sales_by_grower.get(code, []),
                opening_cf.get(code, ZERO), charts,
            )
            if bill.below_standard_kg > ZERO:
                exceptions.append([code, "below_standard_leaf", fmt(bill.below_standard_kg)])
            route_exception = route_payment(bill, grower)
            if route_exception:
                reason, detail = route_exception
                exceptions.append([code, reason, detail])
            bills.append(bill)

        target = out_root / cycle_id
        if target.exists():
            shutil.rmtree(target)
        (target / "statements").mkdir(parents=True, exist_ok=True)

        for bill in bills:
            statement_path = target / "statements" / f"{bill.grower_code}.txt"
            statement_path.write_text(render_statement(bill, cycle), encoding="utf-8", newline="\n")

        bank_text = build_bank_file(bills, growers, cycle, payment_date)
        (target / f"bank_credit_{cycle_id}.txt").write_bytes(bank_text.encode("ascii"))

        cash_rows = [
            [b.centre_id, b.grower_code, b.display_name, fmt(b.paid)]
            for b in sorted(bills, key=lambda b: (b.centre_id, b.grower_code))
            if b.payment_mode == "cash" and b.paid > ZERO
        ]
        _write_csv(target / "cash_register.csv", ["centre_id", "grower_code", "display_name", "amount"], cash_rows)

        carry_rows = [
            [b.grower_code, fmt(b.carry_forward_closing)]
            for b in sorted(bills, key=lambda b: b.grower_code) if b.carry_forward_closing > ZERO
        ]
        _write_csv(target / "carry_forward_closing.csv", ["grower_code", "amount"], carry_rows)

        recovered_loans = {
            (b.grower_code, line.ref): line.recovered
            for b in bills for line in b.deductions if line.kind == "loan"
        }
        loan_rows = []
        for loan in sorted(loans, key=lambda row: row.loan_id):
            recovered = recovered_loans.get((loan.grower_code, loan.loan_id), ZERO)
            after = (loan.balance_before - recovered).quantize(Decimal("0.01"))
            loan_rows.append([loan.loan_id, loan.grower_code, fmt(loan.balance_before), fmt(recovered), fmt(after)])
        _write_csv(target / "loans_closing.csv", ["loan_id", "grower_code", "balance_before", "recovered", "balance_after"], loan_rows)

        exceptions.sort(key=lambda row: (row[0], row[1]))
        _write_csv(target / "exceptions.csv", ["grower_code", "reason", "detail"], exceptions)

        def sum_money(values):
            return sum(values, ZERO).quantize(Decimal("0.01"))

        recovered_totals = {
            kind: sum_money(line.recovered for bill in bills for line in bill.deductions if line.kind == kind)
            for kind in ("carry_forward", "share_capital", "loan", "inputs")
        }
        bank_bills = [b for b in bills if b.payment_mode == "bank"]
        cash_bills = [b for b in bills if b.payment_mode == "cash"]
        summary = {
            "cycle": cycle.id,
            "pay_date": payment_date.isoformat(),
            "statements": len(bills),
            "leaf_kg": fmt(sum_money(b.clonal.kg + b.seedling.kg for b in bills)),
            "leaf_value": fmt(sum_money(b.leaf_value for b in bills)),
            "bonus": fmt(sum_money(b.bonus for b in bills)),
            "gross": fmt(sum_money(b.gross for b in bills)),
            "recovered": {key: fmt(value) for key, value in recovered_totals.items()},
            "net": fmt(sum_money(b.net for b in bills)),
            "paid": fmt(sum_money(b.paid for b in bills)),
            "bank": {"count": len(bank_bills), "total": fmt(sum_money(b.paid for b in bank_bills))},
            "cash": {"count": len(cash_bills), "total": fmt(sum_money(b.paid for b in cash_bills))},
            "nothing_to_pay": sum(1 for b in bills if b.payment_mode == "none"),
            "carry_forward_closing": fmt(sum_money(b.carry_forward_closing for b in bills)),
        }
        (target / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"Payment run completed: {cycle.id}")
        print(f"Statements: {len(bills)}")
        print(f"Output: {target}")
        print(f"Total paid: ₹{summary['paid']}")
        return 0
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        return run_cycle(args.data, args.cycle, args.out, args.pay_date)
    if args.command == "compare":
        from .compare import compare_runs
        report = compare_runs(args.old, args.new)
        print(report)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
