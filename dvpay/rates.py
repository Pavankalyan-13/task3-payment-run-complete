"""Decimal rate-chart lookup for clonal and seedling green leaf."""
from __future__ import annotations

import csv
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path

BELOW_STANDARD_RATE = {"clonal": Decimal("12.00"), "seedling": Decimal("10.00")}
HALF = Decimal("0.5")


class RateChart:
    def __init__(self, leaf: str, cells: dict[tuple[Decimal, Decimal], Decimal]):
        self.leaf = leaf
        self.cells = cells
        self.flcs = sorted({flc for flc, _ in cells})
        self.moistures = sorted({moisture for _, moisture in cells})
        if not self.flcs or not self.moistures:
            raise ValueError(f"empty rate chart for {leaf}")

    @classmethod
    def load(cls, leaf: str, path: Path) -> "RateChart":
        cells: dict[tuple[Decimal, Decimal], Decimal] = {}
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            moistures = [Decimal(value) for value in header[1:]]
            for row in reader:
                if not row:
                    continue
                flc = Decimal(row[0])
                for moisture, rate in zip(moistures, row[1:]):
                    cells[(flc, moisture)] = Decimal(rate)
        return cls(leaf, cells)

    def rate_for(self, flc: Decimal, moisture: Decimal) -> tuple[Decimal, bool]:
        """Return (rate per kg, below-standard flag) using PAYMENT-RULES.md."""
        flc = Decimal(flc)
        moisture = Decimal(moisture)
        if flc < self.flcs[0] or moisture > self.moistures[-1]:
            return BELOW_STANDARD_RATE[self.leaf], True

        flc_row = flc.to_integral_value(rounding=ROUND_FLOOR)
        flc_row = min(flc_row, self.flcs[-1])
        # Pick the greatest available FLC row not greater than the floored value.
        valid_rows = [row for row in self.flcs if row <= flc_row]
        flc_key = valid_rows[-1] if valid_rows else self.flcs[0]

        # Round moisture upward to a half-point chart column.
        moisture_key = (moisture / HALF).to_integral_value(rounding=ROUND_CEILING) * HALF
        if moisture_key < self.moistures[0]:
            moisture_key = self.moistures[0]
        if moisture_key > self.moistures[-1]:
            return BELOW_STANDARD_RATE[self.leaf], True
        return self.cells[(flc_key, moisture_key)], False


def load_charts(data_dir: Path) -> dict[str, RateChart]:
    return {
        "clonal": RateChart.load("clonal", data_dir / "rate_chart_clonal.csv"),
        "seedling": RateChart.load("seedling", data_dir / "rate_chart_seedling.csv"),
    }
