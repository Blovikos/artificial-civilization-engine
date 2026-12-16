"""Check exact-source B reports from independent D30 and D90 SQLite files."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, days, sha, arm, initial, lean):
    access = json.loads((path / "access.json").read_text())
    economy = json.loads((path / "economy.json").read_text())
    digest = economy.pop("report_sha256")
    require(digest == access["report_sha256"] == sha256(json.dumps(
        economy, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
        "Bad report digest")
    s = access["summary"]
    require(s["days"] == days and s["sha"] == economy["provenance"]["source_sha_claimed"] == sha
            and s["arm"] == arm and s["initial"] == initial and s["lean_stock"] == lean
            and s["seed"] == 77 and s["fee"] == 100, "Wrong arm or source")
    require(len(access["utc_hunger"]) == len(economy["daily"]) == days
            and len(access["daily_mills"]) == len(access["mills"]) == 6
            and len(access["daily_residents"]) == 12, "Missing observations")
    for site, m in sorted(access["mills"].items()):
        # Stress at replacement cash outlay only. This is not a book valuation.
        replacement = 20 * m["stocks"].get("grain", 0) + 50 * m["stocks"].get("flour", 0)
        require(m["closing"] + replacement == m["opening"] + 300
                and m["minimum_day_end"] >= 400, f"Capital bridge failed at {site}")
    return access, economy


def main(sha, arm, initial, stock):
    a, e = read(Path("d30"), 30, sha, arm, initial, stock == "lean")
    b, f = read(Path("d90"), 90, sha, arm, initial, stock == "lean")
    require(e["daily"] == f["daily"][:30] and a["utc_hunger"] == b["utc_hunger"][:30],
            "Economy or hunger prefix differs")
    require(a["daily_residents"] == {k: v[:30] for k, v in b["daily_residents"].items()}
            and a["daily_mills"] == [v[:30] for v in b["daily_mills"]],
            "Wallet or treasury prefix differs")
    print("PREFIX_OK", sha, arm, initial, stock)
    for result in (a, b):
        print("MILLING_OK", json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
