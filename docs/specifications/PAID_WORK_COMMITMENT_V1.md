# Work plans informed by recent pay

ACE residents can optionally reconsider a savings-based work refusal using their own recent paid work. The policy reads committed work records. It requires two previous sessions on the same contract within three virtual days, each paying at least the amount offered for the current session. Each record must identify an actual payroll transaction. Work, its record, and wage settlement commit together in the existing transaction.

The baseline may refuse a shift when savings exceed six offered wages. When recent pay supports continuing the plan, the opt-in policy considers the shift with savings up to eight wages. These thresholds are experimental. Physiological and locality checks and the other baseline decisions still apply. The policy receives neither a forecast of future pay nor a view into the employer's treasury. Evidence from a different worker, contract, or world is outside its scope. Old evidence ages out.

The `--learn-paid-work` flag enables this policy in the renewable economy with individual work decisions. The ordinary work action remains responsible for validating location, time, attendance, payroll, and production. The report tracks proposals changed by past pay and how many commit.

Run `python -m app.experiments.paid_work_commitment_study --seed 77 --output paid-work-study` to compare against the existing policy in a stocked low-price economy with zero public meals. Actions compares both strategies for 30 days on seeds 77 and 88. A separate integration test uses committed payroll, reopens the store, verifies scope and expiry, then exercises the changed decision through regular work and production.
