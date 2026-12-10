# Football Tactics Analyzer

[![CI](https://github.com/Mateuzas/11ANALYZER/actions/workflows/ci.yml/badge.svg)](https://github.com/Mateuzas/11ANALYZER/actions/workflows/ci.yml)

A macOS desktop app (Apple Silicon first) for semi-pro football clubs. The owner imports a match video, picks a team, and gets an interactive tactical report: formation, team shape, strengths, weaknesses, player analysis, and video clips proving every finding. Processing runs locally. The full plan is in `docs/PLAN.md`, as amended by `docs/DECISIONS.md`.

## Local setup
1. Install [Homebrew](https://brew.sh) if you do not have it.
2. `brew install uv` (uv fetches Python 3.12 itself).
3. `git clone git@github.com:Mateuzas/11ANALYZER.git && cd 11ANALYZER`
4. `make setup` (installs dependencies and the git pre-commit hook).
5. `make lint` to check code style and types.
6. `make test` to run the tests.

Dev Container: `.devcontainer/` gives a Python 3.12 + uv + Node LTS environment (lint/tests only, untested on this Mac). It is Linux, so Core ML does not run inside it. It keeps its own venv outside the repo and does not install the git hook.

Troubleshooting: if `make test` says `No module named 'pipeline'` and the repo is under `~/Desktop` or `~/Documents` (iCloud), macOS marked the venv `.pth` files hidden and Python skips them. `make setup` clears the flag; re-run it.

## Make targets
| Target | What it does |
|---|---|
| `make help` | List targets (default) |
| `make setup` | `uv sync` and install the pre-commit hook |
| `make lint` | ruff check, ruff format --check, pyright, cargo fmt and clippy, tsc and biome |
| `make format` | Auto-fix and format |
| `make test` | pytest over every workspace member, cargo test, vitest |
| `make hooks` | Run all pre-commit hooks on all files (CI runs this) |
| `make wheels` | Build wheels for every workspace member into `dist/` |
| `make eval` | Golden-set evaluation (stub, task P0-6, exits 1) |
| `make bench` | Full-match benchmark (stub, task P0-5/PF-1, exits 1) |
| `make app` | Freeze the sidecar (PyInstaller) and build the ad-hoc signed `.app` |

## Desktop app (`apps/desktop`)
Tauri + React/TypeScript shell around the frozen `pipeline` sidecar. The shell starts `pipeline serve` (a stdlib HTTP server on 127.0.0.1, random port, `GET /health`), polls health, shows a crash banner with a Restart button if the process dies, and kills the sidecar on quit.
- Prerequisites: `brew install rustup` and `rustup default stable`; Node 22+ (pnpm is fetched by corepack, no global install).
- `make app` builds `apps/desktop/src-tauri/target/release/bundle/macos/Football Tactics Analyzer.app` (ad-hoc signed, no notarization, decision D2). The bundled sidecar needs neither uv nor Python.
- Dev: `corepack pnpm --dir apps/desktop tauri dev` (runs the sidecar with `uv run pipeline serve`).
- Opening a downloaded CI build (the artifact is a zip inside a zip). Never extract with plain `unzip`: the launcher's ad-hoc signature lives in extended attributes that `unzip` drops, which breaks the signature. Use Finder or `ditto`:
  ```sh
  cd ~/Downloads
  unzip app.zip                 # outer zip from GitHub (contains only FootballTacticsAnalyzer-app.zip; safe with unzip)
  ditto -x -k FootballTacticsAnalyzer-app.zip .   # inner zip: keeps the signature
  xattr -dr com.apple.quarantine "Football Tactics Analyzer.app"
  open "Football Tactics Analyzer.app"
  ```
  The `xattr` step is needed because downloaded apps are quarantined and Gatekeeper refuses quarantined ad-hoc signed (not notarized) apps.
- `make lint` and `make test` on a Mac first create placeholder sidecar files (`make sidecar-stub`) so the Tauri crate compiles; `make app` replaces them with the real frozen sidecar. Run `make sidecar-stub` once before `pnpm tauri dev` on a fresh clone.

## CI
`.github/workflows/ci.yml` runs on every PR and every push to `main`. Job `checks` (Ubuntu) runs `make setup`, `make lint`, `make test`, `make hooks`. Job `macos-build` (Apple Silicon) runs only on pushes to `main` and manual runs (`workflow_dispatch`), not on PRs, because free macOS arm64 runners are scarce and PR jobs were being cancelled in the queue. It runs `make test` and `make wheels`, then uploads the wheels as the `wheels` artifact. CI only calls make targets, uses no secrets, and pins every action to a commit SHA (Dependabot bumps them weekly). `macos-build` also runs `make app` and uploads the zipped `.app` as the `app` artifact. On Linux, `make lint` and `make test` check only the `supervisor` crate (the Tauri crate needs WebKit to compile); the full Rust workspace is checked on macOS.

## Working with the agent team
Read `CLAUDE.md` first (rules for every agent). The lead's procedure is in [LEAD_ARCHITECT.md](LEAD_ARCHITECT.md), the first prompt is [KICKOFF_PROMPT.md](KICKOFF_PROMPT.md), and the task board is [docs/BOARD.md](docs/BOARD.md).
