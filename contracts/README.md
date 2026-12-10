# contracts

The data shapes every part of the Football Tactics Analyzer reads and writes. Each one is a Pydantic v2 model with a semantic version. Changing any of them is a separate PR and needs Matas's approval.

| Contract | Version | File(s) | Python |
|---|---|---|---|
| Tracking | 1.0.0 | `<name>.parquet` plus `<name>.meta.json` | `contracts.tracking`: `TrackingRow`, `TrackingMeta`, `write_tracking`, `read_tracking` |
| Events | 1.0.0 | `events.json` | `contracts.events`: `EventsFile`, `Event` |
| Facts | 1.0.0 | `facts.json` | `contracts.facts`: `FactsFile`, `Fact`, `Claim` |

- Design and versioning rules: [docs/adr/0001](../docs/adr/0001-contract-format-and-versioning.md).
- Pitch coordinates: [docs/adr/0002](../docs/adr/0002-pitch-coordinate-system.md). The origin is the centre spot, in metres. x runs along the length (+x is the right-hand goal as seen from the main camera) and y runs across the width (+y is the far touchline).

## In plain words

**Tracking** answers "who was where, in every processed frame". Each row is one object (player, goalkeeper, referee or ball) in one frame. It holds:
- the box around it in the video picture;
- its position on the pitch in metres, left empty when the camera calibration failed;
- its team: A, B, none for referee and ball, or unknown;
- how sure the pipeline was about each of those;
- which pass produced it (scout or detail);
- whether it is a pipeline guess or a dataset's ground-truth label.

One file holds one pass, so scout and detail output are separate files. Within a file, each (frame, track id) pair appears once.

A small metadata file next to the table describes:
- the original input: a video file or a folder of frames, with its fingerprint, frame rate and size;
- the normalised stream the pipeline analysed (frame numbers count in it; seconds are the master clock);
- the pitch size, and which goal team A attacks in each half;
- the exact stage and model versions and config hashes.

The fingerprint, versions and config hashes form the cache key.

```json
{"frame": 0, "t_s": 0.0, "object_class": "player", "track_id": 7, "identity_id": 104,
 "team": "A", "jersey_number": 8, "bbox_x": 812.0, "bbox_y": 402.5, "bbox_w": 34.0, "bbox_h": 88.0,
 "pitch_x_m": -12.4, "pitch_y_m": 5.1, "det_conf": 0.91, "team_conf": 0.97, "jersey_conf": 0.62,
 "identity_conf": 0.88, "pitch_conf": 0.93, "interpolated": false, "pass_kind": "detail",
 "provenance": "predicted", "source": "pipeline"}
```

**Events** answers "what happened". Each event has:
- a stable id;
- a type: pass, shot, turnover, set piece or pressing action;
- a start and end time;
- the team, and the players involved with their role (actor, receiver, opponent);
- where it started and ended on the pitch;
- how confident the pipeline is;
- a status: detected by the pipeline, then confirmed or rejected by the coach. Reviewed events export as labelled data. An event the coach adds is stored as ground truth with source `coach`.

The file also records which tracking run its track ids belong to (that run's cache key).

```json
{"event_id": "ev_000002", "type": "turnover", "subtype": null, "start_s": 75.4, "end_s": 75.4,
 "team": "A", "players": [{"role": "actor", "track_id": 9, "identity_id": 106},
                          {"role": "opponent", "track_id": 14, "identity_id": null}],
 "start_location": {"x_m": 18.2, "y_m": -20.0}, "end_location": null,
 "confidence": 0.66, "status": "confirmed", "provenance": "predicted", "source": "pipeline"}
```

**Facts** are the numbers the report is allowed to talk about. Each fact has:
- a stable id;
- a metric name, a value and a unit;
- what it is about: a team, a player, a phase of play and/or a pitch zone;
- the time range it covers;
- its evidence: the event ids and video clip times that prove it.

The file records which tracking run and which events file it was computed from, and `FactsFile.check_inputs` verifies both. The LLM never measures anything. Every sentence it writes is a `Claim` that cites one or more fact ids, and `FactsFile.unknown_citations(claims)` lets CI reject a citation that does not exist.

```json
{"fact_id": "f_team_a_turnovers_zone_14", "metric": "turnovers", "value": 14, "unit": "count",
 "scope": {"team": "A", "player": null, "phase": "in_possession",
           "zone": {"label": "zone_14", "x_min_m": 17.5, "x_max_m": 35.0, "y_min_m": -11.3, "y_max_m": 11.3}},
 "time_range": {"start_s": 0.0, "end_s": 2700.0},
 "evidence": {"event_ids": ["ev_000001", "ev_000002"],
              "clips": [{"start_s": 60.0, "end_s": 66.0}, {"start_s": 73.0, "end_s": 79.0}]}}
```

## Working with the contracts
- Regenerate the JSON Schema after any model change: `uv run python -m contracts.schemas`, then commit `contracts/schemas/`. `make test` fails if you forget.
- Samples are in `samples/valid/` and `samples/invalid/`. Every invalid sample must have a reason listed in `tests/test_contracts_samples.py`.
- Adding a contract (e.g. the report view model, U-2): new module, register it in `contracts.schemas.SCHEMA_MODELS`, add samples.
