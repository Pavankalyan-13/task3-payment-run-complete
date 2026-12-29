"""Compare two payment-run output directories using their rendered statements."""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

_AMOUNT_RE = re.compile(r"\s(-?\d+\.\d{2})(?:\s+\(due\s+-?\d+\.\d{2}\))?$")


def _statement_map(path: Path) -> dict[str, tuple[str, Decimal | None]]:
    """Map stable statement row labels to their full text and displayed amount."""
    result: dict[str, tuple[str, Decimal | None]] = {}
    if not path.exists():
        return result
    for index, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.rstrip()
        if not line:
            continue
        if line.startswith("Clonal"):
            key = "Clonal leaf"
        elif line.startswith("Seedling"):
            key = "Seedling leaf"
        elif line.startswith("Below-standard kg"):
            key = "Below-standard kg"
        elif line.startswith("Shifts supplied:"):
            key = "Shifts supplied"
        elif line.startswith("Grower :"):
            key = "Grower"
        elif line.startswith("Centre :"):
            key = "Centre"
        else:
            key = line[:44].strip() or f"line {index}"
        match = _AMOUNT_RE.search(line)
        amount = Decimal(match.group(1)) if match else None
        result[key] = (line, amount)
    return result


def compare_runs(old_dir: Path, new_dir: Path) -> str:
    """Return a human-readable report of growers and statement rows that changed.

    ``old_dir`` and ``new_dir`` are cycle output folders, each containing a
    ``statements`` directory.
    """
    old_dir, new_dir = Path(old_dir), Path(new_dir)
    old_statements = old_dir / "statements"
    new_statements = new_dir / "statements"
    if not old_statements.is_dir():
        raise FileNotFoundError(f"statement directory not found: {old_statements}")
    if not new_statements.is_dir():
        raise FileNotFoundError(f"statement directory not found: {new_statements}")

    old_files = {p.stem: p for p in old_statements.glob("*.txt")}
    new_files = {p.stem: p for p in new_statements.glob("*.txt")}
    changed: list[str] = []
    reports: list[str] = []

    for code in sorted(set(old_files) | set(new_files)):
        old_rows = _statement_map(old_files[code]) if code in old_files else {}
        new_rows = _statement_map(new_files[code]) if code in new_files else {}
        changed_keys = [key for key in sorted(set(old_rows) | set(new_rows))
                        if old_rows.get(key, (None, None)) != new_rows.get(key, (None, None))]
        if not changed_keys:
            continue
        changed.append(code)
        reports.append(f"{code}:")
        if code not in old_files:
            reports.append("  NEW statement (not present in old run)")
        elif code not in new_files:
            reports.append("  REMOVED statement (not present in new run)")
        for key in changed_keys:
            old_line, old_amount = old_rows.get(key, ("<not present>", None))
            new_line, new_amount = new_rows.get(key, ("<not present>", None))
            if old_amount is not None and new_amount is not None:
                delta = new_amount - old_amount
                sign = "+" if delta > 0 else ""
                reports.append(f"  {key}: ₹{old_amount:.2f} -> ₹{new_amount:.2f} (change {sign}₹{delta:.2f})")
            else:
                reports.append(f"  {key}:")
                reports.append(f"    OLD: {old_line}")
                reports.append(f"    NEW: {new_line}")

    if not changed:
        return "No changes found between the two payment runs."
    heading = f"Changed growers: {len(changed)} ({', '.join(changed)})"
    return heading + "\n" + "\n".join(reports)
