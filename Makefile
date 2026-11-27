# WeasyPrint on macOS finds Homebrew's pango through this path (harmless elsewhere).
export DYLD_FALLBACK_LIBRARY_PATH := /opt/homebrew/lib

.PHONY: sync lint fmt test db-up db-down migrate synth ingest

sync:
	uv sync --all-packages

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest

db-up:
	docker compose up -d --wait postgres

db-down:
	docker compose down

migrate:
	uv run claims-migrate

synth:
	uv run synth-generate --out data/synth/v1 --n 20 --seed 7

ingest:
	uv run claims-ingest --data-dir data/synth/v1
