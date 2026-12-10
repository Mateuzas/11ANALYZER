# Football Tactics Analyzer: project rules for every agent

## What we are building
A macOS desktop app (Apple Silicon first; Matas's M4 MacBook Air is the reference machine) for semi-pro football clubs. The owner imports a match video, picks a team, and gets an interactive tactical report: formation, team shape, strengths, weaknesses, player analysis, and video clips proving every finding. Processing runs locally by default. A paid cloud plan with rented NVIDIA GPUs is an optional speed-up (Phase 3). Accuracy is validated on semi-pro footage AND professional footage.

The full plan, with every task id, acceptance criterion and dependency, is `docs/PLAN.md`. It is the source of truth, as amended by `docs/DECISIONS.md` (local only, no cloud for now; no paid Apple Developer account; public repo, so never commit footage, datasets, weights or secrets; public datasets as golden sets). Where the two disagree, `docs/DECISIONS.md` wins. If anything else disagrees, stop and ask Matas.

## Non-negotiable engineering rules
1. **One pipeline package.** `pipeline/` has one entry point and pluggable inference backends (Core ML on Mac, CUDA/TensorRT in the cloud). Never write a second implementation of a stage.
2. **Contracts first.** Every stage reads and writes the versioned schemas in `contracts/`. A schema change is its own PR and needs Matas's approval.
3. **Two-pass pipeline.** Scout pass labels segments; detail pass spends compute per segment (see "Speed and accuracy" in the plan). Opponent possession is labelled, never deleted.
4. **The LLM only writes, never measures.** Report text is generated from the computed facts JSON, and every claim cites a fact id. CI rejects uncited claims.
5. **Evidence or it isn't done.** Every task ends with test output and golden-set metrics against its acceptance criteria.
6. **Reuse before writing (ponytail rule).** Use existing libraries, built-ins and repo code (FFmpeg, Core ML, ONNX Runtime, `contracts/`) before writing new code. The ponytail plugin is installed for this.
7. **Performance is a feature.** Never make a stage slower than its budget in `perf/budgets.yaml`. Log every performance change in `perf/LOG.md`, with time and accuracy.
8. **No secrets in the repo.** Signing certificates, API keys and cloud credentials live in the secret manager / CI secrets only.

## Repo layout
`apps/desktop` (Tauri + React/TS) · `pipeline/` (Python, one package per stage) · `analytics/` · `contracts/` · `services/cloud` (Phase 3) · `infra/` · `perf/` · `docs/`

## Commands
Run from the repo root (Python via uv, Python 3.12):
- `make setup`: `uv sync` and install the pre-commit hook
- `make lint`: ruff check, ruff format --check, pyright (strict on `pipeline` and `analytics`); cargo fmt --check and clippy; tsc and biome for `apps/desktop`
- `make format`: auto-fix and format
- `make test`: pytest over every workspace member; cargo test (sidecar supervisor); vitest (desktop UI)
- `make hooks`: run all pre-commit hooks on all files (CI runs this)
- `make wheels`: build wheels for every workspace member into `dist/`
- `make eval` (golden sets, P0-6), `make bench` (sustained full-match benchmark, P0-5/PF-1): stubs that exit 1 with `not implemented yet` until their task lands
- `make app`: freeze the pipeline sidecar with PyInstaller, then build the ad-hoc signed `.app` (Apple Silicon Mac, needs rustup; pnpm runs through corepack)

## Branches and PRs
One task = one branch = one PR. Branch name: `<task-id>-<short-slug>` (e.g. `p1-4-detection-tracking`). The PR title starts with the task id. The PR body uses the report template in `docs/agents/REPORT_TEMPLATE.md`.

## Human gate: always ask Matas before merging
- Any change in `contracts/`
- The U-1 design prototype
- The end of each phase (a written phase summary)
- Anything touching code signing, notarization, secrets, billing, or cloud spend
- Any merge to the `release` branch
- Using Claude Fable 5.2 for a task
