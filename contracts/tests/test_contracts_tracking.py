# pyright: reportUnknownMemberType=false
# (pyarrow-stubs leave some pyarrow parameters typed Unknown; everything else stays strict.)
"""Tracking contract: row model, Parquet schema, metadata and file reader/writer."""

import json
import types
import typing
from enum import Enum
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from contracts.common import ContractError
from contracts.tracking import (
    TRACKING_ARROW_SCHEMA,
    TRACKING_VERSION,
    StageVersion,
    TrackingMeta,
    TrackingRow,
    frame_sequence_sha256,
    read_tracking,
    rows_to_table,
    stage_fingerprint,
    write_tracking,
)
from pydantic import ValidationError

VALID = Path(__file__).resolve().parents[1] / "samples" / "valid"

_ARROW_FOR_PY: dict[type, pa.DataType] = {
    int: pa.int64(),
    float: pa.float64(),
    bool: pa.bool_(),
    str: pa.string(),
}


def _expected_arrow_field(name: str, annotation: Any) -> "pa.Field[Any]":
    """Map a Pydantic field annotation to the Arrow field it must be stored as."""
    nullable = False
    if isinstance(annotation, types.UnionType) or typing.get_origin(annotation) is typing.Union:
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        assert len(args) == 1, f"{name}: only `X | None` unions are allowed in a row"
        annotation, nullable = args[0], True
    if typing.get_origin(annotation) is typing.Annotated:  # constrained types, e.g. Confidence
        annotation = typing.get_args(annotation)[0]
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        annotation = str
    return pa.field(name, _ARROW_FOR_PY[annotation], nullable=nullable)


def _rows(name: str) -> list[dict[str, Any]]:
    return json.loads((VALID / f"{name}.rows.json").read_text())


def _row(**overrides: Any) -> dict[str, Any]:
    row = _rows("tracking_predicted")[0]
    row.update(overrides)
    return row


def test_arrow_schema_agrees_with_pydantic_row_model() -> None:
    expected = pa.schema(
        [_expected_arrow_field(n, f.annotation) for n, f in TrackingRow.model_fields.items()]
    )
    assert TRACKING_ARROW_SCHEMA.remove_metadata().equals(expected), (
        f"\nArrow:    {TRACKING_ARROW_SCHEMA}\nPydantic: {expected}"
    )


def test_arrow_schema_carries_the_version() -> None:
    assert TRACKING_ARROW_SCHEMA.metadata == {b"contracts.tracking.version": b"1.0.0"}
    assert TRACKING_VERSION == "1.0.0"


@pytest.mark.parametrize(
    "name", ["tracking_predicted", "tracking_gt_soccertrack_v2", "tracking_gt_soccernet_gsr"]
)
def test_sample_rows_round_trip_through_parquet(name: str, tmp_path: Path) -> None:
    rows = [TrackingRow.model_validate(r) for r in _rows(name)]
    path = tmp_path / "tracking.parquet"
    write_tracking(rows, path)
    table = read_tracking(path)
    assert [TrackingRow.model_validate(r) for r in table.to_pylist()] == rows


def test_written_file_embeds_version(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    write_tracking([TrackingRow.model_validate(_row())], path)
    assert pq.read_schema(path).metadata[b"contracts.tracking.version"] == b"1.0.0"


def _write_raw(path: Path, schema: pa.Schema) -> None:
    rows = [TrackingRow.model_validate(_row()).model_dump(mode="json")]
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)


