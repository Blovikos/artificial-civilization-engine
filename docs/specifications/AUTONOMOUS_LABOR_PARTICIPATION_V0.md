# Autonomous Labor Participation v0

> **Implementation note:** This document describes the initial autonomous labor layer. Work is now also executed through the authoritative simulation action pipeline, with recurring shifts, attendance, breaks, bounded overtime, and atomic payroll/time progression. For current behavior and limitations, see [Labor Time, Shifts & Attendance v0](LABOR_TIME_SHIFTS_ATTENDANCE_V0.md).

## Purpose

Connect the existing job, application, contract, work-record, and payroll primitives to replaceable inhabitant decision providers. Inhabitants can independently consider locally discoverable vacancies, apply, evaluate present applicants as employers, decide whether to work, and leave a contract.

## Worker cognition

Each worker request contains only the actor's own:
- identity and current location;
- skills and traits;
- active goals and relationships;
- bounded recent personal memories;
- active contracts and pending applications;
- open job postings at the actor's current location.

The provider may choose to apply to one locally discoverable posting, work under one active contract, quit one active contract, or take no action. A proposed job must be present in the request; a proposed contract must belong to the actor and be active. The employment service remains authoritative.

## Employer cognition

Employer requests contain the employer's own traits, goals, relationships, and bounded memories, plus open vacancies posted by that employer at the current location. Candidate records contain only public application data: applicant identity/name, declared skills, and application. Only applicants physically present at the workplace are exposed to the employer decision provider.

The employer may accept, decline, defer, or do nothing. Hiring still passes through skill, wallet, location, position-capacity, and contract validation in EmploymentEngine.

## Scheduling and persistence

- The scheduler is optional and can be attached to WorldSimulationScheduler.
- Per-character check cooldowns are stored in SQLite and survive scheduler restart.
- Worker and employer choices are separate provider calls.
- Invalid or stale choices do not mutate employment state.
- Applications, hiring, termination, work records, wage transfers, and ledger entries use the existing employment service and its transactional validation.

## Current limitations

- Job discovery is limited to open postings at the inhabitant's current location. There is no physical noticeboard perception, remote job search, or travel-to-interview behavior.
- Applicants and employers must still be co-located for the existing application/hiring service.
- Skills are scenario-provided; this stage does not teach or infer qualifications.
- Work sessions and payroll are recorded through EmploymentEngine.record_work, but this v0 does not advance the shared simulation clock or physiological state for the work duration. It is not yet an interruptible shift or a work action in the authoritative action pipeline.
- A work record is a single bounded session (at most 24 hours); there are no shifts, attendance, overtime, leave, recurring schedules, taxes, benefits, labor law, or organizations.
- Employer decision providers see public skills and application information, not applicant private memories or cognition.
- The scheduler is sequential; it is not simultaneous multi-agent labor-market clearing.

## Non-goals

This stage does not introduce firms, collective bargaining, training institutions, unemployment benefits, or autonomous business creation.
