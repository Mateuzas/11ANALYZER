"""Facts contract v1: computed numbers the report (and the LLM) may cite, by fact id.

The LLM only writes, never measures: every claim in the report is a `Claim` citing one or
more fact ids, and `FactsFile.unknown_citations` lets CI reject citations that do not exist.
"""

from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from contracts.common import (
    PlayerRef,
    Sha256,
    Slug,
    Strict,
    Team,
    TimeRange,
    version_check,
    version_constraint,
)
from contracts.events import EventId, EventsFile

FACTS_VERSION = "1.0.0"

FactsVersion = Annotated[
    str,
    version_constraint(FACTS_VERSION, "facts"),
    version_check(FACTS_VERSION, "facts"),  # after the constraint, so it runs first
]
FactId = Annotated[str, Field(pattern=r"^f_[a-z0-9_]+$", max_length=120)]


class Phase(StrEnum):
    IN_POSSESSION = "in_possession"
    OUT_OF_POSSESSION = "out_of_possession"
    TRANSITION = "transition"
    SET_PIECE = "set_piece"


class PitchZone(Strict):
    """A rectangle in metres, in the attack-normalised frame: the scoped team attacks
    towards +x (docs/adr/0002)."""

    label: Slug = Field(examples=["zone_14", "left_half_space"])
    x_min_m: float
    x_max_m: float
    y_min_m: float
    y_max_m: float

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.x_min_m >= self.x_max_m or self.y_min_m >= self.y_max_m:
            raise ValueError("x_min_m < x_max_m and y_min_m < y_max_m are required")
        return self


class FactScope(Strict):
    """What a fact is about. Every part is optional; null means "not narrowed by this"."""

    team: Team | None = None
    player: PlayerRef | None = None
    phase: Phase | None = None
    zone: PitchZone | None = None


class Evidence(Strict):
    event_ids: list[EventId] = Field(default_factory=list[str])
    clips: list[TimeRange] = Field(default_factory=list[TimeRange])


class Fact(Strict):
    fact_id: FactId = Field(
        description="Stable: the same metric, scope and time range give the same id on re-runs."
    )
    metric: Slug = Field(examples=["turnovers", "average_position_x", "formation"])
    value: int | float | str
    unit: str | None = Field(default=None, examples=["m", "count", "%", "m/s"])
    scope: FactScope = FactScope()
    time_range: TimeRange | None = Field(default=None, description="Null means the whole match.")
    evidence: Evidence = Evidence()


class Claim(Strict):
    """One sentence of report text and the facts that back it. Extension point for the
    report view model (task U-2), which embeds claims."""

    text: str = Field(min_length=1)
    fact_ids: list[FactId] = Field(min_length=1)


class FactsFile(Strict):
    schema_version: FactsVersion
    match_id: Slug
    video_sha256: Sha256 = Field(description="Same as tracking meta video.content_sha256.")
    analytics_version: str
    facts: list[Fact]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen: set[str] = set()
        for f in self.facts:
            if f.fact_id in seen:
                raise ValueError(f"duplicate fact_id {f.fact_id}")
            seen.add(f.fact_id)
        return self

    def get(self, fact_id: str) -> Fact:
        """The fact with this id; KeyError if there is none."""
        return {f.fact_id: f for f in self.facts}[fact_id]

    def unknown_citations(self, claims: Iterable[Claim]) -> set[str]:
        """Fact ids cited by `claims` that this file does not contain (CI fails if any)."""
        known = {f.fact_id for f in self.facts}
        return {i for c in claims for i in c.fact_ids if i not in known}

    def missing_evidence_events(self, events: EventsFile) -> set[str]:
        """Event ids used as evidence that are not in `events`."""
        known = {e.event_id for e in events.events}
        return {i for f in self.facts for i in f.evidence.event_ids if i not in known}
