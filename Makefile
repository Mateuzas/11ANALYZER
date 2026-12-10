.DEFAULT_GOAL := help
.PHONY: help setup lint format test hooks wheels eval bench app

# pnpm via corepack: no global install (version pinned by packageManager in package.json).
export COREPACK_ENABLE_DOWNLOAD_PROMPT := 0
PNPM := corepack pnpm --dir apps/desktop
TAURI := apps/desktop/src-tauri
# The Tauri crate needs WebKit to compile; only the supervisor crate (no Tauri) is checked on Linux CI.
CARGO_PKGS := $(if $(filter Darwin,$(shell uname)),--workspace,-p supervisor)

help: ## Show this help
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

setup: ## Install Python deps and the git pre-commit hook
	uv sync
	@# macOS (iCloud-synced folders) can flag .pth files hidden; Python then skips them.
	@if [ "$$(uname)" = Darwin ]; then chflags -R nohidden .venv; fi
	uv run pre-commit install

lint: ## ruff, pyright, then clippy + rustfmt and tsc + biome for the desktop app
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	cargo fmt --manifest-path $(TAURI)/Cargo.toml --all --check
	cargo clippy --manifest-path $(TAURI)/Cargo.toml $(CARGO_PKGS) --all-targets -- -D warnings
	$(PNPM) install --frozen-lockfile
	$(PNPM) lint

format: ## Auto-fix lint issues and format code
	uv run ruff check --fix .
	uv run ruff format .

test: ## pytest over every workspace member, cargo test, vitest
	uv run pytest
	cargo test --manifest-path $(TAURI)/Cargo.toml $(CARGO_PKGS)
	$(PNPM) install --frozen-lockfile
	$(PNPM) test

hooks: ## Run every pre-commit hook on all files (what CI runs)
	uv run pre-commit run --all-files

wheels: ## Build wheels for every workspace member into dist/
	uv build --all-packages

eval: ## Golden-set evaluation (not implemented yet)
	@echo "not implemented yet: see task P0-6"; exit 1

bench: ## Sustained full-match benchmark (not implemented yet)
	@echo "not implemented yet: see task P0-5/PF-1"; exit 1

app: ## Freeze the sidecar, build the ad-hoc signed .app (Apple Silicon Mac only)
	sh apps/desktop/scripts/build-sidecar.sh
	$(PNPM) install --frozen-lockfile
	$(PNPM) tauri build --bundles app
	@echo "App: $(TAURI)/target/release/bundle/macos/Football Tactics Analyzer.app"
