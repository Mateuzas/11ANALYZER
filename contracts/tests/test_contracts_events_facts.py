"""Events and facts contracts: rules beyond plain field types, and citation checks."""

import json
from pathlib import Path
from typing import Any

import pytest
from contracts.events import EventsFile
from contracts.facts import Claim, FactsFile
from pydantic import ValidationError

VALID = Path(__file__).resolve().parents[1] / "samples" / "valid"


def _load(name: str) -> dict[str, Any]:
    return json.loads((VALID / name).read_text())


def test_event_players_need_a_track_or_identity_id() -> None:
    raw = _load("events.json")
    raw["events"][0]["players"][0] = {"role": "actor"}
    with pytest.raises(ValidationError, match="track_id or identity_id"):
        EventsFile.model_validate(raw)


def test_event_status_must_be_known() -> None:
    raw = _load("events.json")
    raw["events"][0]["status"] = "maybe"
    with pytest.raises(ValidationError, match="status"):
        EventsFile.model_validate(raw)


def test_coach_corrections_are_exportable() -> None:
    events = EventsFile.model_validate(_load("events.json"))
    reviewed = events.reviewed()
    assert reviewed, "sample should hold at least one coach-reviewed event"
    assert {e.status for e in reviewed} <= {"confirmed", "rejected"}


def test_facts_lookup_by_id() -> None:
    facts = FactsFile.model_validate(_load("facts.json"))
    first = facts.facts[0]
    assert facts.get(first.fact_id) == first
    with pytest.raises(KeyError):
        facts.get("f_does_not_exist")


def test_claim_must_cite_at_least_one_fact() -> None:
    with pytest.raises(ValidationError, match="at least 1 item"):
        Claim.model_validate({"text": "We press high.", "fact_ids": []})


def test_unknown_citations_are_reported() -> None:
    facts = FactsFile.model_validate(_load("facts.json"))
    good = Claim(text="ok", fact_ids=[facts.facts[0].fact_id])
    bad = Claim(text="made up", fact_ids=["f_does_not_exist"])
    assert facts.unknown_citations([good, bad]) == {"f_does_not_exist"}


def test_fact_evidence_must_point_at_real_events() -> None:
    facts = FactsFile.model_validate(_load("facts.json"))
    events = EventsFile.model_validate(_load("events.json"))
    assert facts.missing_evidence_events(events) == set()
    raw = _load("events.json")
    raw["events"] = raw["events"][1:]
    assert facts.missing_evidence_events(EventsFile.model_validate(raw)) != set()


def test_zone_bounds_must_be_ordered() -> None:
    raw = _load("facts.json")
    zone = next(f["scope"]["zone"] for f in raw["facts"] if f["scope"].get("zone"))
    zone["x_min_m"], zone["x_max_m"] = zone["x_max_m"], zone["x_min_m"]
    with pytest.raises(ValidationError, match="x_min_m"):
        FactsFile.model_validate(raw)
