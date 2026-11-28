# WeasyPrint on macOS finds Homebrew's pango through this path (harmless elsewhere).
export DYLD_FALLBACK_LIBRARY_PATH := /opt/homebrew/lib

.PHONY: sync lint fmt test db-up db-down migrate synth ingest openapi ui-dev ui-test up down reset eval-dev eval-dev-record eval-test eval-test-record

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
	uv run synth-generate --out data/synth/v2 --n 100 --seed 7

ingest:
	uv run claims-ingest --data-dir data/synth/v2 --split dev --limit 20

openapi:
	uv run python -m claims_gateway.export_openapi > services/review_ui/openapi.json
	cd services/review_ui && npm run gen:api

ui-dev:
	cd services/review_ui && npm run dev

ui-test:
	cd services/review_ui && npm run typecheck && npm test

up:
	docker compose up --build

down:
	docker compose down

reset:
	docker compose down -v
	rm -rf data

eval-dev:
	uv run eval-extraction --split dev --mode replay

eval-dev-record:
	uv run eval-extraction --split dev --mode record

eval-test:
	uv run eval-extraction --split test --mode replay

eval-test-record:
	uv run eval-extraction --split test --mode record
