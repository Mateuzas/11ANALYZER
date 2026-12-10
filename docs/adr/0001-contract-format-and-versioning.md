# ADR 0001: Contract format and versioning policy

**Status:** proposed (task P0-2, awaiting Matas's approval) · **Date:** 10 Dec 2026

## Context
Every pipeline stage, analytics function, eval script and the report depend on the same data. Many agents build in parallel, so the shapes must be fixed, versioned and machine-checked. The TypeScript UI will later generate types from them. Golden-set ground truth (SoccerNet GSR, SoccerTrack v2, decision D4) must be stored in the same format as predictions so one eval script compares them.

## Options considered
1. **Pydantic v2 models as the single source; JSON Schema generated from them; Parquet schema written by hand and tested against the row model.**
2. JSON Schema files as the source, Python models generated (datamodel-codegen). Extra tool, worse Python ergonomics, custom rules (e.g. "pitch x and y both set or both null") cannot be expressed cleanly.
3. Arrow/Parquet schema as the source for everything. Does not fit the nested events/facts JSON.

## Decision
Option 1.

- **Package:** `contracts/` is a uv workspace member, import name `contracts`, depending only on `pydantic` v2 and `pyarrow`.
- **Formats:**
  - Tracking: Parquet table (`TrackingRow`, one row per object per processed frame) plus a sidecar `<name>.meta.json` (`TrackingMeta`).
  - Events: one JSON file (`EventsFile`).
  - Facts: one JSON file (`FactsFile`).
- **Strict models:** unknown fields are rejected (`extra="forbid"`), so typos never pass silently. Models are frozen.
- **JSON Schema:** `uv run python -m contracts.schemas` writes `contracts/schemas/<name>.v<major>.schema.json`. They are committed. A test fails if a committed file differs from what the models generate.
- **Parquet schema:** `TRACKING_ARROW_SCHEMA` is written by hand (readable, explicit types). A test derives the expected Arrow schema from the `TrackingRow` field annotations (int → int64, float → float64, bool → bool, str/enum → string, `X | None` → nullable) and fails on any difference in name, order, type or nullability.

### Versioning
- Each contract (`tracking`, `events`, `facts`) has its own semantic version, `MAJOR.MINOR.PATCH`, starting at `1.0.0`.
- The version is embedded in every file: `schema_version` in each JSON file (including the tracking meta), and the key `contracts.tracking.version` in the Parquet key-value metadata.
- **Major** (breaking): removing or renaming a field or column, changing its type or unit, making an optional field required, tightening a rule so that old valid files fail, changing an enum value's meaning, or changing the coordinate system.
- **Minor** (additive): adding an optional field or nullable column, adding an enum value, loosening a rule.
- **Patch:** descriptions, examples and docs only; the data shape is unchanged.
- **Reader rule:**
  - A reader accepts a file when the major version is the same and the file's minor version is no newer than its own; patch is ignored.
  - An unknown major is refused with an error naming both versions.
  - A newer minor is also refused, with "upgrade the contracts package". Strict models cannot safely ignore fields they do not know, so failing loudly beats a confusing "extra field" error.
  - Old files with a lower minor version still load. That is what the cache needs.
- When a minor version adds a Parquet column, `read_tracking` must fill it with nulls for older files. That code lands with the first minor bump, not before (YAGNI).
- Every schema change is its own PR, needs Matas's approval (CLAUDE.md rule 2), and includes a migration note and the list of affected tasks.

### Data semantics (settled in review 1; changing any of these later is a major version)

**Tracking files**
- **One pass per file.** A tracking file holds the output of exactly one pass. Scout output and detail output are separate files. `TrackingMeta.pass_kind` names the pass; every row carries the same value, and ground truth has null in both places.
- **Row key.** The row key is `(frame, track_id)`. It is unique within a file, across all segments of that pass. If per-segment tracker runs (S-3) restart their ids, stitching must renumber them before writing.
- **Where the rules are enforced.**
  - `rows_to_table`, `write_tracking` and `read_tracking` enforce the row key and the single `pass_kind`, with vectorised pyarrow checks. Given the file's meta (optional argument), they also check that the rows' `pass_kind` equals `meta.pass_kind`.
  - A single `TrackingRow` cannot see other rows, so it does not check them.
- **Frames and time.**
  - `TrackingMeta.video` describes the **normalised analysis stream** that ingest produces: fps, resolution and frame count.
  - `frame` indexes that stream at `video.fps`. `t_s` is the canonical time.
  - Image boxes are in the analysis stream's pixels.
  - `TrackingMeta.periods` must end within `video.frame_count`.
- **Source media.** `TrackingMeta.source_media` describes the original input:
  - `kind`: `video_file` or `frame_sequence`;
  - `content_sha256`;
  - the source fps (nominal or average if the frame rate varies) and resolution;
  - container and codec, if known.
- **`content_sha256`:**
  - For a `video_file`, it is the SHA-256 of the file bytes.
  - For a `frame_sequence` (e.g. a SoccerNet GSR JPEG folder), it is `contracts.tracking.frame_sequence_sha256`: SHA-256 over one line `<file name>\t<sha256 of the file bytes>\n` per frame, sorted by file name. Only the file name counts, not the folder path.
- **No NaN or infinity** in any float, in any contract (`allow_inf_nan=False` on the shared base model).

**Cache key**
- `TrackingMeta.cache_key()` is the SHA-256 of:
  - `source_media.content_sha256`;
  - `pass_kind`, so the scout and detail files of one run have different keys, and a `tracking_cache_key` names exactly one file's track ids;
  - the analysis stream's fps, width and height (`video`), so the key does not depend on ingest setting `config_sha256`;
  - for each stage: its version, model, model version, and `config_sha256` (a hash of the stage's config or policy file, e.g. S-3's per-segment fps policy).
- Each stage is hashed with `model_dump(exclude_none=True)`. A minor version that adds an optional `StageVersion` field therefore does not change existing keys while the field is unset.
- `pipeline_version` is left out, so a release that changes no stage keeps the cache.

**Which run ids refer to**
- `EventsFile` and `FactsFile` carry `provenance` and `tracking_cache_key`: the cache key of the tracking run whose `track_id`s they use. It is required for predicted files and null for ground truth. A ground-truth events file holds only ground-truth events.
- `FactsFile.events_sha256` is `EventsFile.content_sha256()`, a SHA-256 of the events file's canonical JSON with unset (None) fields left out. It is not a hash of the file bytes, so formatting does not matter, and a minor version that adds an optional field keeps the hash of unchanged content. It is required when any fact cites event ids.
- Any change to the events, including a coach's review, changes the hash, so facts must be recomputed after a review. Analytics is cheap to re-run.
- `EventsFile.check_against(tracking_meta)` and `FactsFile.check_inputs(events, tracking_meta)` check everything that can be checked across files:
  - the video hash;
  - the tracking cache key;
  - the events hash;
  - that every evidence event id exists.

**Coach review (P2-5)**
- The coach sets `status` to `confirmed` or `rejected`.
- A missed event the coach adds is stored in the predicted events file with `provenance=ground_truth`, `source=coach`, `status=confirmed` and `confidence=null`.
- Relabelling or retiming an event is a future optional `review` object on `Event` (old type and time, coach's new values, timestamp). That is a minor version, added when P2-5 needs it.

**Fact values** keep their JSON type: booleans stay booleans, integers stay integers. They are never coerced (`StrictBool | StrictInt | StrictFloat | StrictStr`).

**Rule for every content hash in the package:** hash `model_dump(exclude_none=True)` (or the JSON equivalent), never a dump that includes unset optional fields.

### Samples
- Valid and invalid samples live in `contracts/samples/{valid,invalid}/`. Every valid sample must validate. Every invalid sample must be rejected, and for its own stated reason.
- Tracking samples are stored as JSON rows (`*.rows.json`) plus `*.meta.json`. The tests write the rows to Parquet with `write_tracking` and read them back. Parquet files are git-ignored repo-wide (`*.parquet`, decision D3), and readable JSON is easier to review.
- The invalid Parquet cases (no version, unknown major, missing column) are built inside the tests.

### Extension points
- **Report view model (task U-2):** add a module in `contracts/`, register it in `contracts.schemas.SCHEMA_MODELS`, and add its samples. The JSON Schema and sample tests then cover it automatically. `contracts.facts.Claim` (text plus at least one fact id) is the building block U-2 should embed for every LLM-written sentence.
- **Segment labels (scout pass, task S-2):** deliberately not defined yet. Add them as a new contract when S-2 needs them, with their own ADR.

## Consequences
- One place to change a shape. CI catches stale JSON Schema and Arrow/Pydantic drift.
- `pyarrow-stubs` is added to the root dev group so pyright strict can check pyarrow code. The stubs still leave a few pyarrow parameters typed `Unknown`, so the two files that call pyarrow disable only `reportUnknownMemberType`.
- Wiring the new member touched more of the root `pyproject.toml` than the member list alone:
  - the workspace member and source;
  - the dev group (`contracts`, `pyarrow-stubs`);
  - pyright `include`;
  - pytest `testpaths`, so that `make test` collects the contract tests.
- Full Pydantic validation of a 3-million-row match is slow, so `read_tracking` checks only:
  - the version;
  - the Arrow schema;
  - the file-level rules (row key, single `pass_kind`), which are vectorised.

  Per-row rules (e.g. pitch x/y both set or both null) are checked by `TrackingRow` in converters (P0-6), tests and debugging. If they must be enforced on full matches, P1 tasks should add vectorised checks the same way, not per-row Pydantic.
