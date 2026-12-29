"""Additional learner-written edge-case tests for the payment rules."""
import tempfile
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from dvpay.bankfile import build_bank_file
from dvpay.bill import DeductionLine, compute_bill, recover
from dvpay.cycle import bonus_threshold, parse_cycle_id
from dvpay.rates import load_charts
from dvpay.payments import route_payment

from helpers import DATA, bag, grower, loan, sale


class MyAdditionalCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.charts = load_charts(DATA)

    def test_two_loans_are_recovered_in_loan_id_order(self):
        b = compute_bill(
            grower(), parse_cycle_id("2026-11-C2"), [bag(11, kg="20.00")],
            [loan("L0002", "100.00", "100.00"), loan("L0001", "100.00", "100.00")],
            [], D("0.00"), self.charts,
        )
        self.assertEqual([line.ref for line in b.deductions if line.kind == "loan"], ["L0001", "L0002"])

    def test_input_sales_without_leaf_are_still_billed(self):
        b = compute_bill(
            grower(), parse_cycle_id("2026-11-C2"), [], [],
            [sale(15, "50.00")], D("0.00"), self.charts,
        )
        self.assertEqual(b.leaf_value, D("0.00"))
        self.assertEqual(b.net, D("0.00"))
        self.assertEqual(b.carry_forward_closing, D("50.00"))

    def test_closed_loan_is_not_deducted_or_listed_as_open(self):
        b = compute_bill(
            grower(), parse_cycle_id("2026-11-C2"), [bag(11)],
            [loan("L-CLOSED", "100.00", "0.00")], [], D("0.00"), self.charts,
        )
        self.assertFalse(any(line.kind == "loan" for line in b.deductions))
        self.assertEqual(b.loan_balances, [])

    def test_february_c3_has_sixteen_shifts_and_thirteen_shift_threshold(self):
        cycle = parse_cycle_id("2027-02-C3")
        self.assertEqual(cycle.shifts, 16)
        self.assertEqual(bonus_threshold(cycle.shifts), 13)

    def test_bank_file_when_there_are_no_bank_payments(self):
        from dvpay.bill import GrowerBill, LeafLine
        z = D("0.00")
        b = GrowerBill("G9001", "Cash Member", "C01", LeafLine("clonal"), LeafLine("seedling"),
                       z, 0, 20, 16, z, z, z, [], z, z, z, z)
        member = grower(mode="cash", account="", ifsc="")
        route_payment(b, member)
        bank_text = build_bank_file([b], {"G9001": member}, parse_cycle_id("2026-11-C2"), date(2026, 11, 23))
        lines = bank_text.split("\r\n")[:-1]
        self.assertEqual(len(lines), 2)  # header and trailer only
        self.assertTrue(all(len(line) == 80 for line in lines))
        self.assertTrue(bank_text.endswith("\r\n"))

    def test_recovery_never_exceeds_gross(self):
        lines = recover(D("12.00"), [DeductionLine("carry_forward", "", D("20.00"))])
        self.assertEqual(lines[0].recovered, D("12.00"))

    def test_pay_date_is_three_days_after_cycle_end(self):
        self.assertEqual(parse_cycle_id("2026-11-C2").default_pay_date, date(2026, 11, 23))


if __name__ == "__main__":
    unittest.main()
