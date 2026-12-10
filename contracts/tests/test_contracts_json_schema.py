"""Committed JSON Schema files must match what the Pydantic models generate."""

import json
from pathlib import Path

import pytest

from contracts.schemas import SCHEMA_MODELS, render_json_schema, schema_filename

SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas"


@pytest.mark.parametrize("name", sorted(SCHEMA_MODELS))
def test_committed_json_schema_is_up_to_date(name: str) -> None:
    path = SCHEMAS_DIR / schema_filename(name)
    assert path.exists(), f"{path.name} missing: run `uv run python -m contracts.schemas`"
    assert path.read_text() == render_json_schema(name), (
        f"{path.name} is stale: run `uv run python -m contracts.schemas` and commit the result"
    )


def test_no_orphan_schema_files() -> None:
    committed = {p.name for p in SCHEMAS_DIR.glob("*.json")}
    assert committed == {schema_filename(n) for n in SCHEMA_MODELS}


@pytest.mark.parametrize("name", ["tracking_meta", "events", "facts"])
def test_json_schema_pins_the_major_version(name: str) -> None:
    doc = json.loads(render_json_schema(name))
    assert doc["properties"]["schema_version"]["pattern"] == r"^1\.[0-9]+\.[0-9]+$"
    assert "schema_version" in doc["required"]


def test_schema_files_are_valid_json_with_title() -> None:
    for name in SCHEMA_MODELS:
        doc = json.loads(render_json_schema(name))
        assert doc["title"]
        assert doc["$id"].endswith(schema_filename(name))
