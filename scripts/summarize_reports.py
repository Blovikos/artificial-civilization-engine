"""Recursively summarize renewable-report.json files into a table and optional CSV."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

FLAG_MAP: tuple[tuple[str, str], ...] = (
    ("A", "adaptive"),
    ("H", "individual_households"),
    ("W", "individual_work_and_harvest"),
    ("R", "individual_recovery"),
    ("S", "sequential_care"),
    ("C", "coordinated_labor_market"),
    ("E", "enforce_attendance"),
    ("F", "initial_fatigue"),
    ("P", "finite_community_food"),
)

DAILY_SUM_COLUMNS: tuple[tuple[str, str], ...] = (
    ("work", "work_completed"),
    ("paid_orders", "paid_orders"),
    ("sleep", "personal_sleep_actions"),
    ("harvested", "harvested"),
    ("unfulfilled", "unfulfilled_household_orders"),
    ("public_meals", "personal_public_meals"),
    ("dismissals", "disciplinary_dismissals"),
    ("rehires", "local_rehires"),
    ("departures", "voluntary_departures"),
)

OPTIONAL_TOP_COLUMNS: tuple[str, ...] = (
    "virtual_days_elapsed",
)


def _format_val(value: Any) -> str:
    if value is None or value == "":
        return ""
    return str(value)


def _build_flags(data: dict[str, Any]) -> str:
    return "".join(letter for letter, key in FLAG_MAP if data.get(key) is True)


def _parse_report(report_path: Path) -> dict[str, Any]:
    with report_path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}

    daily_raw = data.get("daily")
    daily: list[dict[str, Any]] = (
        [row for row in daily_raw if isinstance(row, dict)]
        if isinstance(daily_raw, list)
        else []
    )

    sums: dict[str, int | float] = {col: 0 for col, _ in DAILY_SUM_COLUMNS}
    last_work_day: int | None = None
    last_paid_day: int | None = None
    last_active_day: int | None = None
    last_econ_day: int | None = None
    # End-user visible activity includes actual labor, paid orders,
    # community meals, and personal sleep; extraction alone is not counted.
    active_fields = ("work_completed", "paid_orders",
                     "personal_public_meals", "personal_sleep_actions")
    economic_fields = ("work_completed", "paid_orders")

    for row in daily:
        for col, field in DAILY_SUM_COLUMNS:
            val = row.get(field)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                sums[col] += val

        day_val = row.get("day")
        if isinstance(day_val, int) and not isinstance(day_val, bool):
            if any(isinstance(row.get(key), (int, float))
                   and not isinstance(row.get(key), bool)
                   and row[key] > 0 for key in active_fields):
                last_active_day = day_val if last_active_day is None else max(last_active_day, day_val)
            if any(isinstance(row.get(key), (int, float))
                   and not isinstance(row.get(key), bool)
                   and row[key] > 0 for key in economic_fields):
                last_econ_day = day_val if last_econ_day is None else max(last_econ_day, day_val)
            work_val = row.get("work_completed")
            if isinstance(work_val, (int, float)) and not isinstance(work_val, bool) and work_val > 0:
                if last_work_day is None or day_val > last_work_day:
                    last_work_day = day_val

            paid_val = row.get("paid_orders")
            if isinstance(paid_val, (int, float)) and not isinstance(paid_val, bool) and paid_val > 0:
                if last_paid_day is None or day_val > last_paid_day:
                    last_paid_day = day_val

    # Preserve an authoritative report field if present; older reports
    # derive the same quantity from the daily event counters.
    def report_day(name: str, fallback: int | None) -> int | None:
        value = data.get(name)
        return value if type(value) is int and value >= 0 else fallback

    last_active_day = report_day("last_active_day", last_active_day)
    last_econ_day = report_day("last_economic_activity_day", last_econ_day)

    record: dict[str, Any] = {
        "scenario": report_path.parent.name,
        "seed": _format_val(data.get("seed")),
        "days": _format_val(data.get("days")),
        "regen": _format_val(data.get("regeneration_per_day")),
        "flags": _build_flags(data),
        **{col: sums[col] for col, _ in DAILY_SUM_COLUMNS},
        "last_work_day": _format_val(last_work_day),
        "last_paid_day": _format_val(last_paid_day),
        "last_econ_day": _format_val(last_econ_day),
        "last_active_day": _format_val(last_active_day),
        "money_conserved": _format_val(data.get("money_conserved")),
    }

    for opt_col in OPTIONAL_TOP_COLUMNS:
        if opt_col in data and data[opt_col] is not None:
            record[opt_col] = _format_val(data[opt_col])

    return record


def _render_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    str_rows = [[_format_val(row.get(col, "")) for col in columns] for row in rows]
    widths = [
        max([len(col)] + [len(r[idx]) for r in str_rows])
        for idx, col in enumerate(columns)
    ]
    header = "  ".join(col.ljust(widths[i]) for i, col in enumerate(columns))
    sep = "  ".join("-" * widths[i] for i in range(len(columns)))
    body = [
        "  ".join(r[i].ljust(widths[i]) for i in range(len(columns)))
        for r in str_rows
    ]
    return "\n".join([header, sep, *body])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Recursively summarize renewable-report.json files."
    )
    parser.add_argument("folder", type=Path, help="Root directory to scan recursively")
    parser.add_argument("--csv", dest="csv_path", type=Path, default=None, help="Optional output CSV path")
    args = parser.parse_args(argv)

    root: Path = args.folder
    if not root.exists() or not root.is_dir():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        print("found 0 reports")
        return 1

    report_paths = sorted(p for p in root.rglob("renewable-report.json") if p.is_file())
    if not report_paths:
        print(f"No renewable-report.json files found in {root}", file=sys.stderr)
        print("found 0 reports")
        return 1

    records = []
    for path in report_paths:
        try:
            records.append(_parse_report(path))
        except (OSError, ValueError, TypeError) as exc:
            print(f"Error reading {path}: {exc}", file=sys.stderr)
            return 1

    base_columns = [
        "scenario",
        "seed",
        "days",
        "regen",
        "flags",
        *[col for col, _ in DAILY_SUM_COLUMNS],
        "last_work_day",
        "last_paid_day",
        "last_econ_day",
        "last_active_day",
        "money_conserved",
    ]
    present_optional = [
        col for col in OPTIONAL_TOP_COLUMNS if any(col in rec for rec in records)
    ]
    columns = [*base_columns, *present_optional]

    print(_render_table(records, columns))
    print(f"found {len(records)} reports")

    if args.csv_path is not None:
        args.csv_path.parent.mkdir(parents=True, exist_ok=True)
        with args.csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for rec in records:
                writer.writerow({col: _format_val(rec.get(col, "")) for col in columns})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())