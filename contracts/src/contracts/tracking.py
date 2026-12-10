# pyright: reportUnknownMemberType=false
# (pyarrow-stubs leave some pyarrow parameters typed Unknown; everything else stays strict.)
"""Tracking contract v1: one Parquet row per object per processed frame, plus a metadata JSON.

Files travel in pairs: `<name>.parquet` (rows, see `TrackingRow`) and `<name>.meta.json`
(`TrackingMeta`). Pitch coordinates follow docs/adr/0002-pitch-coordinate-system.md.

One file holds the output of ONE pass (scout or detail), across all its segments. The row key is
`(frame, track_id)`, unique within a file (docs/adr/0001).
"""

import hashlib
import json
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal, Self, cast

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import Field, model_validator

from contracts.common import (
    Confidence,
    ContractError,
    Provenance,
    Seconds,
    Sha256,
    Slug,
    Strict,
    Team,
    check_version,
    version_check,
    version_constraint,
)

TRACKING_VERSION = "1.0.0"
_VERSION_KEY = b"contracts.tracking.version"

TrackingVersion = Annotated[
    str,
    version_constraint(TRACKING_VERSION, "tracking"),
    version_check(TRACKING_VERSION, "tracking"),  # after the constraint, so it runs first
]


class ObjectClass(StrEnum):
    PLAYER = "player"
    GOALKEEPER = "goalkeeper"
    REFEREE = "referee"
    BALL = "ball"


class PassKind(StrEnum):
    """Which pipeline pass produced a row (see "two-pass pipeline" in docs/PLAN.md)."""

    SCOUT = "scout"
    DETAIL = "detail"


class TrackingRow(Strict):
    """One object in one processed frame. Field order is the Parquet column order."""

    frame: int = Field(
        ge=0, description="Index in the normalised analysis stream (at video.fps), from 0."
    )
    t_s: Seconds = Field(description="Canonical time: seconds from the start of the video.")
    object_class: ObjectClass
    track_id: int = Field(ge=0, description="Tracker id; (frame, track_id) is unique per file.")
    identity_id: int | None = Field(
        default=None, ge=0, description="Stitched whole-match player identity (task P3-5)."
    )
    team: Team
    jersey_number: int | None = Field(default=None, ge=0, le=99)
    bbox_x: float | None = Field(default=None, description="Box left edge, pixels.")
    bbox_y: float | None = Field(default=None, description="Box top edge, pixels.")
    bbox_w: float | None = Field(default=None, ge=0, description="Box width, pixels.")
    bbox_h: float | None = Field(default=None, ge=0, description="Box height, pixels.")
    pitch_x_m: float | None = Field(
        default=None, description="Metres along the touchline; null if calibration failed."
    )
    pitch_y_m: float | None = Field(
        default=None, description="Metres along the halfway line; null if calibration failed."
    )
    det_conf: Confidence | None = None
    team_conf: Confidence | None = None
    jersey_conf: Confidence | None = None
    identity_conf: Confidence | None = None
    pitch_conf: Confidence | None = Field(
        default=None, description="Calibration confidence for this frame's pitch position."
    )
    interpolated: bool = Field(
        default=False, description="True if filled in between detections, not detected."
    )
    pass_kind: PassKind | None = Field(
        default=None,
        description="Required for predicted rows; null for ground truth. One value per file.",
    )
    provenance: Provenance
    source: Slug = Field(description="`pipeline`, or the dataset name for ground truth.")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.pitch_x_m is None) != (self.pitch_y_m is None):
            raise ValueError("pitch_x_m and pitch_y_m must both be set or both be null")
        boxes = (self.bbox_x, self.bbox_y, self.bbox_w, self.bbox_h)
        if any(b is None for b in boxes) and any(b is not None for b in boxes):
            raise ValueError("bbox_x, bbox_y, bbox_w, bbox_h must all be set or all be null")
        no_team = self.object_class in (ObjectClass.REFEREE, ObjectClass.BALL)
        if no_team != (self.team == Team.NONE):
            raise ValueError("team must be `none` for referee and ball, and only for them")
        if (self.provenance == Provenance.PREDICTED) != (self.pass_kind is not None):
            raise ValueError("pass_kind is required for predicted rows and null for ground truth")
        return self