def test_reader_refuses_unknown_major_version(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    _write_raw(path, TRACKING_ARROW_SCHEMA.with_metadata({"contracts.tracking.version": "2.0.0"}))
    with pytest.raises(ContractError, match="major"):
        read_tracking(path)


def test_reader_refuses_file_without_version(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    _write_raw(path, TRACKING_ARROW_SCHEMA.remove_metadata())
    with pytest.raises(ContractError, match="no contracts.tracking.version"):
        read_tracking(path)


def test_reader_refuses_missing_column(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    table = pa.Table.from_pylist(
        [TrackingRow.model_validate(_row()).model_dump(mode="json")], schema=TRACKING_ARROW_SCHEMA
    ).drop_columns(["team"])
    pq.write_table(table, path)
    with pytest.raises(ContractError, match="team"):
        read_tracking(path)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"pitch_y_m": None}, "pitch_x_m and pitch_y_m"),
        ({"bbox_w": None}, "bbox"),
        ({"object_class": "referee", "team": "A"}, "team"),
        ({"object_class": "ball", "team": "B"}, "team"),
        ({"det_conf": 1.5}, "less than or equal to 1"),
        ({"pass_kind": None}, "pass_kind"),
        ({"provenance": "ground_truth", "pass_kind": "detail"}, "pass_kind"),
        ({"frame": -1}, "greater than or equal to 0"),
        ({"team": "home"}, "team"),
        ({"surprise": 1}, "Extra inputs are not permitted"),
        ({"pitch_x_m": float("inf")}, "finite number"),
        ({"pitch_y_m": float("nan")}, "finite number"),
        ({"bbox_x": float("inf")}, "finite number"),
        ({"bbox_h": float("nan")}, "finite number"),
        ({"t_s": float("inf")}, "finite number"),
        ({"t_s": float("nan")}, "finite number"),
    ],
)
def test_row_rules(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        TrackingRow.model_validate(_row(**overrides))


def test_pitch_position_may_be_missing_when_calibration_failed() -> None:
    row = TrackingRow.model_validate(_row(pitch_x_m=None, pitch_y_m=None, pitch_conf=None))
    assert row.pitch_x_m is None


def _meta(name: str = "tracking_predicted") -> dict[str, Any]:
    return json.loads((VALID / f"{name}.meta.json").read_text())


def test_pitch_defaults_to_105_by_68() -> None:
    raw = _meta()
    del raw["pitch"]
    meta = TrackingMeta.model_validate(raw)
    assert (meta.pitch.length_m, meta.pitch.width_m) == (105.0, 68.0)


def test_cache_key_depends_on_video_and_stage_versions() -> None:
    a = TrackingMeta.model_validate(_meta())
    assert a.cache_key() == TrackingMeta.model_validate(_meta()).cache_key()
    raw = _meta()
    raw["run"]["stages"]["detection"]["version"] = "9.9.9"
    assert TrackingMeta.model_validate(raw).cache_key() != a.cache_key()
    raw = _meta()
    raw["source_media"]["content_sha256"] = "f" * 64
    assert TrackingMeta.model_validate(raw).cache_key() != a.cache_key()


def test_ground_truth_meta_has_no_run_and_no_cache_key() -> None:
    meta = TrackingMeta.model_validate(_meta("tracking_gt_soccertrack_v2"))
    assert meta.run is None
    with pytest.raises(ContractError, match="ground truth"):
        meta.cache_key()


def test_meta_rejects_overlapping_periods() -> None:
    raw = _meta()
    raw["periods"][1]["start_frame"] = raw["periods"][0]["end_frame"] - 1
    with pytest.raises(ValidationError, match="periods"):
        TrackingMeta.model_validate(raw)


# --- Row key and pass kind (one pass per file; key = (frame, track_id)) --------------------


def test_writer_refuses_duplicate_frame_and_track_id(tmp_path: Path) -> None:
    row = TrackingRow.model_validate(_row())
    with pytest.raises(ContractError, match=r"duplicate \(frame, track_id\)"):
        write_tracking([row, row], tmp_path / "t.parquet")


def test_writer_refuses_mixed_pass_kinds(tmp_path: Path) -> None:
    detail = TrackingRow.model_validate(_row())
    scout = TrackingRow.model_validate(_row(frame=999, pass_kind="scout"))
    with pytest.raises(ContractError, match="one pass_kind per file"):
        write_tracking([detail, scout], tmp_path / "t.parquet")


def test_reader_refuses_duplicate_frame_and_track_id(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    row = TrackingRow.model_validate(_row()).model_dump(mode="json")
    pq.write_table(pa.Table.from_pylist([row, row], schema=TRACKING_ARROW_SCHEMA), path)
    with pytest.raises(ContractError, match=r"duplicate \(frame, track_id\)"):
        read_tracking(path)


def test_same_track_in_different_frames_is_fine() -> None:
    rows = [TrackingRow.model_validate(_row(frame=f)) for f in (0, 1, 2)]
    assert rows_to_table(rows).num_rows == 3


@pytest.mark.parametrize(
    ("provenance", "pass_kind"), [("predicted", None), ("ground_truth", "detail")]
)
def test_meta_pass_kind_matches_provenance(provenance: str, pass_kind: str | None) -> None:
    raw = _meta() if provenance == "predicted" else _meta("tracking_gt_soccertrack_v2")
    raw["pass_kind"] = pass_kind
    with pytest.raises(ValidationError, match="pass_kind"):
        TrackingMeta.model_validate(raw)


# --- Analysis stream versus source media ---------------------------------------------------


def test_period_must_end_within_the_analysis_stream() -> None:
    raw = _meta()
    raw["periods"][-1]["end_frame"] = raw["video"]["frame_count"] + 1
    with pytest.raises(ValidationError, match="frame_count"):
        TrackingMeta.model_validate(raw)


def test_ground_truth_gsr_sample_is_a_frame_sequence() -> None:
    meta = TrackingMeta.model_validate(_meta("tracking_gt_soccernet_gsr"))
    assert meta.source_media.kind == "frame_sequence"


def test_frame_sequence_hash_is_order_independent_and_content_sensitive(tmp_path: Path) -> None:
    a, b = tmp_path / "000001.jpg", tmp_path / "000002.jpg"
    a.write_bytes(b"first")
    b.write_bytes(b"second")
    h = frame_sequence_sha256([a, b])
    assert h == frame_sequence_sha256([b, a])
    assert len(h) == 64
    b.write_bytes(b"changed")
    assert frame_sequence_sha256([a, b]) != h


# --- Cache key ------------------------------------------------------------------------------


def test_cache_key_depends_on_stage_config() -> None:
    a = TrackingMeta.model_validate(_meta())
    raw = _meta()
    raw["run"]["stages"]["detection"]["config_sha256"] = "c" * 64
    assert TrackingMeta.model_validate(raw).cache_key() != a.cache_key()


class _StageVersionV1_1(StageVersion):
    """Simulates a future minor version that adds an optional field."""

    new_optional: str | None = None


def test_adding_an_unset_optional_stage_field_keeps_the_cache_key() -> None:
    old = StageVersion(version="1.0.0", model="m", model_version="1")
    new = _StageVersionV1_1(version="1.0.0", model="m", model_version="1")
    assert stage_fingerprint(new) == stage_fingerprint(old)
    changed = _StageVersionV1_1(version="1.0.0", model="m", model_version="1", new_optional="x")
    assert stage_fingerprint(changed) != stage_fingerprint(old)


# --- Review 2: cache key covers pass and analysis stream; rows match meta -------------------


def test_scout_and_detail_files_of_one_run_have_different_cache_keys() -> None:
    detail = TrackingMeta.model_validate(_meta())
    raw = _meta()
    raw["pass_kind"] = "scout"
    assert TrackingMeta.model_validate(raw).cache_key() != detail.cache_key()


@pytest.mark.parametrize(("field", "value"), [("fps", 12.5), ("width", 1280), ("height", 720)])
def test_cache_key_depends_on_the_analysis_stream(field: str, value: float) -> None:
    a = TrackingMeta.model_validate(_meta())
    raw = _meta()
    raw["video"][field] = value
    assert TrackingMeta.model_validate(raw).cache_key() != a.cache_key()


def test_writer_and_reader_check_rows_against_meta_pass_kind(tmp_path: Path) -> None:
    meta = TrackingMeta.model_validate(_meta())
    scout_raw = _meta()
    scout_raw["pass_kind"] = "scout"
    scout_meta = TrackingMeta.model_validate(scout_raw)
    rows = [TrackingRow.model_validate(_row())]  # detail rows
    path = tmp_path / "t.parquet"
    write_tracking(rows, path, meta)
    assert read_tracking(path, meta).num_rows == 1
    with pytest.raises(ContractError, match="meta.pass_kind"):
        write_tracking(rows, tmp_path / "u.parquet", scout_meta)
    with pytest.raises(ContractError, match="meta.pass_kind"):
        read_tracking(path, scout_meta)
