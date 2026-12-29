"""Tests for the payment-run statement comparison command."""
import tempfile
import unittest
from pathlib import Path

from dvpay.compare import compare_runs


def write_statement(root: Path, code: str, text: str) -> None:
    folder = root / "statements"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{code}.txt").write_text(text, encoding="utf-8")


BASE = """DEVAMALAI CO-OPERATIVE\nGrower : G0001 Member One\nCentre : C01\nLeaf value                                       100.00\nGROSS                                            100.00\nNET                                              100.00\nRounding                                           0.00\nAMOUNT PAID                                      100.00\n"""


class CompareTests(unittest.TestCase):
    def roots(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        old, new = base / "old", base / "new"
        (old / "statements").mkdir(parents=True)
        (new / "statements").mkdir(parents=True)
        return old, new

    def test_identical_runs_report_no_changes(self):
        old, new = self.roots()
        write_statement(old, "G0001", BASE)
        write_statement(new, "G0001", BASE)
        self.assertIn("No changes found", compare_runs(old, new))

    def test_changed_grower_and_amount_delta_are_reported(self):
        old, new = self.roots()
        write_statement(old, "G0001", BASE)
        changed = BASE.replace("100.00", "125.00")
        write_statement(new, "G0001", changed)
        report = compare_runs(old, new)
        self.assertIn("Changed growers: 1 (G0001)", report)
        self.assertIn("AMOUNT PAID", report)
        self.assertIn("+₹25.00", report)

    def test_new_statement_is_reported(self):
        old, new = self.roots()
        write_statement(new, "G0002", BASE.replace("G0001", "G0002"))
        self.assertIn("NEW statement", compare_runs(old, new))

    def test_removed_statement_is_reported(self):
        old, new = self.roots()
        write_statement(old, "G0003", BASE.replace("G0001", "G0003"))
        self.assertIn("REMOVED statement", compare_runs(old, new))

    def test_missing_statement_folder_has_clear_error(self):
        old, new = self.roots()
        (old / "statements").rmdir()
        with self.assertRaises(FileNotFoundError):
            compare_runs(old, new)


if __name__ == "__main__":
    unittest.main()