TRACKING_ARROW_SCHEMA = pa.schema(
    [
        pa.field("frame", pa.int64(), nullable=False),
        pa.field("t_s", pa.float64(), nullable=False),
        pa.field("object_class", pa.string(), nullable=False),
        pa.field("track_id", pa.int64(), nullable=False),
        pa.field("identity_id", pa.int64()),
        pa.field("team", pa.string(), nullable=False),
        pa.field("jersey_number", pa.int64()),
        pa.field("bbox_x", pa.float64()),
        pa.field("bbox_y", pa.float64()),
        pa.field("bbox_w", pa.float64()),
        pa.field("bbox_h", pa.float64()),
        pa.field("pitch_x_m", pa.float64()),
        pa.field("pitch_y_m", pa.float64()),
        pa.field("det_conf", pa.float64()),
        pa.field("team_conf", pa.float64()),
        pa.field("jersey_conf", pa.float64()),
        pa.field("identity_conf", pa.float64()),
        pa.field("pitch_conf", pa.float64()),
        pa.field("interpolated", pa.bool_(), nullable=False),
        pa.field("pass_kind", pa.string()),
        pa.field("provenance", pa.string(), nullable=False),
        pa.field("source", pa.string(), nullable=False),
    ],
    metadata={_VERSION_KEY: TRACKING_VERSION.encode()},
)


def check_rows(table: pa.Table, meta: "TrackingMeta | None" = None) -> None:
    """File-level row rules: one pass_kind per file (equal to meta.pass_kind when a meta is
    given), and (frame, track_id) is unique."""
    kinds = table.column("pass_kind").unique().to_pylist()
    if len(kinds) > 1:
        raise ContractError(f"one pass_kind per file; found {sorted(str(k) for k in kinds)}")
    if meta is not None and kinds and kinds[0] != meta.pass_kind:
        raise ContractError(
            f"rows have pass_kind {kinds[0]} but meta.pass_kind is {meta.pass_kind}"
        )
    counts = table.group_by(["frame", "track_id"]).aggregate([("frame", "count")])
    if counts.num_rows != table.num_rows:
        dup = next(r for r in counts.to_pylist() if r["frame_count"] > 1)
        raise ContractError(
            f"duplicate (frame, track_id) rows, e.g. frame {dup['frame']}, "
            f"track_id {dup['track_id']}"
        )


def rows_to_table(rows: Iterable[TrackingRow], meta: "TrackingMeta | None" = None) -> pa.Table:
    """Build the Arrow table for validated rows, checking the file-level row rules."""
    table = pa.Table.from_pylist(
        [r.model_dump(mode="json") for r in rows], schema=TRACKING_ARROW_SCHEMA
    )
    check_rows(table, meta)
    return table


def write_tracking(
    rows: Iterable[TrackingRow], path: Path, meta: "TrackingMeta | None" = None
) -> None:
    """Write validated rows to Parquet, with the contract version in the file metadata.
    Pass the file's meta to also check the rows' pass_kind against it."""
    pq.write_table(rows_to_table(rows, meta), path)


def _describe(schema: pa.Schema) -> dict[str, str]:
    """Column name -> "name: type [not null]", for readable mismatch errors."""
    return {n: str(cast("pa.Field[Any]", schema.field(n))) for n in schema.names}


def read_tracking(path: Path, meta: "TrackingMeta | None" = None) -> pa.Table:
    """Read a tracking Parquet file, refusing unknown versions, schema drift and broken keys.

    Checks the schema and file-level row rules (cheap, vectorised). Validate single rows with
    `TrackingRow` in tests and converters.
    """
    schema = pq.read_schema(path)
    found = (schema.metadata or {}).get(_VERSION_KEY)
    if found is None:
        raise ContractError(f"{path}: no contracts.tracking.version in Parquet metadata")
    check_version(found.decode(), TRACKING_VERSION, "tracking")
    found_schema, expected = schema.remove_metadata(), TRACKING_ARROW_SCHEMA.remove_metadata()
    if not found_schema.equals(expected):
        have, want = _describe(found_schema), _describe(expected)
        problems = [
            f"expected `{w}`, found `{have.get(n, 'nothing')}`"
            for n, w in want.items()
            if have.get(n) != w
        ]
        problems += [f"unexpected column `{h}`" for n, h in have.items() if n not in want]
        raise ContractError(f"{path}: tracking schema mismatch: " + "; ".join(problems))
    table = pq.read_table(path)
    check_rows(table, meta)
    return table


# --- Metadata JSON -------------------------------------------------------------------------


def frame_sequence_sha256(files: Iterable[Path]) -> str:
    """`content_sha256` for a frame-sequence source (e.g. a SoccerNet GSR JPEG folder).

    SHA-256 over one line per file, sorted by file name: `<name>\t<sha256 of bytes>\n`.
    Only the file name counts, not its folder, so moving the folder keeps the hash.
    """
    lines = sorted(f"{f.name}\t{hashlib.sha256(f.read_bytes()).hexdigest()}\n" for f in files)
    return hashlib.sha256("".join(lines).encode()).hexdigest()


