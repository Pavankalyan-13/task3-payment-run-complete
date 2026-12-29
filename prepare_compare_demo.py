"""Create a separate, reproducible input set for the dvpay compare demonstration.

Run from the task3-complete-repository root:
    python prepare_compare_demo.py

The original data/ directory is never modified. The script recreates data_changed/.
"""
from __future__ import annotations

import csv
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data"
TARGET = ROOT / "data_changed"


def read_csv(path: Path) -> list[list[str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


def write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)


def main() -> None:
    if not SOURCE.is_dir():
        raise SystemExit(f"Original data folder not found: {SOURCE}")

    # Always start from the pristine original inputs so this is reproducible.
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(SOURCE, TARGET)

    # 1) Raise the FLC 82 / moisture 2.5 clonal chart cell by ₹1/kg.
    chart_path = TARGET / "rate_chart_clonal.csv"
    chart = read_csv(chart_path)
    moisture_index = chart[0].index("2.5")
    matching_rows = [row for row in chart[1:] if row and row[0] == "82"]
    if len(matching_rows) != 1:
        raise SystemExit("Expected exactly one FLC 82 row in rate_chart_clonal.csv")
    chart_row = matching_rows[0]
    old_rate = chart_row[moisture_index]
    if old_rate != "35.65":
        raise SystemExit(
            f"Unexpected original FLC 82 / moisture 2.5 rate: {old_rate}; expected 35.65"
        )
    chart_row[moisture_index] = "36.65"
    write_csv(chart_path, chart)

    # 2) Increase the L0201 instalment for grower G0613 by ₹150.
    loan_path = TARGET / "loan_ledger.csv"
    loans = read_csv(loan_path)
    loan_rows = [row for row in loans[1:] if row and row[0] == "L0201"]
    if len(loan_rows) != 1:
        raise SystemExit("Expected exactly one L0201 row in loan_ledger.csv")
    loan_row = loan_rows[0]
    if len(loan_row) < 4 or loan_row[1] != "G0613" or loan_row[3] != "1450.00":
        raise SystemExit("The original L0201 row did not match the expected sample data")
    loan_row[3] = "1600.00"
    write_csv(loan_path, loans)

    # 3) Cancel G0781's 13.51 kg seedling delivery on 11 Nov morning.
    collection_path = TARGET / "collections_2026-11-C2.csv"
    collections = read_csv(collection_path)
    cancelled = [
        row for row in collections[1:]
        if len(row) >= 6
        and row[0] == "2026-11-11"
        and row[1] == "M"
        and row[3] == "G0781"
        and row[4] == "seedling"
        and row[5] == "13.51"
    ]
    if len(cancelled) != 1:
        raise SystemExit("Expected exactly one matching G0781 delivery to cancel")
    collections = [
        row for index, row in enumerate(collections)
        if index == 0 or not (
            len(row) >= 6
            and row[0] == "2026-11-11"
            and row[1] == "M"
            and row[3] == "G0781"
            and row[4] == "seedling"
            and row[5] == "13.51"
        )
    ]
    write_csv(collection_path, collections)

    print(f"Created modified input folder: {TARGET.name}/")
    print("1. Clonal FLC 82 / moisture 2.5 rate: ₹35.65 -> ₹36.65 per kg")
    print("2. Loan L0201 for G0613 instalment: ₹1,450.00 -> ₹1,600.00")
    print("3. Cancelled G0781 seedling delivery: 11 Nov 2026, morning, 13.51 kg")
    print("Original data/ was not changed.")


if __name__ == "__main__":
    main()
