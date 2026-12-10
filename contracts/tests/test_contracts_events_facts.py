"""Events and facts contracts: rules beyond plain field types, and citation checks."""

import json
from pathlib import Path
from typing import Any

import pytest
from contracts.common import ContractError
from contracts.events import EventsFile
from contracts.facts import Claim, FactsFile
from contracts.tracking import TrackingMeta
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


def _meta() -> TrackingMeta:
    return TrackingMeta.model_validate(_load("tracking_predicted.meta.json"))


# --- Which tracking run (and events file) the ids refer to -----------------------------------


def test_predicted_events_need_the_tracking_cache_key() -> None:
    raw = _load("events.json")
    raw["tracking_cache_key"] = None
    with pytest.raises(ValidationError, match="tracking_cache_key"):
        EventsFile.model_validate(raw)


def test_ground_truth_events_have_no_cache_key_and_only_ground_truth_events() -> None:
    raw = _load("events.json")
    raw["provenance"] = "ground_truth"
    with pytest.raises(ValidationError, match="tracking_cache_key"):
        EventsFile.model_validate(raw)
    raw["tracking_cache_key"] = None
    with pytest.raises(ValidationError, match="ground truth"):
        EventsFile.model_validate(raw)


def test_coach_added_event_lives_in_a_predicted_file() -> None:
    events = EventsFile.model_validate(_load("events.json"))
    coach = [e for e in events.events if e.source == "coach"]
    assert coach and all(e.provenance == "ground_truth" and e.status == "confirmed" for e in coach)


def test_events_match_their_tracking_run() -> None:
    events = EventsFile.model_validate(_load("events.json"))
    events.check_against(_meta())
    raw = _load("events.json")
    raw["tracking_cache_key"] = "0" * 64
    with pytest.raises(ContractError, match="tracking_cache_key"):
        EventsFile.model_validate(raw).check_against(_meta())


def test_predicted_facts_need_the_tracking_cache_key() -> None:
    raw = _load("facts.json")
    raw["tracking_cache_key"] = None
    with pytest.raises(ValidationError, match="tracking_cache_key"):
        FactsFile.model_validate(raw)


def test_facts_citing_events_must_name_the_events_file() -> None:
    raw = _load("facts.json")
    raw["events_sha256"] = None
    with pytest.raises(ValidationError, match="events_sha256"):
        FactsFile.model_validate(raw)


def test_sample_facts_events_and_tracking_are_consistent() -> None:
    facts = FactsFile.model_validate(_load("facts.json"))
    facts.check_inputs(EventsFile.model_validate(_load("events.json")), _meta())


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("events_sha256", "e" * 64, "events_sha256"),
        ("tracking_cache_key", "e" * 64, "tracking_cache_key"),
        ("video_sha256", "e" * 64, "video_sha256"),
    ],
)
def test_inconsistent_inputs_are_caught(field: str, value: str, message: str) -> None:
    raw = _load("facts.json")
    raw[field] = value
    facts = FactsFile.model_validate(raw)
    with pytest.raises(ContractError, match=message):
        facts.check_inputs(EventsFile.model_validate(_load("events.json")), _meta())


def test_events_hash_ignores_formatting_but_not_content() -> None:
    events = EventsFile.model_validate(_load("events.json"))
    again = EventsFile.model_validate_json(json.dumps(_load("events.json"), indent=None))
    assert events.content_sha256() == again.content_sha256()
    raw = _load("events.json")
    raw["events"][0]["status"] = "rejected"
    assert EventsFile.model_validate(raw).content_sha256() != events.content_sha256()


# --- Fact values keep their JSON type --------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "kind"), [(True, bool), (14, int), (38.2, float), ("4-3-3", str)]
)
def test_fact_value_keeps_its_type(value: object, kind: type) -> None:
    raw = _load("facts.json")
    raw["facts"][0]["value"] = value
    fact = FactsFile.model_validate_json(json.dumps(raw)).facts[0]
    assert type(fact.value) is kind


class _EventsFileV1_1(EventsFile):
    """Simulates a future minor version that adds an optional field."""

    review_note: str | None = None


def test_events_hash_ignores_unset_optional_fields() -> None:
    raw = _load("events.json")
    old = EventsFile.model_validate(raw)
    new = _EventsFileV1_1.model_validate(raw)
    assert new.content_sha256() == old.content_sha256()
    changed = _EventsFileV1_1.model_validate({**raw, "review_note": "x"})
    assert changed.content_sha256() != old.content_sha256()
