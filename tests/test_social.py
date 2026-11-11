from app.domain.models import Belief, CharacterState, BodyState, Relationship
from app.simulation.social import (
    SocialClaim,
    SocialInformationEngine,
    TestimonyEvaluator,
    TestimonyVerdict,
    TrustModel,
)


def make_character():
    return CharacterState(
        world_id="world-1",
        character_id="recipient",
        name="Mira",
        body=BodyState(location_id="room"),
    )


def test_social_information_is_stored_as_reported_not_observed():
    character = make_character()
    memory = SocialInformationEngine().receive(
        character,
        "neighbor",
        SocialClaim("bridge", "is_open", "false"),
        testimony_id="t-1",
    )

    assert memory.character_id == character.character_id
    assert memory.source.value == "reported"
    assert memory.source_character_id == "neighbor"
    assert "neighbor reported:" in memory.content
    assert "testimony:t-1" in memory.tags


def test_testimony_evaluation_distinguishes_support_conflict_and_unknown():
    character = make_character()
    character.beliefs = [
        Belief(
            statement="bridge is open",
            subject_id="bridge",
            predicate="is_open",
            object_value="true",
            is_current=True,
        )
    ]
    evaluator = TestimonyEvaluator()

    contradicted = evaluator.evaluate(
        character, SocialClaim("bridge", "is_open", "false")
    )
    corroborated = evaluator.evaluate(
        character, SocialClaim("bridge", "is_open", "true")
    )
    unknown = evaluator.evaluate(
        character, SocialClaim("market", "is_open", "true")
    )

    assert contradicted.verdict == TestimonyVerdict.CONTRADICTED
    assert contradicted.conflicting_belief_ids == (character.beliefs[0].belief_id,)
    assert corroborated.verdict == TestimonyVerdict.CORROBORATED
    assert corroborated.matching_belief_ids == (character.beliefs[0].belief_id,)
    assert unknown.verdict == TestimonyVerdict.UNKNOWN


def test_trust_updates_from_verified_outcomes_and_is_idempotent():
    character = make_character()
    model = TrustModel()

    first = model.record_verified_outcome(
        character, "neighbor", "t-1", was_accurate=True
    )
    assert first.trust == 2 / 3
    assert first.verified_testimonies == 1

    # Reprocessing the same outcome must not inflate trust.
    again = model.record_verified_outcome(
        character, "neighbor", "t-1", was_accurate=False
    )
    assert again.trust == 2 / 3
    assert again.testimony_count == 1

    model.record_verified_outcome(
        character, "neighbor", "t-2", was_accurate=False
    )
    assert first.trust == 0.5
    assert first.verified_testimonies == 1
    assert first.disproved_testimonies == 1


def test_trust_is_scoped_to_each_source():
    character = make_character()
    model = TrustModel()
    model.record_verified_outcome(character, "neighbor-a", "t-1", was_accurate=True)
    model.record_verified_outcome(character, "neighbor-b", "t-2", was_accurate=False)

    assert character.relationships["neighbor-a"].trust == 2 / 3
    assert character.relationships["neighbor-b"].trust == 1 / 3
