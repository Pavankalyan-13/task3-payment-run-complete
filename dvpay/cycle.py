"""Payment cycles: C1 = days 1-10, C2 = days 11-20, C3 = day 21 to month end."""
from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta

_CYCLE_ID = re.compile(r"^(\d{4})-(\d{2})-C([123])$")


@dataclass(frozen=True)
class Cycle:
    id: str
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def shifts(self) -> int:
        return self.days * 2

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    @property
    def default_pay_date(self) -> date:
        return self.end + timedelta(days=3)


def parse_cycle_id(cycle_id: str) -> Cycle:
    """Parse and validate a cycle identifier such as ``2026-11-C2``."""
    match = _CYCLE_ID.fullmatch(cycle_id or "")
    if not match:
        raise ValueError(f"not a cycle id: {cycle_id!r} (expected e.g. 2026-11-C2)")
    year, month, number = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    try:
        if number == 1:
            start, end = date(year, month, 1), date(year, month, 10)
        elif number == 2:
            start, end = date(year, month, 11), date(year, month, 20)
        else:
            start = date(year, month, 21)
            end = date(year, month, calendar.monthrange(year, month)[1])
    except ValueError as exc:
        raise ValueError(f"invalid cycle id {cycle_id!r}: {exc}") from None
    return Cycle(cycle_id, start, end)


def bonus_threshold(cycle_shifts: int) -> int:
    """Return ceil(80% of the number of cycle shifts), without using float."""
    if cycle_shifts < 0:
        raise ValueError("cycle_shifts cannot be negative")
    return (cycle_shifts * 4 + 4) // 5
