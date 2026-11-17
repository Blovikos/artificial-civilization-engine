"""Observer-only attributed shared-clock exposure during actual private care.

No global report is supplied to a resident or proposal provider. All body
changes and time are committed by the normal SimulationEngine.step or
its narrowly authorized atomic overlapping-sleep batch; this instrument
only measures snapshots before and after genuine committed actions.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

_STAGES = frozenset(("recovery", "public_postmeal_rest",
                     "morning_paid_meal", "paid_postmeal_rest",
                     "afternoon_paid_meal"))


def rotated_care_order(actors: list[str], day: int) -> list[str]:
    """Rotate opportunities, never add/remove actors or dictate their choice."""
    if type(day) is not int or day < 0 or len(actors) != len(set(actors)):
        raise ValueError("A valid day and unique care participants are required.")
    if not actors:
        return []
    ordered = sorted(actors)
    index = day % len(ordered)
    return ordered[index:] + ordered[:index]


def ready_for_work(state: tuple[float, float]) -> bool:
    energy, hunger = state
    return energy >= 0.2 and hunger <= 0.9


class CareClockAudit:
    """In-memory per-day counts of how real care time affects observed workers."""

    def __init__(self, store, world_id: str, worker_ids: set[str]):
        if not world_id or not worker_ids or any(not isinstance(x, str) or not x for x in worker_ids):
            raise ValueError("Care observer requires world and known worker IDs.")
        self.store = store
        self.world_id = world_id
        self._workers = frozenset(worker_ids)
        self._seen: set[str] = set()
        self.by_stage_seconds = Counter()
        self.by_stage_steps = Counter()
        self.by_stage_accepted = Counter()
        self.crossings = Counter()
        self.worker_exposure_seconds = 0
        self.bystander_exposure_seconds = 0
        self.elapsed_seconds = 0

    def snapshot(self) -> dict[str, tuple[float, float]]:
        """Transient worker-private state; must never be added to reports."""
        states: dict[str, tuple[float, float]] = {}
        for worker_id in sorted(self._workers):
            character = self.store.load_character(worker_id)
            if character is None or character.world_id != self.world_id:
                raise ValueError("Observed worker does not belong to this world.")
            states[worker_id] = (character.body.energy, character.body.hunger)
        return states

    @staticmethod
    def count_ready(snapshot: dict[str, tuple[float, float]]) -> int:
        return sum(ready_for_work(state) for state in snapshot.values())

    def record(self, *, action_id: str, stage: str, actor_id: str,
               started_at: datetime, completed_at: datetime,
               before: dict[str, tuple[float, float]], accepted: bool) -> None:
        """Called only AFTER authority settles a real action and elapsed time."""
        if (not isinstance(action_id, str) or not action_id
                or stage not in _STAGES or not actor_id
                or type(accepted) is not bool
                or set(before) != self._workers):
            raise ValueError("Invalid shared-clock interval metadata.")
        elapsed = (completed_at - started_at).total_seconds()
        if elapsed < 0 or not elapsed.is_integer():
            raise ValueError("Committed care interval must have whole nonnegative seconds.")
        if action_id in self._seen:
            return
        after = self.snapshot()
        self._seen.add(action_id)
        seconds = int(elapsed)
        self.elapsed_seconds += seconds
        self.by_stage_seconds[stage] += seconds
        self.by_stage_steps[stage] += 1
        self.by_stage_accepted[stage] += int(accepted)
        self.worker_exposure_seconds += seconds * len(self._workers)
        self.bystander_exposure_seconds += seconds * (
            len(self._workers) - int(actor_id in self._workers)
        )
        for worker_id in self._workers:
            was_ready = ready_for_work(before[worker_id])
            now_ready = ready_for_work(after[worker_id])
            suffix = "own" if actor_id == worker_id else "bystander"
            if was_ready and not now_ready:
                self.crossings["lost_readiness_" + suffix] += 1
                if before[worker_id][0] >= 0.2 and after[worker_id][0] < 0.2:
                    self.crossings["crossed_energy_gate_" + suffix] += 1
                if before[worker_id][1] <= 0.9 and after[worker_id][1] > 0.9:
                    self.crossings["crossed_hunger_gate_" + suffix] += 1
            elif not was_ready and now_ready:
                self.crossings["regained_readiness_" + suffix] += 1

    def record_overlap(self, *, batch_id: str, actors: set[str],
                       started_at: datetime, completed_at: datetime,
                       before: dict[str,tuple[float,float]]) -> None:
        """One genuine committed interval for N simultaneous personal sleeps."""
        if (not batch_id or not actors or set(before) != self._workers
                or any(not isinstance(a,str) or not a for a in actors)):
            raise ValueError("Overlapping recovery observation is invalid.")
        elapsed=(completed_at-started_at).total_seconds()
        if elapsed <= 0 or not elapsed.is_integer():
            raise ValueError("Overlapping sleep must advance one real positive interval.")
        if batch_id in self._seen:
            return
        after=self.snapshot()
        self._seen.add(batch_id)
        seconds=int(elapsed)
        self.elapsed_seconds+=seconds
        self.by_stage_seconds["recovery"]+=seconds
        self.by_stage_steps["recovery"]+=len(actors)
        self.by_stage_accepted["recovery"]+=len(actors)
        self.worker_exposure_seconds+=seconds*len(self._workers)
        self.bystander_exposure_seconds+=seconds*(len(self._workers)-len(actors & self._workers))
        for cid in self._workers:
            previous=before[cid]
            current=after[cid]
            was_ready=ready_for_work(previous)
            now_ready=ready_for_work(current)
            suffix="own" if cid in actors else "bystander"
            if was_ready and not now_ready:
                self.crossings["lost_readiness_"+suffix]+=1
                if previous[0]>=0.2 and current[0]<0.2:
                    self.crossings["crossed_energy_gate_"+suffix]+=1
                if previous[1]<=0.9 and current[1]>0.9:
                    self.crossings["crossed_hunger_gate_"+suffix]+=1
            elif not was_ready and now_ready:
                self.crossings["regained_readiness_"+suffix]+=1

    def summary(self, *, ready_at_start: int, ready_after_recovery: int,
                ready_before_work: int) -> dict:
        workers = len(self._workers)
        if any(type(n) is not int or not 0 <= n <= workers for n in
               (ready_at_start, ready_after_recovery, ready_before_work)):
            raise ValueError("Real worker readiness counts must be bounded.")
        if sum(self.by_stage_seconds.values()) != self.elapsed_seconds:
            raise AssertionError("Shared action seconds do not reconcile.")
        if self.worker_exposure_seconds != self.elapsed_seconds * workers:
            raise AssertionError("One world interval must apply to every worker.")
        return {
            "workers_observed": workers,
            "ready_at_care_start": ready_at_start,
            "ready_after_recovery": ready_after_recovery,
            "ready_before_work": ready_before_work,
            "real_care_actions_attempted": sum(self.by_stage_steps.values()),
            "real_care_actions_accepted": sum(self.by_stage_accepted.values()),
            "elapsed_care_seconds": self.elapsed_seconds,
            "worker_exposure_seconds": self.worker_exposure_seconds,
            "bystander_exposure_seconds": self.bystander_exposure_seconds,
            "elapsed_by_stage_seconds": dict(sorted(self.by_stage_seconds.items())),
            "attempts_by_stage": dict(sorted(self.by_stage_steps.items())),
            "accepted_by_stage": dict(sorted(self.by_stage_accepted.items())),
            "readiness_transitions": dict(sorted(self.crossings.items())),
        }


def summarize_care_clock(days: list[dict]) -> dict:
    """Aggregate attributable care intervals but not unrelated day-tick needs."""
    if not days or any(day["day"] != i for i, day in enumerate(days, 1)):
        raise ValueError("Care observations need continuous actual world days.")

    def summarize(rows):
        totals = Counter()
        seconds = Counter()
        crossings = Counter()
        for day in rows:
            snapshot = day["care_clock"]
            if snapshot is None:
                raise AssertionError("Missing care clock observation.")
            if (snapshot["elapsed_care_seconds"] != sum(snapshot["elapsed_by_stage_seconds"].values())
                    or snapshot["worker_exposure_seconds"] !=
                    snapshot["elapsed_care_seconds"] * snapshot["workers_observed"]):
                raise AssertionError("Care action duration and worker exposure differ.")
            for key in ("workers_observed", "ready_at_care_start",
                        "ready_after_recovery", "ready_before_work",
                        "real_care_actions_attempted", "real_care_actions_accepted",
                        "elapsed_care_seconds", "worker_exposure_seconds",
                        "bystander_exposure_seconds"):
                totals[key] += snapshot[key]
            seconds.update(snapshot["elapsed_by_stage_seconds"])
            crossings.update(snapshot["readiness_transitions"])
            for key in ("work_completed", "paid_orders", "flour_eaten",
                        "personal_sleep_actions", "paid_afternoon_meals"):
                totals[key] += day[key]
        return {
            **dict(totals),
            "elapsed_by_stage_seconds": dict(sorted(seconds.items())),
            "readiness_transitions": dict(sorted(crossings.items())),
        }

    return {
        "overall": summarize(days),
        "last_ten_days": summarize(days[-10:]),
        "limitations": [
            "Measured intervals are real committed steps or narrow atomic sleep batches, never hypothetical time compression.",
            "Bystander transitions are temporally attributed to that action interval, not proof of sole causation.",
            "Needs advanced by a separate daily checkpoint, work and unstaged actions are outside care intervals.",
            "Worker snapshots are transient observer inputs and never enter a resident or provider context.",
            "Only explicitly selected overlapping-sleep cohorts share an interval; rotation remains fully serial.",
        ],
    }
