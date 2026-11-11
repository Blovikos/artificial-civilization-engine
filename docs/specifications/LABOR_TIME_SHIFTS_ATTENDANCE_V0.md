# Labor Time, Shifts & Attendance v0

## Scope

This stage connects autonomous work choices to the authoritative simulation action pipeline and adds recurring weekly schedules, shift attendance, unpaid breaks, bounded overtime, and payroll accounting.

## Work as a world action

A worker proposes a normal work action with a contract, duration, intensity, and (for scheduled contracts) an active shift ID. The simulation engine validates the proposal, advances virtual time by the actual work duration, and advances the worker and every other inhabitant through the existing physiology, biological age, physical adaptation, and snapshot pipeline.

The same SQLite transaction commits:
- world and character snapshots;
- action result and action/event history;
- work record and contract accrued time;
- employer debit and worker credit;
- balanced ledger entries and wage event;
- shift worked/overtime totals, when applicable.

Payroll insufficiency or a stale contract/shift rejects the work proposal before the normal step commit. The authoritative transaction repeats validations under its write transaction. A replayed action ID cannot duplicate work or payroll.

## Recurring schedules and shift instances

A job posting may include a WorkSchedule:
- weekdays use Monday=0 through Sunday=6;
- local simulation-clock start time in seconds after midnight;
- paid work duration;
- unpaid break allowance;
- minimum qualifying break and maximum continuous work duration;
- overtime limit;
- attendance grace period.

On world labor cycles, ShiftEngine materializes a rolling rota of individual WorkShift records. A worker present at the workplace during the start/grace window is clocked in automatically. A worker who remains absent beyond the grace period receives a missed shift. Active shifts are completed after the allowed overtime window. Shift creation and status changes are persistent and event-audited.

A scheduled contract cannot record work without an active matching shift. Unscheduled contracts retain the previous explicit work-session behavior.

## Breaks and overtime

A work_break action consumes virtual time and normal physiological/biological progression but is unpaid. Break allowance is bounded by the schedule. A break at least as long as minimum_break_seconds resets the continuous-work counter. Work beyond max_continuous_work_seconds is rejected until a qualifying break is taken.

Work may continue after the scheduled shift end only until overtime_ends_at. Overtime seconds are tracked separately on the shift. Overtime is currently paid at the contract's base hourly rate; premium multipliers, legal limits, and jurisdiction-specific rules are deferred.

## Physical effects

Work naturally advances hunger, thirst, energy, age, and other time-based systems. Work intensity adds coarse occupational fatigue and energy cost. Labor fatigue is deliberately separate from exercise training stimulus: occupational work does not automatically grant strength/endurance training adaptation. The model coefficients are experimental simulation parameters, not validated physiology.

## Autonomous decisions

The autonomous labor provider receives the worker's active and upcoming shifts in addition to their own goals, skills, relationships, memories, applications, and contracts. It can choose to work, take a break, apply, quit, or do nothing. The provider does not decide payroll amounts or bypass contract/shift validation.

## Current limitations

- Schedules are weekly recurring templates; there is no holiday calendar, rotating roster, on-call work, timezone database, daylight-saving transition policy, or employer organization.
- Attendance is currently auto-clocked when a worker is physically at the workplace during the grace window. There is no separate clock-in/clock-out deliberation, biometric attendance, supervisor approval, or location spoofing model.
- Breaks are explicit unpaid actions; the system does not force a break automatically. The continuous-work rule rejects further work until a qualifying break is taken.
- Overtime is bounded and tracked but has no premium multiplier.
- Payroll is transferred after each work action, not in a periodic payroll cycle. Taxes, benefits, leave, labor law, collective bargaining, and disputes are not implemented.
- Overlapping contracts and conflicting shifts for the same worker are not proactively prohibited. A worker still cannot execute two work actions at the same simulation time, but schedule conflicts are not negotiated or automatically resolved.
- The world scheduler remains sequential. It does not resolve simultaneous staffing competition or concurrent shifts through a global labor-market clearing algorithm.
- Work intensity and fatigue are coarse experimental abstractions; no task-specific injury, ergonomic, skill-learning, or productivity model exists yet.
