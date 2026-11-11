"""Offline 30-day economics: wage flows, food trade and finite inputs."""
import json

import pytest
from app.experiments.renewable_economy import renewable_trial


def test_30_day_reproducible_renewable_economy(tmp_path):
    result=renewable_trial(output=tmp_path/"trial",seed=77,days=30)
    assert len(result["daily"])==30
    assert result["money_conserved"]
    assert result["funding_during_run_minor"]==0
    assert sum(d["work_completed"] for d in result["daily"])>0
    assert sum(d["paid_orders"] for d in result["daily"])>0
    assert sum(d["harvested"] for d in result["daily"])==30*3*2
    assert all(r["closing_quantity"]<=r["capacity"] for r in result["sources"])
    assert all(r["opening_quantity"]==2 for r in result["sources"])
    assert all(r["days_advanced"]==30 for r in result["sources"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert json.loads((tmp_path/"trial"/"renewable-report.json").read_text())==result
    with pytest.raises(FileExistsError):
        renewable_trial(output=tmp_path/"trial",seed=77,days=30)
