"""Observer-only grouping of real local purchases and explicit buyer turns.

The schedule is scenario policy, not resident information or a purchase
instruction. This module does not inspect any private wallet, goal or memory.
"""
from __future__ import annotations

from collections import Counter


def afternoon_buyers(workplaces, order: str, *, include_managers: bool) -> list[str]:
    if order not in ("sorted", "workers-first") or type(include_managers) is not bool:
        raise ValueError("Unknown local purchase opportunity order.")
    workers = {job.worker_id for job in workplaces}
    managers = {job.manager_id for job in workplaces} if include_managers else set()
    if workers & managers:
        raise ValueError("One resident cannot be both manager and worker here.")
    if order == "workers-first":
        return sorted(workers) + sorted(managers)
    return sorted(workers | managers)


def summarize_purchase_roles(store, world_id: str, day: int, workplaces) -> dict[str, int]:
    """Count committed choice receipts by role, never publish resident IDs."""
    if not world_id or type(day) is not int or day < 0:
        raise ValueError("Valid world and local day required.")
    workers = {job.worker_id for job in workplaces}
    managers = {job.manager_id for job in workplaces}
    if workers & managers:
        raise ValueError("Role groups cannot overlap.")
    with store._connect() as conn:
        rows = conn.execute(
            """SELECT character_id FROM household_choice_outcomes
               WHERE world_id=? AND local_day=? AND status='bought'""",
            (world_id,day),
        ).fetchall()
    counts = Counter()
    for row in rows:
        cid=row["character_id"]
        counts["worker" if cid in workers else
               "manager" if cid in managers else "other"] += 1
    return {
        "worker":counts["worker"],
        "manager":counts["manager"],
        "other":counts["other"],
        "total":sum(counts.values()),
    }
