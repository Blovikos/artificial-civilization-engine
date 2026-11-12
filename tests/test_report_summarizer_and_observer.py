"""Offline CI checks for Gemini's reporting utilities without external services."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.summarize_reports import _parse_report, main


def _report(folder: Path, daily: list[dict], **fields) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "renewable-report.json"
    path.write_text(json.dumps({
        "seed": 77, "days": 90, "regeneration_per_day": 1,
        "money_conserved": True, "daily": daily, **fields
    }), encoding="utf-8")
    return path


def test_active_day_is_distinct_from_economic_day(tmp_path):
    report = _report(tmp_path / "scenario", [
        {"day": 1, "work_completed": 2, "paid_orders": 1},
        {"day": 4, "personal_public_meals": 1},
        {"day": 8, "personal_sleep_actions": 1},
        {"day": 11, "harvested": 1},
    ])
    parsed = _parse_report(report)
    assert parsed["work"] == 2
    assert parsed["paid_orders"] == 1
    assert parsed["last_work_day"] == "1"
    assert parsed["last_econ_day"] == "1"
    assert parsed["last_active_day"] == "8"
    assert parsed["harvested"] == 1


def test_no_active_day_is_empty_not_scenario_end(tmp_path):
    report = _report(tmp_path / "inactive", [
        {"day": 1, "harvested": 2},
        {"day": 2, "unfulfilled_household_orders": 3},
    ])
    parsed = _parse_report(report)
    assert parsed["last_active_day"] == ""
    assert parsed["last_econ_day"] == ""
    assert parsed["unfulfilled"] == 3


def test_report_authority_and_unknown_new_fields(tmp_path):
    report = _report(tmp_path / "new", [
        {"day": 1, "work_completed": 1},
    ], last_active_day=14, last_economic_activity_day=13,
        virtual_days_elapsed=90.25)
    parsed = _parse_report(report)
    assert parsed["last_active_day"] == "14"
    assert parsed["last_econ_day"] == "13"
    assert parsed["virtual_days_elapsed"] == "90.25"


def test_recursive_twenty_two_reports_print_one_table_and_csv(tmp_path, capsys):
    for idx in range(22):
        _report(tmp_path / "smoke" / f"case-{idx:02}", [
            {"day": 1, "work_completed": 1,
             "personal_sleep_actions": 1},
        ], seed=idx)
    csv_path = tmp_path / "summary.csv"
    assert main([str(tmp_path / "smoke"), "--csv", str(csv_path)]) == 0
    output = capsys.readouterr().out
    assert "found 22 reports" in output
    assert output.count("case-") == 22
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 22
    assert {r["seed"] for r in rows} == {str(i) for i in range(22)}
    assert all(r["last_active_day"] == "1" for r in rows)


def test_malformed_report_fails_without_partial_table(tmp_path, capsys):
    _report(tmp_path / "a", [{"day": 1, "paid_orders": 1}])
    broken = tmp_path / "b" / "renewable-report.json"
    broken.parent.mkdir()
    broken.write_text("{invalid", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
    assert "Error reading" in capsys.readouterr().err


def test_demo_uses_real_line_breaks():
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'print("\\n=== Artificial Civilization Engine ===")' in source
    assert 'print("\\nRun completed.' in source
    assert 'print("\\\\n=== Artificial Civilization Engine ===")' not in source


def test_demo_execution_outputs_real_newlines(tmp_path):
    output = subprocess.run(
        [sys.executable, "-m", "app.main"],
        cwd=tmp_path, capture_output=True, text=True,
        check=True, timeout=30,
    ).stdout
    assert output.startswith("\\n=== Artificial Civilization Engine ===\\n")
    assert "\\\\n=== Artificial Civilization Engine" not in output
    assert "\\nRun completed. This is a deterministic mechanics demo" in output


def test_observer_is_self_contained_and_uses_safe_local_file_reader():
    html = (Path(__file__).parents[1] / "tools" / "observer.html").read_text(encoding="utf-8")
    assert "new FileReader()" in html
    assert 'document.createElement("canvas")' in html
    assert "last_active_day" in html
    assert "work_completed" in html
    assert "unfulfilled_household_orders" in html
    assert "harvested" in html
    assert "fetch(" not in html
    assert "eval(" not in html
