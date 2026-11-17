"""Atomic opt-in overlapping sleep must preserve choice, time, state and replay."""
from datetime import timedelta

import pytest

from app.experiments.overlapping_sleep_study import compare_overlapping_sleep
from app.experiments.renewable_economy import renewable_trial
from app.simulation.daily_personal_recovery import DailyPersonalRecovery
from test_enterprise_operations import scenario


def _fatigued(tmp_path):
    data = scenario(tmp_path)
    store,world,*_ = data
    for cid in ("seller","customer"):
        actor=store.load_character(cid)
        actor.body.energy=.25
        actor.body.hunger=.1
        store.save_character(actor)
    return data


def test_sleepers_share_exactly_one_real_interval_and_bystanders_age(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    start_bystander=store.load_character("buyer")
    result=DailyPersonalRecovery(store).run_day(
        world,0,["seller","customer"],overlap_sleep=True
    )
    assert result.slept==2
    assert world.simulation_time==now+timedelta(hours=8)
    assert store.load_world(world.world_id).simulation_time==world.simulation_time
    assert world.simulation_tick==1
    assert store.load_character("seller").body.energy == pytest.approx(.89)
    assert store.load_character("customer").body.energy == pytest.approx(.89)
    bystander=store.load_character("buyer")
    assert bystander.body.age_days-start_bystander.body.age_days==pytest.approx(8/24)
    assert bystander.body.energy==pytest.approx(.84)
    assert bystander.body.hunger==pytest.approx(.24)
    assert len(store.list_memories("seller")) == 1
    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) n FROM overlapping_sleep_batches").fetchone()["n"]==1
        assert conn.execute("SELECT COUNT(*) n FROM action_results").fetchone()["n"]==2
    first=store.load_character("seller").model_dump_json()
    assert DailyPersonalRecovery(store).run_day(
        world,0,["customer","seller"],overlap_sleep=True
    ).slept==2
    assert world.simulation_time==now+timedelta(hours=8)
    assert store.load_character("seller").model_dump_json()==first
    with pytest.raises(ValueError,match="invited"):
        DailyPersonalRecovery(store).run_day(world,0,["seller"],overlap_sleep=True)


