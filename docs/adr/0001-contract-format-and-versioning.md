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
- Full Pydantic validation of a 3-million-row match is slow, so `read_tracking` checks only the version and the Arrow schema. Row-level validation is for converters (P0-6), tests and debugging. If row rules must be enforced on full matches, P1 tasks should add a vectorised check (e.g. pyarrow compute), not per-row Pydantic.
