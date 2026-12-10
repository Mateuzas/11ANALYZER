"""Every committed sample is checked: valid ones validate, invalid ones are rejected."""

import json
from pathlib import Path
from typing import Any

import pytest
from contracts.common import ContractError
from contracts.events import EVENTS_VERSION, EventsFile
from contracts.facts import FACTS_VERSION, FactsFile
from contracts.tracking import TRACKING_VERSION, TrackingMeta, TrackingRow, rows_to_table
from pydantic import BaseModel, TypeAdapter, ValidationError

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
ROWS = TypeAdapter(list[TrackingRow])

# Sample kind -> how to validate it. Kind is the file name prefix before "__" (invalid samples)
# or is derived from the suffix (valid samples).
VERSIONED: dict[str, tuple[type[BaseModel], str]] = {
    "tracking_meta": (TrackingMeta, TRACKING_VERSION),
    "events": (EventsFile, EVENTS_VERSION),
    "facts": (FactsFile, FACTS_VERSION),
}

# Each invalid sample must fail for its own reason, not by accident.
INVALID_REASONS = {
    "events__unknown_major.json": "major version 2",
    "events__end_before_start.json": "end_s",
    "events__duplicate_ids.json": "duplicate event_id",
    "facts__missing_version.json": "schema_version",
    "facts__duplicate_ids.json": "duplicate fact_id",
    "facts__unknown_phase.json": "phase",
    "facts__newer_minor.json": "newer than this reader",
    "tracking_meta__unknown_major.json": "major version 2",
    "tracking_meta__bad_video_hash.json": "content_sha256",
    "tracking_meta__predicted_without_run.json": "run",
    "tracking_rows__pitch_x_without_y.json": "pitch_x_m and pitch_y_m",
    "tracking_rows__referee_with_team.json": "team",
    "tracking_rows__confidence_above_one.json": "less than or equal to 1",
    "tracking_rows__duplicate_frame_and_track_id.json": r"duplicate \(frame, track_id\)",
    "tracking_rows__mixed_pass_kinds.json": "one pass_kind per file",
    "tracking_meta__period_beyond_frame_count.json": "frame_count",
    "events__predicted_without_cache_key.json": "tracking_cache_key",
    "facts__evidence_without_events_hash.json": "events_sha256",
}


def _kind(path: Path) -> str:
    if "__" in path.name:
        return path.name.split("__")[0]
    if path.name.endswith(".rows.json"):
        return "tracking_rows"
    if path.name.endswith(".meta.json"):
        return "tracking_meta"
    return path.stem


def _validate(path: Path) -> None:
    raw: Any = json.loads(path.read_text())
    kind = _kind(path)
    if kind == "tracking_rows":
        rows_to_table(ROWS.validate_python(raw))  # also checks the row key and pass_kind
    else:
        VERSIONED[kind][0].model_validate(raw)


VALID_FILES = sorted((SAMPLES / "valid").glob("*.json"))
INVALID_FILES = sorted((SAMPLES / "invalid").glob("*.json"))


@pytest.mark.parametrize("path", VALID_FILES, ids=lambda p: p.name)
def test_valid_sample_validates(path: Path) -> None:
    _validate(path)


@pytest.mark.parametrize("path", INVALID_FILES, ids=lambda p: p.name)
def test_invalid_sample_is_rejected(path: Path) -> None:
    assert path.name in INVALID_REASONS, f"add the expected reason for {path.name}"
    with pytest.raises((ValidationError, ContractError), match=INVALID_REASONS[path.name]):
        _validate(path)


def test_every_listed_invalid_sample_exists() -> None:
    assert set(INVALID_REASONS) == {p.name for p in INVALID_FILES}


def test_every_schema_has_a_valid_sample() -> None:
    kinds = {_kind(p) for p in VALID_FILES}
    assert kinds == {"tracking_rows", "tracking_meta", "events", "facts"}


@pytest.mark.parametrize("dataset", ["soccertrack_v2", "soccernet_gsr"])
def test_a_ground_truth_tracking_sample_exists_per_dataset(dataset: str) -> None:
    valid = SAMPLES / "valid"
    stem = valid / f"tracking_gt_{dataset}"
    meta = TrackingMeta.model_validate_json(stem.with_suffix(".meta.json").read_text())
    rows = ROWS.validate_json(stem.with_suffix(".rows.json").read_text())
    assert (meta.provenance, meta.source) == ("ground_truth", dataset)
    assert {(r.provenance, r.source) for r in rows} == {("ground_truth", dataset)}


@pytest.mark.parametrize("kind", sorted(VERSIONED))
def test_valid_samples_embed_the_current_version(kind: str) -> None:
    model, version = VERSIONED[kind]
    for path in VALID_FILES:
        if _kind(path) == kind:
            assert json.loads(path.read_text())["schema_version"] == version, path.name
            assert model.model_validate_json(path.read_text())


@pytest.mark.parametrize("kind", sorted(VERSIONED))
def test_older_minor_and_patch_are_accepted(kind: str) -> None:
    model, _ = VERSIONED[kind]
    path = next(p for p in VALID_FILES if _kind(p) == kind)
    raw = json.loads(path.read_text())
    raw["schema_version"] = "1.0.7"
    model.model_validate(raw)


@pytest.mark.parametrize("kind", sorted(VERSIONED))
def test_unknown_major_is_refused(kind: str) -> None:
    model, _ = VERSIONED[kind]
    path = next(p for p in VALID_FILES if _kind(p) == kind)
    raw = json.loads(path.read_text())
    for bad in ("0.9.0", "2.0.0"):
        raw["schema_version"] = bad
        with pytest.raises(ValidationError, match="major version"):
            model.model_validate(raw)
