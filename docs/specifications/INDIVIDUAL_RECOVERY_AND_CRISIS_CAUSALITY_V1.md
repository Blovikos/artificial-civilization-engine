# Individual Fatigue, Voluntary Rest and Crisis Economics v1

## Individual knowledge and authority
A replaceable recovery policy sees only the acting character's own health, hunger, energy, location and day. It chooses `sleep` or `no_action`; no global accounting, other people's cognition or wallets enter the request. A chosen sleep becomes an ordinary `ActionProposal` processed by `SimulationEngine.step`, which consumes real world time, increases the actor's energy under the configured sleep effect, advances time-based physiology for everyone in the same world, and durably commits observations, memory and outcomes. A declined rest neither advances time nor creates energy. No explicit grant of nutrition, wages or merchandise occurs.

## Serial world-time semantics
The opt-in renewable experiment configures a two-hour (7200 s) rest action with 0.25 normalized energy recovery. It chooses recovery before source harvesting and labor opportunities; managers and workers can refuse according to their own current energy. This is a **sequential** world-time action, not concurrent sleeping. Other residents age/consume energy over the sleep interval, and repeated sleep decisions consume additional time. The experiment schedules the next day only when its world clock is earlier than that virtual date; no time is rewound. This intentionally does not solve concurrent activities or automatic sleep scheduling.

A deterministic per-world/character/day action ID is checked against the authoritative `action_results` ledger; recovery cannot be replayed after a crash between action completion and auxiliary decision checkpoint. The auxiliary journal stores refusals and observations. The simulation engine remains the authority for actual physical effects. Failed actions remain failed, not reclassified as successful rest.

## Experiment and failure boundaries
The same renewable economy now supports `--individual-recovery` in conjunction with `--individual-work-and-harvest`. It retains real job contracts, authorized work, paid household offers, finite natural source extraction, enforced attendance when chosen, daily commodity conservation and balanced money. Telemetry includes accepted sleep actions and refusals; experimental outcomes can deteriorate because resting consumes simulation time and increases hunger. Managers still lack a general personal income source or automatic food; this scenario must **not** claim that self-care alone establishes sustainable society.

## GUI later
A future ACE GUI should be a **read-only event/snapshot observability client first**, with a world map, person timelines, body states, employment/discipline, financial/material conservation charts and replayable experiment runs. Command/action UI should follow only after authority, permissions, actor-specific information visibility and provider-agnostic APIs stabilize. Do not couple simulation semantics to rendering or an LLM vendor.

Verify Python 3.11 and 3.12 CI, with the unchanged baseline experiments plus at least one 30-day recovery scenario, before promotion.

## Physiological time accounting

The existing daily household hunger checkpoint now accepts an explicit integer `already_elapsed_seconds` in [0,86400]. When a physical actor step has already advanced everybody's hunger for part of the day, the checkpoint applies only `(86400 - already_elapsed_seconds)/3600` further hours of hunger to enrolled buyers. The rest experiment measures the world-time delta across approved sleep actions and passes that interval to the needs service. The legacy scenario passes zero and retains the prior behavior; daily checkpoints remain idempotent. Other work actions can advance a smaller additional interval after this checkpoint; complete unified day accounting across every action remains an open architecture task.
