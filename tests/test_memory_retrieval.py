from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import MemoryEntry, MemorySource
from app.simulation.memory import MemoryQuery, MemoryRetrievalEngine


def make_memory(
    memory_id: str,
    content: str,
    *,
    hours_ago: int = 0,
    source: MemorySource = MemorySource.OBSERVED,
    tags: list[str] | None = None,
) -> MemoryEntry:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    return MemoryEntry(
        memory_id=memory_id,
        character_id="mira",
        source=source,
        content=content,
        tags=tags or [],
        occurred_at=now - timedelta(hours=hours_ago),
        recorded_at=now - timedelta(hours=hours_ago),
    )


def test_retrieval_matches_words_case_insensitively_and_explains_match():
    memories = [
        make_memory("m1", "I saw a red bicycle near the garden."),
        make_memory("m2", "I drank water in the kitchen."),
    ]

    results = MemoryRetrievalEngine().retrieve(
        memories, MemoryQuery(query_text="RED garden")
    )

    assert [item.memory.memory_id for item in results] == ["m1"]
    assert results[0].matched_terms == ("garden", "red")
    assert results[0].score == 4


def test_retrieval_applies_source_tag_and_time_filters():
    memories = [
        make_memory("observed", "A bridge was open.", hours_ago=1,
                    source=MemorySource.OBSERVED, tags=["travel", "bridge"]),
        make_memory("reported", "A bridge was closed.", hours_ago=1,
                    source=MemorySource.REPORTED, tags=["travel"]),
        make_memory("old", "A bridge was repaired.", hours_ago=48,
                    source=MemorySource.OBSERVED, tags=["travel"]),
    ]
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    results = MemoryRetrievalEngine().retrieve(
        memories,
        MemoryQuery(
            query_text="bridge",
            tags=("TRAVEL",),
            sources=(MemorySource.OBSERVED,),
            occurred_after=now - timedelta(hours=12),
        ),
    )

    assert [item.memory.memory_id for item in results] == ["observed"]
    assert results[0].matched_tags == ("travel",)


def test_unfiltered_retrieval_returns_recent_memories_first():
    memories = [
        make_memory("older", "Earlier event.", hours_ago=5),
        make_memory("newer", "Later event.", hours_ago=1),
    ]

    results = MemoryRetrievalEngine().retrieve(memories)

    assert [item.memory.memory_id for item in results] == ["newer", "older"]


def test_retrieval_limit_is_respected_and_ties_are_stable():
    memories = [
        make_memory("b", "The door opened.", hours_ago=1),
        make_memory("a", "The door opened.", hours_ago=1),
        make_memory("c", "The door opened.", hours_ago=2),
    ]

    results = MemoryRetrievalEngine().retrieve(
        memories, MemoryQuery(query_text="door", limit=2)
    )

    assert [item.memory.memory_id for item in results] == ["a", "b"]


def test_retrieval_returns_empty_when_no_text_matches():
    memories = [make_memory("m1", "A quiet room.")]

    results = MemoryRetrievalEngine().retrieve(
        memories, MemoryQuery(query_text="mountain")
    )

    assert results == []


def test_invalid_query_limit_and_time_range_are_rejected():
    with pytest.raises(ValueError, match="positive integer"):
        MemoryQuery(limit=0)

    with pytest.raises(ValueError, match="occurred_after"):
        MemoryQuery(
            occurred_after=datetime(2026, 1, 2, tzinfo=timezone.utc),
            occurred_before=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
