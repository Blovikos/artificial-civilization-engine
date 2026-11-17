"""QA #99: competing claims, employer authority, and private trace boundaries."""
from app.domain.models import PhysicalConditionState
from app.simulation.engine import SimulationEngine
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority
from test_timed_renewable_harvest import _case, _journal_counts, _proposal, _run


def test_competing_manager_claims_do_not_spend_same_finite_source_twice(tmp_path):
    store, world, people, orgs, seller, buyer, sfac, bfac, natural, source = _case(
        tmp_path, initial=3, renewal=0,
    )
    # Both competing managers are genuinely local and physiologically eligible.
    people[1].body.weight_kg = 70.0
    people[1].body.physical_condition = PhysicalConditionState(
        skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
        strength_capacity=0.5, endurance_capacity=0.5,
    )
    store.save_character(people[1])
    first = _run(
        store, world, people,
        _proposal(world, source, seller, sfac, action_id="qa-stock-first"),
    )
    assert first.result.accepted
    buyer_before = [(s.stack_id, s.quantity) for s in orgs.list_resources(buyer.organization_id)]
    second = _proposal(world, source, seller, sfac, action_id="qa-stock-second")
    second.actor_character_id = "buyer"
    second.parameters["organization_id"] = buyer.organization_id
    second.parameters["facility_id"] = bfac.facility_id
    blocked = SimulationEngine(
        store, timed_harvest_authority=TimedRenewableHarvestAuthority(),
    ).step(world, people[1], second, world_characters=people)
    assert not blocked.result.accepted
    assert blocked.result.failure_code == "harvest_preflight_rejected"
    assert natural.get_source(source.source_id).available_quantity == 1
    assert _journal_counts(store, source) == (1, 1)
    assert [(s.stack_id, s.quantity) for s in orgs.list_resources(buyer.organization_id)] == buyer_before
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 2


def test_nonmanager_cannot_launder_harvest_through_founder_organization(tmp_path):
    store, world, people, orgs, seller, _, sfac, _, natural, source = _case(tmp_path)
    stranger = _proposal(world, source, seller, sfac, action_id="qa-foreign-employer")
    stranger.actor_character_id = "customer"
    response = SimulationEngine(
        store, timed_harvest_authority=TimedRenewableHarvestAuthority(),
    ).step(world, people[2], stranger, world_characters=people)
    assert response.result.accepted is False
    assert response.result.failure_code == "harvest_preflight_rejected"
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)


def test_harvest_actor_private_rationale_cannot_reach_global_events_or_bystanders(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    canary = "QA99_PRIVATE_ACTOR_PLAN_DO_NOT_PROPAGATE_17NOV"
    proposal = _proposal(world, source, seller, sfac, action_id="qa-private-canary")
    proposal.rationale = canary
    accepted = _run(store, world, people, proposal)
    assert accepted.result.accepted
    with store._connect() as connection:
        event_jsons = [r[0] for r in connection.execute("SELECT event_json FROM world_events")]
        memory_jsons = [r[0] for r in connection.execute("SELECT memory_json FROM character_memories")]
        identities = [r[0] for r in connection.execute(
            "SELECT request_fingerprint FROM timed_harvest_requests_v1"
        )]
    assert canary not in "\n".join(event_jsons + memory_jsons + identities)
    assert not any(canary in m.content for m in store.list_memories(people[1].character_id))
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 2
