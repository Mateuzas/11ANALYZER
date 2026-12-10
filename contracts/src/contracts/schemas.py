"""JSON Schema export. Regenerate after any model change:

    uv run python -m contracts.schemas

A contract test fails if the committed files in contracts/schemas/ are out of date.
To add a schema (e.g. the report view model, task U-2), add it to SCHEMA_MODELS.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from contracts.events import EVENTS_VERSION, EventsFile
from contracts.facts import FACTS_VERSION, FactsFile
from contracts.tracking import TRACKING_VERSION, TrackingMeta, TrackingRow

# name -> (model, contract version). The major version is part of the file name.
SCHEMA_MODELS: dict[str, tuple[type[BaseModel], str]] = {
    "tracking_row": (TrackingRow, TRACKING_VERSION),
    "tracking_meta": (TrackingMeta, TRACKING_VERSION),
    "events": (EventsFile, EVENTS_VERSION),
    "facts": (FactsFile, FACTS_VERSION),
}

SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"


def schema_filename(name: str) -> str:
    major = SCHEMA_MODELS[name][1].split(".")[0]
    return f"{name}.v{major}.schema.json"


def render_json_schema(name: str) -> str:
    model, version = SCHEMA_MODELS[name]
    doc = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"contracts/schemas/{schema_filename(name)}",
        "x-contract-version": version,
        **model.model_json_schema(mode="validation"),
    }
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def main() -> None:
    SCHEMAS_DIR.mkdir(exist_ok=True)
    for name in SCHEMA_MODELS:
        (SCHEMAS_DIR / schema_filename(name)).write_text(render_json_schema(name))
        print(f"wrote {schema_filename(name)}")


if __name__ == "__main__":
    main()
