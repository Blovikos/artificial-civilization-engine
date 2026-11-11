"""Deterministic retrieval of an inhabitant's personal memories."""
from dataclasses import dataclass
from datetime import datetime
import re

from app.domain.models import MemoryEntry, MemorySource


_TOKEN_PATTERN = re.compile(r"[^\\W_]+", flags=re.UNICODE)


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(token.lower() for token in _TOKEN_PATTERN.findall(value))


@dataclass(frozen=True)
class MemoryQuery:
    """Explicit retrieval cues and hard filters for personal memory search."""

    query_text: str = ""
    tags: tuple[str, ...] = ()
    sources: tuple[MemorySource, ...] = ()
    occurred_after: datetime | None = None
    occurred_before: datetime | None = None
    limit: int = 10

    def __post_init__(self) -> None:
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or self.limit < 1:
            raise ValueError("Memory query limit must be a positive integer.")
        if self.occurred_after and self.occurred_before:
            try:
                if self.occurred_after > self.occurred_before:
                    raise ValueError("occurred_after must not be later than occurred_before.")
            except TypeError as exc:
                raise ValueError("Memory query time bounds must use compatible timezones.") from exc


@dataclass(frozen=True)
class MemoryMatch:
    """A retrieved memory with a transparent lexical match explanation."""

    memory: MemoryEntry
    score: int
    matched_terms: tuple[str, ...]
    matched_tags: tuple[str, ...]


class MemoryRetrievalEngine:
    """Searches supplied personal memories without accessing global world state.

    Text matching is deliberately lexical and deterministic. It is not semantic
    search and does not infer that two differently worded memories mean the
    same thing.
    """

    def retrieve(
        self,
        memories: list[MemoryEntry],
        query: MemoryQuery | None = None,
    ) -> list[MemoryMatch]:
        query = query or MemoryQuery()
        query_tokens = set(_tokens(query.query_text))
        normalized_query = " ".join(_tokens(query.query_text))
        requested_tags = {tag.strip().lower() for tag in query.tags if tag.strip()}
        allowed_sources = set(query.sources)

        matches: list[MemoryMatch] = []
        for memory in memories:
            if allowed_sources and memory.source not in allowed_sources:
                continue
            if query.occurred_after is not None:
                try:
                    if memory.occurred_at < query.occurred_after:
                        continue
                except TypeError as exc:
                    raise ValueError(
                        "Memory timestamps and query bounds must use compatible timezones."
                    ) from exc
            if query.occurred_before is not None:
                try:
                    if memory.occurred_at > query.occurred_before:
                        continue
                except TypeError as exc:
                    raise ValueError(
                        "Memory timestamps and query bounds must use compatible timezones."
                    ) from exc

            memory_tags = {tag.strip().lower() for tag in memory.tags if tag.strip()}
            matched_tags = tuple(sorted(requested_tags & memory_tags))
            if requested_tags and not matched_tags:
                continue

            content_tokens = set(_tokens(memory.content))
            matched_terms = tuple(sorted(query_tokens & content_tokens))
            normalized_content = " ".join(_tokens(memory.content))
            phrase_match = bool(normalized_query) and normalized_query in normalized_content
            if query_tokens and not matched_terms:
                continue

            score = len(matched_terms) + (2 if phrase_match else 0)
            matches.append(MemoryMatch(
                memory=memory,
                score=score,
                matched_terms=matched_terms,
                matched_tags=matched_tags,
            ))

        # More relevant first; ties prefer newer memories, then stable IDs.
        matches.sort(
            key=lambda item: (
                -item.score,
                -item.memory.occurred_at.timestamp(),
                item.memory.memory_id,
            )
        )
        return matches[:query.limit]
