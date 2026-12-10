"""Events contract v1: detected (or labelled) match events, with coach review status."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from contracts.common import (
    Confidence,
    PitchPoint,
    PlayerRef,
    Provenance,
    Seconds,
    Sha256,
    Slug,
    Strict,
    Team,
    version_check,
    version_constraint,
)

EVENTS_VERSION = "1.0.0"

EventsVersion = Annotated[
    str,
    version_constraint(EVENTS_VERSION, "events"),
    version_check(EVENTS_VERSION, "events"),  # after the constraint, so it runs first
]
EventId = Annotated[str, Field(pattern=r"^ev_[A-Za-z0-9_-]+$", max_length=80)]


class EventType(StrEnum):
    PASS = "pass"
    SHOT = "shot"
    TURNOVER = "turnover"
    SET_PIECE = "set_piece"
    PRESSING_ACTION = "pressing_action"


class EventStatus(StrEnum):
    """`detected` by the pipeline; `confirmed` or `rejected` by the coach (task P2-5)."""

    DETECTED = "detected"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class PlayerRole(StrEnum):
    """`actor` does the action (passer, shooter, presser, player losing the ball);
    `receiver` is a pass target; `opponent` is the player pressed or winning the ball."""

    ACTOR = "actor"
    RECEIVER = "receiver"
    OPPONENT = "opponent"


class EventPlayer(PlayerRef):
    role: PlayerRole


class Event(Strict):
    event_id: EventId = Field(description="Stable id; never reused for a different event.")
    type: EventType
    subtype: Slug | None = Field(default=None, examples=["corner", "free_kick", "throw_in"])
    start_s: Seconds
    end_s: Seconds
    team: Team = Field(description="Team performing the event.")
    players: list[EventPlayer] = Field(default_factory=list[EventPlayer])
    start_location: PitchPoint | None = None
    end_location: PitchPoint | None = None
    confidence: Confidence | None = Field(default=None, description="Null for ground truth.")
    status: EventStatus = EventStatus.DETECTED
    provenance: Provenance
    source: Slug

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_s < self.start_s:
            raise ValueError("end_s must not be before start_s")
        return self


class EventsFile(Strict):
    schema_version: EventsVersion
    match_id: Slug
    video_sha256: Sha256 = Field(description="Same as tracking meta video.content_sha256.")
    events: list[Event]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen: set[str] = set()
        for e in self.events:
            if e.event_id in seen:
                raise ValueError(f"duplicate event_id {e.event_id}")
            seen.add(e.event_id)
        return self

    def reviewed(self) -> list[Event]:
        """Events the coach confirmed or rejected: the labelled data P2-5 exports."""
        return [e for e in self.events if e.status != EventStatus.DETECTED]