class AttackDirection(StrEnum):
    POSITIVE_X = "positive_x"
    NEGATIVE_X = "negative_x"


class SourceKind(StrEnum):
    VIDEO_FILE = "video_file"
    FRAME_SEQUENCE = "frame_sequence"


class SourceMedia(Strict):
    """The original input, before ingest normalises it."""

    kind: SourceKind
    content_sha256: Sha256 = Field(
        description="video_file: SHA-256 of the file bytes. frame_sequence: "
        "`frame_sequence_sha256` (sorted `<name>\\t<sha256>` lines)."
    )
    fps: float = Field(gt=0, description="Source frame rate (nominal or average if variable).")
    width: int = Field(gt=0, description="Pixels.")
    height: int = Field(gt=0, description="Pixels.")
    container: str | None = Field(default=None, examples=["mp4", "mkv"])
    codec: str | None = Field(default=None, examples=["h264", "hevc", "jpeg"])


class Video(Strict):
    """The normalised analysis stream that `frame` indexes. `bbox_*` are in its pixels."""

    fps: float = Field(gt=0)
    width: int = Field(gt=0, description="Pixels.")
    height: int = Field(gt=0, description="Pixels.")
    frame_count: int = Field(ge=1)


class Pitch(Strict):
    length_m: float = Field(default=105.0, gt=0, description="Goal line to goal line.")
    width_m: float = Field(default=68.0, gt=0, description="Touchline to touchline.")


class Period(Strict):
    """A half (or extra-time period). Frames are half-open: [start_frame, end_frame)."""

    period: int = Field(ge=1)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=1)
    team_a_attacks: AttackDirection | None = Field(
        description="Goal team A attacks in this period; null if unknown."
    )

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_frame <= self.start_frame:
            raise ValueError("end_frame must be after start_frame")
        return self


class StageVersion(Strict):
    version: str = Field(description="Version of the stage code.")
    model: str | None = None
    model_version: str | None = None
    config_sha256: Sha256 | None = Field(
        default=None, description="SHA-256 of the stage's config/policy file, if it has one."
    )


def stage_fingerprint(stage: StageVersion) -> dict[str, Any]:
    """What a stage contributes to the cache key. Unset (None) fields are left out, so a
    minor version adding an optional field does not change existing keys."""
    return stage.model_dump(exclude_none=True)


class RunInfo(Strict):
    pipeline_version: str
    stages: dict[Slug, StageVersion] = Field(min_length=1)


class TrackingMeta(Strict):
    """Facts about the match video and the run that produced (or labelled) the rows."""

    schema_version: TrackingVersion
    match_id: Slug
    provenance: Provenance
    source: Slug = Field(description="`pipeline`, or the dataset name for ground truth.")
    pass_kind: PassKind | None = Field(
        description="The one pass this file holds; required for predicted, null for ground truth."
    )
    source_media: SourceMedia
    video: Video
    pitch: Pitch = Pitch()
    coordinate_system: Literal["pitch_centre_v1"] = Field(
        default="pitch_centre_v1", description="See docs/adr/0002-pitch-coordinate-system.md."
    )
    periods: list[Period] = Field(min_length=1)
    run: RunInfo | None = Field(
        default=None, description="Stage and model versions. Required for predicted files."
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        predicted = self.provenance == Provenance.PREDICTED
        if predicted and self.run is None:
            raise ValueError("run is required when provenance is predicted")
        if predicted != (self.pass_kind is not None):
            raise ValueError("pass_kind is required for predicted files and null for ground truth")
        for a, b in zip(self.periods, self.periods[1:], strict=False):
            if b.start_frame < a.end_frame or b.period <= a.period:
                raise ValueError("periods must be in order and must not overlap")
        if self.periods[-1].end_frame > self.video.frame_count:
            raise ValueError("periods must end within video.frame_count")
        return self

    def cache_key(self) -> str:
        """Content cache key: source content hash, pass kind, analysis stream fps and size,
        and every stage's version, model and config.

        Not pipeline_version: a release that changes no stage keeps the cache.
        """
        if self.run is None:
            raise ContractError("ground truth files have no run, so no cache key")
        payload = {
            "source": self.source_media.content_sha256,
            "pass_kind": self.pass_kind,
            "video": self.video.model_dump(include={"fps", "width", "height"}),
            "stages": {k: stage_fingerprint(v) for k, v in self.run.stages.items()},
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
