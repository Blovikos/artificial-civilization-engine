"""Lead #163: negative cross-domain RC3 export and enrollment checks.

The full 30-day one-world evidence loop belongs to bounded independent QA;
these focused cases never execute an unseen candidate seed or cohort.
"""
from copy import deepcopy

import pytest

from app.experiments.rc3_study_evidence import export_rc3_joined_one_world
from app.simulation.causal_time import WorldIntervalBlocked
from test_rc3_economic_prescreen import five_openings


def test_joined_rc3_requires_all_360_committed_day_end_bodies(five_openings):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    f.dispatcher().step()
    with pytest.raises(WorldIntervalBlocked, match="360"):
        export_rc3_joined_one_world(
            f.store, f.world.world_id, arm="V3-P12", opening_manifests=manifests,
        )


def test_joined_rc3_rejects_orphan_and_mutated_untreated_opening(five_openings):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    with pytest.raises(AssertionError, match="pre-offer world"):
        export_rc3_joined_one_world(
            f.store, "wrong-world", arm="V3-P12", opening_manifests=manifests,
        )
    altered = deepcopy(manifests)
    altered["V3-U12"]["matching"]["residents"][11]["body"]["hunger"] = .9
    with pytest.raises(AssertionError, match="digest"):
        export_rc3_joined_one_world(
            f.store, f.world.world_id, arm="V3-P12", opening_manifests=altered,
        )


def test_joined_rc3_rejects_unregistered_arm(five_openings):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    with pytest.raises(AssertionError, match="not registered"):
        export_rc3_joined_one_world(
            f.store, f.world.world_id, arm="V3-P123", opening_manifests=manifests,
        )
