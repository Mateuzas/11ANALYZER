.DEFAULT_GOAL := help
.PHONY: help setup lint format test hooks wheels eval bench app

help: ## Show this help
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

setup: ## Install Python deps and the git pre-commit hook
	uv sync
	@# macOS (iCloud-synced folders) can flag .pth files hidden; Python then skips them.
	@if [ "$$(uname)" = Darwin ]; then chflags -R nohidden .venv; fi
	uv run pre-commit install

lint: ## ruff check, ruff format --check, pyright
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright

format: ## Auto-fix lint issues and format code
	uv run ruff check --fix .
	uv run ruff format .

test: ## Run pytest over every workspace member
	uv run pytest

hooks: ## Run every pre-commit hook on all files (what CI runs)
	uv run pre-commit run --all-files

wheels: ## Build wheels for every workspace member into dist/
	uv build --all-packages

eval: ## Golden-set evaluation (not implemented yet)
	@echo "not implemented yet: see task P0-6"; exit 1

bench: ## Sustained full-match benchmark (not implemented yet)
	@echo "not implemented yet: see task P0-5/PF-1"; exit 1

app: ## Build the Mac app (not implemented yet)
	@echo "not implemented yet: see task P0-4"; exit 1
