"""Events contract v1: detected (or labelled) match events, with coach review status.

Coach review (task P2-5): the coach sets `status` to confirmed or rejected. A missed event the
coach adds is stored as provenance=ground_truth, source=coach, status=confirmed (docs/adr/0001).
"""

import hashlib
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from contracts.common import (
    Confidence,
    ContractError,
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
from contracts.tracking import TrackingMeta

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
    provenance: Provenance = Field(
        description="predicted: pipeline output (may hold coach-added ground_truth events). "
        "ground_truth: a dataset's labels only."
    )
    video_sha256: Sha256 = Field(description="Same as tracking meta source_media.content_sha256.")
    tracking_cache_key: Sha256 | None = Field(
        description="TrackingMeta.cache_key() of the tracking run whose track_ids these events "
        "use. Required for predicted files, null for ground truth."
    )
    events: list[Event]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        predicted = self.provenance == Provenance.PREDICTED
        if predicted != (self.tracking_cache_key is not None):
            raise ValueError(
                "tracking_cache_key is required for predicted files and null for ground truth"
            )
        if not predicted and any(e.provenance != Provenance.GROUND_TRUTH for e in self.events):
            raise ValueError("a ground truth events file may hold only ground truth events")
        seen: set[str] = set()
        for e in self.events:
            if e.event_id in seen:
                raise ValueError(f"duplicate event_id {e.event_id}")
            seen.add(e.event_id)
        return self

    def reviewed(self) -> list[Event]:
        """Events the coach confirmed or rejected: the labelled data P2-5 exports."""
        return [e for e in self.events if e.status != EventStatus.DETECTED]

    def content_sha256(self) -> str:
        """Hash of the canonical JSON (not the file bytes, so formatting does not matter).
        Unset (None) fields are left out, so a minor version adding an optional field keeps
        the hash of unchanged content. Any real change, including a coach's review, changes
        it. Facts cite it."""
        return hashlib.sha256(self.model_dump_json(exclude_none=True).encode()).hexdigest()

    def check_against(self, tracking: TrackingMeta) -> None:
        """Raise ContractError if these events do not belong to this tracking run."""
        problems: list[str] = []
        if self.video_sha256 != tracking.source_media.content_sha256:
            problems.append("video_sha256 differs from the tracking source_media.content_sha256")
        if self.tracking_cache_key is not None and self.tracking_cache_key != (
            tracking.cache_key() if tracking.run is not None else None
        ):
            problems.append("tracking_cache_key differs from the tracking run's cache_key()")
        if problems:
            raise ContractError("; ".join(problems))
