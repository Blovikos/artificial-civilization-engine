"""Issue #181: finite, locally present, owned or legally granted hydration."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.domain.models import (
    ActionProposal, BodyState, CharacterState, Location, WorldObject, WorldState,
)
from app.simulation.engine import ActionExecutor
from app.simulation.finite_drink_v1 import (
    FINITE_DRINK_CONTRACT_V1, FiniteDrinkDenied, FiniteDrinkRequestV1,
    TrustedDrinkGrantV1, authorize_drink, cancel_drink, complete_drink,
)
from app.simulation.physical_time_v1 import PhysicalTimeCarryV1, PhysicalTimeEngineV1


def setup():
    world = WorldState(
        world_id="w", name="One well-defined water source",
        simulation_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
        locations={
            "room": Location(location_id="room", name="Room"),
            "far": Location(location_id="far", name="Far"),
        },
        properties={"biology_finite_drink_contract": FINITE_DRINK_CONTRACT_V1},
        objects={
            "jug": WorldObject(
                object_id="jug", name="Opening public water", location_id="room",
                properties={
                    "consumable_type": "water", "water_access_policy": "public",
                    "water_quantity_ml": 500, "water_capacity_ml": 500,
                    "water_portion_ml": 250, "water_duration_seconds": 300,
                    "water_thirst_relief": 0.4,
                    "water_origin_receipt": "fixture:opening-endowment-001",
                },
            ),
        },
    )
    actor = CharacterState(
        character_id="alice", world_id="w", name="Alice",
        body=BodyState(location_id="room", thirst=0.6),
    )
    return world, actor


def request(actor="alice", action="drink-1", source="jug", world="w"):
    return FiniteDrinkRequestV1(
        world_id=world, actor_id=actor, action_id=action, source_object_id=source
    )


def check_failure(code, world, actor, req, *args):
    with pytest.raises(FiniteDrinkDenied) as error:
        authorize_drink(world, actor, req, *args)
    assert error.value.failure_code == code


def test_start_only_reserves_without_minting_or_relief_then_completed_consumes():
    world, actor = setup()
    reserve = authorize_drink(world, actor, request())
    assert world.objects["jug"].properties["water_quantity_ml"] == 500
    assert actor.body.thirst == 0.6
    assert reserve.volume_ml == 250 and reserve.duration_seconds == 300
    assert reserve.due_at == world.simulation_time + timedelta(seconds=300)
    working_world, working_actor = deepcopy(world), deepcopy(actor)
    working_world.simulation_time = reserve.due_at
    PhysicalTimeEngineV1().advance(working_actor.body, PhysicalTimeCarryV1(), 300)
    done = complete_drink(working_world, working_actor, reserve, [reserve])
    assert done.volume_ml == 250
    assert done.stock_before_ml == 500 and done.stock_after_ml == 250
    assert done.origin_receipt == "fixture:opening-endowment-001"
    assert done.thirst_after == pytest.approx(0.6 + 0.05 * (300 / 3600) - 0.4)
    assert working_actor.body.thirst == done.thirst_after
    assert world.objects["jug"].properties["water_quantity_ml"] == 500
    assert actor.body.thirst == 0.6
    # Completion is not a standalone commit; Core atomically publishes copies.
    replay_world = WorldState.model_validate_json(working_world.model_dump_json())
    replay_actor = CharacterState.model_validate_json(working_actor.model_dump_json())
    assert replay_world.objects["jug"].properties["water_quantity_ml"] == 250
    assert replay_actor.body.thirst == pytest.approx(done.thirst_after)
    assert type(reserve).model_validate_json(reserve.model_dump_json()) == reserve


def test_two_concurrent_reservations_exhaust_public_source_without_debit_at_start():
    world, actor = setup()
    bob = CharacterState(
        character_id="bob", world_id="w", name="Bob",
        body=BodyState(location_id="room", thirst=0.7),
    )
    carol = CharacterState(
        character_id="carol", world_id="w", name="Carol",
        body=BodyState(location_id="room", thirst=0.8),
    )
    a = authorize_drink(world, actor, request())
    b = authorize_drink(world, bob, request(actor="bob", action="drink-2"), [a])
    check_failure(
        "water_depleted_or_reserved", world, carol,
        request(actor="carol", action="drink-3"), [a, b],
    )
    assert world.objects["jug"].properties["water_quantity_ml"] == 500
    world.simulation_time = a.due_at
    for person in (actor, bob):
        PhysicalTimeEngineV1().advance(person.body, PhysicalTimeCarryV1(), 300)
    done_a = complete_drink(world, actor, a, [a, b])
    done_b = complete_drink(world, bob, b, [b])
    assert done_a.stock_after_ml == 250
    assert done_b.stock_after_ml == 0
    assert actor.body.thirst < 0.6 and bob.body.thirst < 0.7
    check_failure("water_depleted_or_reserved", world, carol, request(actor="carol"))
    assert world.objects["jug"].properties["water_quantity_ml"] == 0


def test_no_duplicate_start_and_same_actor_occupancy():
    world, actor = setup()
    r = authorize_drink(world, actor, request())
    check_failure("duplicate_drink_action", world, actor, request(), [r])
    check_failure(
        "actor_already_drinking", world, actor, request(action="new-action"), [r],
    )


def test_cancellation_releases_only_reservation_no_stock_or_body():
    world, actor = setup()
    r = authorize_drink(world, actor, request())
    cancelled = cancel_drink(r, [r])
    assert cancelled["released_ml"] == 250
    assert cancelled["stock_debit_ml"] == 0 and cancelled["thirst_relief"] == 0
    assert world.objects["jug"].properties["water_quantity_ml"] == 500
    assert actor.body.thirst == 0.6
    world.simulation_time = r.due_at
    with pytest.raises(FiniteDrinkDenied, match="reservation_missing_or_changed"):
        complete_drink(world, actor, r, [])
    new = authorize_drink(world, actor, request(action="new"))
    assert new.volume_ml == 250


@pytest.mark.parametrize("variant,code", [
    ("no_opt_in", "finite_drink_opt_in_required"),
    ("no_public_tag", "water_not_public"),
    ("remote", "water_not_local"),
    ("wrong_kind", "wrong_or_legacy_source"),
    ("legacy_dual_stock", "wrong_or_legacy_source"),
    ("depleted", "water_depleted_or_reserved"),
    ("missing_origin", "missing_water_origin"),
    ("over_capacity", "invalid_water_stock"),
    ("bad_duration", "invalid_water_duration"),
    ("bad_portion", "invalid_water_portion"),
    ("bad_relief", "invalid_thirst_relief"),
    ("bad_capacity", "invalid_water_capacity"),
])
def test_negative_authorization_no_hidden_grant_or_stock_change(variant, code):
    world, actor = setup()
    props = world.objects["jug"].properties
    if variant == "no_opt_in":
        world.properties.clear()
    elif variant == "no_public_tag":
        props.pop("water_access_policy")
    elif variant == "remote":
        world.objects["jug"].location_id = "far"
    elif variant == "wrong_kind":
        props["consumable_type"] = "food"
    elif variant == "legacy_dual_stock":
        props["quantity"] = 1
    elif variant == "depleted":
        props["water_quantity_ml"] = 0
    elif variant == "missing_origin":
        props.pop("water_origin_receipt")
    elif variant == "over_capacity":
        props["water_quantity_ml"] = 501
    elif variant == "bad_duration":
        props["water_duration_seconds"] = True
    elif variant == "bad_portion":
        props["water_portion_ml"] = -1
    elif variant == "bad_relief":
        props["water_thirst_relief"] = float("nan")
    elif variant == "bad_capacity":
        props["water_capacity_ml"] = 0
    before = deepcopy(world)
    check_failure(code, world, actor, request())
    assert world == before
    assert actor.body.thirst == 0.6


def test_foreign_owned_water_requires_trusted_external_ownership_grant():
    world, alice = setup()
    world.objects["jug"].owner_character_id = "bob"
    check_failure("water_access_denied", world, alice, request())
    # Spoofed provider parameters and item property cannot create a grant.
    world.objects["jug"].properties["allowed_actor_ids"] = ["alice"]
    check_failure("water_access_denied", world, alice, request())
    with pytest.raises(ValidationError):
        FiniteDrinkRequestV1(
            **request().model_dump(), grants=[{"owner": "bob", "actor": "alice"}],
        )
    bob = CharacterState(
        character_id="bob", world_id="w", name="Bob", body=BodyState(location_id="room"),
    )
    own = authorize_drink(world, bob, request(actor="bob", action="owner"))
    assert own.access_kind == "owner"
    trusted = TrustedDrinkGrantV1(
        grant_id="owner-consent-1", world_id="w",
        source_object_id="jug", owner_character_id="bob", grantee_character_id="alice",
    )
    allowed = authorize_drink(world, alice, request(), trusted_grants=[trusted])
    assert allowed.access_kind == "trusted_grant" and allowed.grant_id == trusted.grant_id
    world.simulation_time = allowed.due_at
    with pytest.raises(FiniteDrinkDenied, match="water_access_denied"):
        complete_drink(world, alice, allowed, [allowed])  # revoked consent
    assert world.objects["jug"].properties["water_quantity_ml"] == 500


@pytest.mark.parametrize("change,code", [
    ("before_due", "drink_not_due"),
    ("moved", "actor_moved_before_completion"),
    ("change_relief", "drink_terms_or_rights_changed"),
    ("change_owner", "water_access_denied"),
    ("missing_stock", "reserved_water_missing"),
])
def test_completion_fails_closed_without_effects(change, code):
    world, actor = setup()
    r = authorize_drink(world, actor, request())
    world.simulation_time = r.due_at
    if change == "before_due":
        world.simulation_time -= timedelta(seconds=1)
    elif change == "moved":
        actor.body.location_id = "far"
    elif change == "change_relief":
        world.objects["jug"].properties["water_thirst_relief"] = 0.5
    elif change == "change_owner":
        world.objects["jug"].owner_character_id = "bob"
    elif change == "missing_stock":
        world.objects["jug"].properties["water_quantity_ml"] = 0
    stock_before = world.objects["jug"].properties["water_quantity_ml"]
    thirst_before = actor.body.thirst
    with pytest.raises(FiniteDrinkDenied) as error:
        complete_drink(world, actor, r, [r])
    assert error.value.failure_code == code
    assert world.objects["jug"].properties["water_quantity_ml"] == stock_before
    assert actor.body.thirst == thirst_before


def test_legacy_unversioned_drink_does_not_debit_v1_stock():
    world, actor = setup()
    proposal = ActionProposal(
        world_id="w", actor_character_id="alice",
        action_type="drink", parameters={"object_id": "jug"},
    )
    legacy_result = ActionExecutor().execute(world, actor, proposal)
    assert not legacy_result.result.accepted
    assert world.objects["jug"].properties["water_quantity_ml"] == 500


def test_cross_world_identity_and_finite_parameters_refused():
    world, actor = setup()
    check_failure("drink_identity_mismatch", world, actor, request(world="elsewhere"))
    check_failure("drink_identity_mismatch", world, actor, request(actor="mallory"))
    with pytest.raises(ValidationError):
        request(action="")
    assert actor.body.thirst == 0.6
