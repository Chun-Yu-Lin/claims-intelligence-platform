.PHONY: sync lint fmt test db-up db-down migrate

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