def test_concurrent_sleep_rollback_on_second_action_ledger_failure(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    recovery=DailyPersonalRecovery(store)
    before=store.load_character("customer").model_dump_json()
    with store._connect() as conn:
        conn.execute("""CREATE TRIGGER abort_second_sleep BEFORE INSERT ON action_results
            WHEN (SELECT COUNT(*) FROM action_results)=1 BEGIN
            SELECT RAISE(ABORT,'second sleep failed'); END""")
    with pytest.raises(Exception,match="second sleep failed"):
        recovery.run_day(world,0,["seller","customer"],overlap_sleep=True)
    assert world.simulation_time==now
    assert store.load_world(world.world_id).simulation_time==now
    assert store.load_character("customer").model_dump_json()==before
    with store._connect() as conn:
        for table in ("action_results","overlapping_sleep_batches","daily_recovery_decisions"):
            assert conn.execute(f"SELECT COUNT(*) n FROM {table}").fetchone()["n"]==0
        conn.execute("DROP TRIGGER abort_second_sleep")
    assert recovery.run_day(world,0,["seller","customer"],overlap_sleep=True).slept==2


def test_concurrent_sleep_conflicts_with_prior_serial_care(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    recovery=DailyPersonalRecovery(store)
    assert recovery.run_day(world,0,["seller"]).slept==1
    after=store.load_world(world.world_id).simulation_time
    with pytest.raises(ValueError,match="already|conflict|stale"):
        recovery.run_day(world,0,["seller","customer"],overlap_sleep=True)
    assert store.load_world(world.world_id).simulation_time==after


def test_reject_invalid_public_food_fallback_without_partial_commit(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    from app.simulation.daily_personal_recovery import RecoveryChoice
    class Eats:
        def decide(self,request):
            return RecoveryChoice(action="eat",object_id="anything")
    with pytest.raises(ValueError,match="food"):
        DailyPersonalRecovery(store,provider=Eats()).run_day(
            world,0,["seller","customer"],overlap_sleep=True
        )
    assert store.load_world(world.world_id).simulation_time==now


def test_real_two_day_economy_preserves_audits_with_overlapping_sleep(tmp_path):
    report=renewable_trial(
        output=tmp_path/"world",days=2,seed=77,adaptive=True,
        regeneration_per_day=1,initial_fatigue=True,
        individual_work_and_harvest=True,individual_households=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True,firm_cash_discipline=True,
        opening_flour_per_mill=6,opening_wallet_minor=95,
        adaptive_flour_price_minor=25,prework_flour_listing=True,
        keep_afternoon_flour_listing=True,overlapping_sleep=True,
        care_clock_audit=True,
    )
    assert report["money_conserved"]
    assert all(b["reconciles"] for b in report["enterprise_cash_bridges"])
    assert report["overlapping_sleep"]
    for row in report["daily"]:
        clock=row["care_clock"]
        assert clock["worker_exposure_seconds"]==clock["elapsed_care_seconds"]*3
        assert clock["elapsed_care_seconds"]==sum(clock["elapsed_by_stage_seconds"].values())


def test_invalid_options_fail_before_creating_world(tmp_path):
    for name,flags in (
        ("solo",{"overlapping_sleep":True}),
        ("boolean",{"overlapping_sleep":1}),
        ("public",{"overlapping_sleep":True,"community_meals_per_location":1}),
    ):
        path=tmp_path/name
        with pytest.raises(ValueError):
            renewable_trial(output=path,**flags)
        assert not path.exists()
    with pytest.raises(ValueError):
        compare_overlapping_sleep(output=tmp_path/"bad",seeds=(77,77))



def test_empty_sleep_cohort_never_advances_time_or_fabricates_rest(tmp_path):
    data=scenario(tmp_path)
    store,world,now,*_=data
    recovery=DailyPersonalRecovery(store)
    result=recovery.run_day(world,0,["seller","customer"],overlap_sleep=True)
    assert result.slept==0
    assert result.declined==2
    assert world.simulation_time==now
    assert store.load_world(world.world_id).simulation_tick==0
    assert recovery.run_day(world,0,["seller","customer"],overlap_sleep=True)==result
    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) n FROM action_results").fetchone()["n"]==0
        assert conn.execute("SELECT COUNT(*) n FROM daily_recovery_decisions").fetchone()["n"]==2


def test_stale_bystander_snapshot_aborts_without_half_sleep(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    from app.simulation.daily_personal_recovery import RecoveryChoice
    class AltersBystander:
        def decide(self,request):
            resident=store.load_character("buyer")
            resident.body.hunger=.3
            store.save_character(resident)
            return RecoveryChoice(action="sleep")
    with pytest.raises(ValueError,match="Resident changed"):
        DailyPersonalRecovery(store,provider=AltersBystander()).run_day(
            world,0,["seller","customer"],overlap_sleep=True
        )
    assert store.load_world(world.world_id).simulation_time==now
    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) n FROM overlapping_sleep_batches").fetchone()["n"]==0
        assert conn.execute("SELECT COUNT(*) n FROM action_results").fetchone()["n"]==0


def test_single_sleep_has_same_physical_effects_as_authoritative_serial_sleep(tmp_path):
    a=tmp_path/"a"
    b=tmp_path/"b"
    a.mkdir()
    b.mkdir()
    store_a,world_a,now,*_= _fatigued(a)
    store_b,world_b,_,*_= _fatigued(b)
    assert DailyPersonalRecovery(store_a).run_day(
        world_a,0,["seller"],overlap_sleep=True
    ).slept==1
    assert DailyPersonalRecovery(store_b).run_day(
        world_b,0,["seller"]
    ).slept==1
    assert world_a.simulation_time==world_b.simulation_time
    for cid in ("seller","buyer","customer","intruder"):
        aa=store_a.load_character(cid).body
        bb=store_b.load_character(cid).body
        assert aa.energy==pytest.approx(bb.energy)
        assert aa.hunger==pytest.approx(bb.hunger)
        assert aa.thirst==pytest.approx(bb.thirst)
        assert aa.age_days==pytest.approx(bb.age_days)



def test_crash_after_sleep_commit_reconciles_stale_caller_clock(tmp_path):
    data=_fatigued(tmp_path)
    store,world,now,*_=data
    stale=world.model_copy(deep=True)
    recovery=DailyPersonalRecovery(store)
    assert recovery.run_day(world,0,["customer","seller"],overlap_sleep=True).slept==2
    authoritative=store.load_world(world.world_id)
    assert stale.simulation_time==now
    assert recovery.run_day(stale,0,["seller","customer"],overlap_sleep=True).slept==2
    assert stale.simulation_time==authoritative.simulation_time
    assert stale.simulation_tick==authoritative.simulation_tick
    assert stale.simulation_time==now+timedelta(hours=8)
    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) n FROM action_results").fetchone()["n"]==2
