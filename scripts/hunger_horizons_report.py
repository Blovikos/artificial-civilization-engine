"""Read-only comparison of existing 30/90-day renewable physiology worlds.

This is NOT the RC3 30-day serial study or the unmerged Core B dispatcher.
No writer, model, provider or simulated-world state is touched.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ARMS = ("unfatigued", "fatigued")
HORIZONS = (30, 90)
POPULATION = 12
DAY_FIELDS = {
    "day_end_severe_hunger_over_0_9": "severe_hunger_residents_12",
    "paid_purchase_orders": "paid_orders",
    "actual_flour_eaten_portions": "flour_eaten",
    "actual_paid_eater_person_days": "paid_eaters_12",
    "completed_work_orders": "work_completed",
    "harvested_units": "harvested",
    "completed_sleep_actions": "personal_sleep_actions",
}


def _integer(value: object, name: str, low: int = 0, high: int | None = None) -> int:
    if type(value) is not int or value < low or (high is not None and value > high):
        raise ValueError(f"Invalid {name}: {value!r}")
    return value


def _json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        obj = json.load(handle)
    if not isinstance(obj, dict):
        raise ValueError(f"Not a JSON object: {path}")
    return obj


def _check_report(report: dict, *, days: int, seed: int) -> list[dict]:
    if report.get("days") != days or report.get("seed") != seed:
        raise ValueError("Wrong horizon/seed in raw renewable report.")
    if report.get("resident_population") != POPULATION:
        raise ValueError("Expected exactly 12 residents.")
    if (report.get("money_conserved") is not True
            or report.get("opening_world_cash_minor") != report.get("closing_world_cash_minor")
            or report.get("funding_during_run_minor") != 0
            or not all(x.get("reconciles") is True
                       for x in report.get("enterprise_cash_bridges", []))):
        raise ValueError("Money/treasury invariants not certified by raw report.")
    for field in ("opening_public_provisions", "closing_public_provisions"):
        stock = report.get(field)
        if not isinstance(stock, dict) or any(
                type(q) is not int or q < 0 for q in stock.values()) or sum(stock.values()) != 0:
            raise ValueError(f"Unexpected free-food provision in {field}.")
    rows = report.get("daily")
    if not isinstance(rows, list) or len(rows) != days:
        raise ValueError("Missing or incomplete day-by-day observations.")
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.get("day") != number:
            raise ValueError("Noncontiguous day sequence.")
        _integer(row.get("observed_residents"), "observed residents", POPULATION, POPULATION)
        _integer(row.get("need_updates"), "daily_hunger_checkpoint_updated_residents", 0, POPULATION)
        for title, key in DAY_FIELDS.items():
            max_value = POPULATION if key in ("severe_hunger_residents_12", "paid_eaters_12") else None
            _integer(row.get(key), title, 0, max_value)
        access = row.get("household_access")
        if not isinstance(access, dict):
            raise ValueError("Missing market-time household-access observation.")
        market_residents = _integer(access.get("residents"), "market-time residents", 0, POPULATION)
        _integer(access.get("severe_hunger"), "market severe hunger", 0, market_residents)
    observed = report.get("household_access_summary", {})
    if observed.get("person_days_severe_hunger") != sum(
            d["household_access"]["severe_hunger"] for d in rows):
        raise ValueError("Market-time hunger total does not reconcile.")
    if report.get("physiology_supply_chain", {}).get("completed_production_orders") != sum(
            d["work_completed"] for d in rows):
        raise ValueError("Completed work receipt count does not reconcile.")
    return rows


def _window(rows: list[dict]) -> dict:
    data = {title: sum(row[key] for row in rows) for title, key in DAY_FIELDS.items()}
    data["market_snapshot_hunger_at_least_0_75"] = sum(
        row["household_access"]["severe_hunger"] for row in rows)
    data["market_observed_resident_days"] = sum(
        row["household_access"]["residents"] for row in rows)
    data["resident_days"] = POPULATION * len(rows)
    data["daily_hunger_checkpoint_updates"] = sum(row["need_updates"] for row in rows)
    data["daily_hunger_checkpoint_expected_for_all12"] = POPULATION * len(rows)
    data["daily_hunger_checkpoint_only_partial"] = (
        data["daily_hunger_checkpoint_updates"]
        < data["daily_hunger_checkpoint_expected_for_all12"])
    data["all_resident_elapsed_physiology_verified"] = False
    data["severe_hunger_day_end_percent"] = round(
        100 * data["day_end_severe_hunger_over_0_9"] / data["resident_days"], 2)
    data["work_active_days"] = sum(row["work_completed"] > 0 for row in rows)
    data["food_eaten_active_days"] = sum(row["flour_eaten"] > 0 for row in rows)
    data["last_day_with_work"] = next(
        (row["day"] for row in reversed(rows) if row["work_completed"] > 0), None)
    data["last_day_with_eaten_food"] = next(
        (row["day"] for row in reversed(rows) if row["flour_eaten"] > 0), None)
    return data


def summarize_horizons(root: Path, *, seed: int, source_sha: str,
                       checkout_sha: str = "") -> dict:
    worlds: dict[int, dict[str, dict]] = {}
    raw: dict[int, dict[str, list[dict]]] = {}
    for days in HORIZONS:
        pair = _json(root / str(days) / "physiology-supply-comparison.json")
        if pair.get("days") != days or pair.get("seed") != seed:
            raise ValueError(f"Incorrect matched experiment metadata for {days} days.")
        worlds[days] = {}
        raw[days] = {}
        for arm in ARMS:
            rel = pair.get(arm, {}).get("raw_report")
            if rel != f"{arm}/renewable-report.json":
                raise ValueError(f"Unexpected raw artifact path for {days}/{arm}.")
            report = _json(root / str(days) / rel)
            rows = _check_report(report, days=days, seed=seed)
            raw[days][arm] = rows
            worlds[days][arm] = {
                "horizon_days": days,
                "initial_fatigue": arm == "fatigued",
                "raw_report": f"{days}/{rel}",
                "all_days": _window(rows),
                "first_30_days": _window(rows[:30]),
                "last_10_days": _window(rows[-10:]),
                "last_30_days": _window(rows[-30:]),
                "reported_virtual_days_elapsed": report.get("virtual_days_elapsed"),
                "clock_certified_30day_rc3": False,
            }
    prefixes = {}
    for arm in ARMS:
        differences = [day for day in range(1, 31)
                       if any(raw[30][arm][day - 1][key] != raw[90][arm][day - 1][key]
                              for key in DAY_FIELDS.values())
                       or raw[30][arm][day - 1]["household_access"]["severe_hunger"]
                       != raw[90][arm][day - 1]["household_access"]["severe_hunger"]]
        prefixes[arm] = {
            "first_30_day_observed_metrics_identical": not differences,
            "divergent_day_numbers": differences,
            "caveat": "Different configured horizon may influence behavior; no causal claim.",
        }
    return {
        "schema": "ace.hunger_30_90_observer.v1",
        "source_sha": source_sha,
        "executed_checkout_sha": checkout_sha,
        "seed": seed,
        "runner": "existing deterministic renewable physiology-supply study",
        "mode": "pre-integration_legacy_renewable_not_RC3_or_B",
        "source_and_policy_matched_between_horizons": True,
        "resident_count": POPULATION,
        "horizons_days": list(HORIZONS),
        "arms": {str(k): v for k, v in worlds.items()},
        "first_30_day_prefix_check": prefixes,
        "limitations": [
            "This runner is not the frozen 30-day RC3 12x30 day-evidence protocol.",
            "This runner is not the unmerged Core #212 opt-in B livelihood dispatcher.",
            "Day-end hunger >0.9 covers all 12; market-time hunger >=0.75 covers only active household requests, often 6, and has its own denominator.",
            "A 90-day horizon is not a separate treatment; compare windows, not raw totals.",
            "Legacy renewable daily checkpoints are not a certified RC3 all-12 persisted midnight day audit.",
            "The legacy needs checkpoint only advances demand-notice buyers when study_food_invites is absent: this run updates 6 of 12 residents per scheduled day; other actors may receive partial action-time updates, not proven full-day time.",
            "Observed 12-body day-end hunger shares are STORED-SNAPSHOT COUNTS, not certified full-population severe-hunger exposure. Low values may reflect uncharged inactive residents rather than feeding.",
            "The nominal 30/90 scheduled days have no certified all-resident 30x/90x 86400-second physical-time ledger in these artifacts. Do not infer physiological survival.",
            "One seed and two initial-fatigue arms do not establish population causality.",
            "Accepted jobs/offer invitations are not actual paid/eaten food; use completed receipts.",
        ],
    }


def format_table(data: dict) -> str:
    cells = [
        "| Дней | Старт | Голод >0.9 (сохранённые тела) | Доля снимков* | Нужды checkpoint | Рыночный голод >=0.75 |"
        " Куплено | Съедено | Работа | Съедено за 10 дн. | Работа за 10 дн. |",
        "|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for horizon in HORIZONS:
        for arm in ARMS:
            pair = data["arms"][str(horizon)][arm]
            total, last = pair["all_days"], pair["last_10_days"]
            cells.append(
                f"| {horizon} | {arm} | {total['day_end_severe_hunger_over_0_9']} /"
                f" {total['resident_days']} | {total['severe_hunger_day_end_percent']}% |"
                f" {total['daily_hunger_checkpoint_updates']}/{total['daily_hunger_checkpoint_expected_for_all12']} |"
                f" {total['market_snapshot_hunger_at_least_0_75']} |"
                f" {total['paid_purchase_orders']} |"
                f" {total['actual_flour_eaten_portions']} |"
                f" {total['completed_work_orders']} |"
                f" {last['actual_flour_eaten_portions']} |"
                f" {last['completed_work_orders']} |"
            )
    cells.extend([
        "",
        "* НЕ полная оценка физиологического голода: только сохранённые 12-body снимки.",
        "В legacy-режиме ежедневное начисление потребностей охватывает только участников спроса (6 из 12);",
        "другие действия могут частично продвигать тела, но полное 24h/человек/день не удостоверено.",
        "Следовательно, 45.56% и 48.52% НЕЛЬЗЯ интерпретировать как физиологическое выживание.",
        "Не RC3 и не интеграция Core B; источник проверки: Issue #217.",
    ])
    return "\n".join(cells)


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline, read-only 30/90 day hunger summary.")
    parser.add_argument("root", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--checkout-sha", default="")
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    result = summarize_horizons(
        a.root, seed=a.seed, source_sha=a.source_sha, checkout_sha=a.checkout_sha)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False),
                        encoding="utf-8")
    print(format_table(result))
    print("Проверка начальных 30 дней:", result["first_30_day_prefix_check"])
    print("Ограничение: это legacy renewable, НЕ новый Core B и НЕ RC3.")


if __name__ == "__main__":
    main()
