# WeasyPrint on macOS finds Homebrew's pango through this path (harmless elsewhere).
export DYLD_FALLBACK_LIBRARY_PATH := /opt/homebrew/lib

.PHONY: sync lint fmt test db-up db-down migrate synth ingest openapi ui-dev ui-test up down reset eval-dev eval-dev-record eval-test eval-test-record eval-calibration eval-thresholds eval-agent-dev-record eval-agent-test-record eval-reports eval-retrieval eval-retrieval-record eval-gate eval-routing k8s-up k8s-smoke k8s-down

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

# Keeps data/synth: the Compose seed would otherwise rebuild it inside Linux, where fonts render
# differently and the macOS-recorded eval cassettes no longer match the PDFs.
reset:
	docker compose down -v
	rm -rf data/object_store

eval-dev:
	uv run eval-extraction --split dev --mode replay

eval-dev-record:
	uv run eval-extraction --split dev --mode record

eval-test:
	uv run eval-extraction --split test --mode replay

eval-test-record:
	uv run eval-extraction --split test --mode record

eval-calibration:
	uv run eval-calibration --split dev

eval-thresholds:
	uv run eval-thresholds

eval-agent-dev-record:
	uv run eval-agent --split dev --runs 1

eval-agent-test-record:
	uv run eval-agent --split test --runs 1

# Regenerates every Phase 2b and Phase 3 report from committed cassettes and runs; no API key needed.
eval-reports:
	uv run eval-extraction --split dev --mode replay
	uv run eval-extraction --split test --mode replay
	uv run eval-calibration --split dev
	uv run eval-calibration --split test
	uv run eval-agent --split dev --report-only --prompt-version agent-v3 --report-prefix phase2b
	uv run eval-agent --split test --report-only --prompt-version agent-v3 --report-prefix phase2b
	uv run eval-thresholds
	uv run eval-retrieval --mode replay
	uv run eval-agent --split dev --report-only
	uv run eval-agent --split test --report-only
	uv run eval-routing --split dev
	uv run eval-routing --split test
	uv run eval-business-case
	uv run eval-site-numbers

eval-retrieval:
	uv run eval-retrieval --mode replay

eval-retrieval-record:
	uv run eval-retrieval --mode record

# CI eval gate: reports regenerate unchanged and meet their targets.
eval-gate: eval-reports
	git diff --exit-code evals/reports docs/site/numbers.json
	test -z "$$(git status --porcelain evals/reports docs/site)"
	uv run eval-gate

# Local Kubernetes on kind (needs kind). The UI is on http://localhost:8080.
k8s-up:
	kind create cluster --name claims --config infra/k8s/kind-config.yaml
	docker build -f Dockerfile.python -t claims-python:dev .
	docker build -t claims-ui:dev services/review_ui
	kind load docker-image claims-python:dev claims-ui:dev --name claims
	kubectl create secret generic claims-secrets --from-env-file=.env
	kubectl apply -k infra/k8s/overlays/local
	kubectl wait --for=condition=complete job/seed --timeout=600s

k8s-smoke:
	./infra/k8s/smoke.sh

k8s-down:
	kind delete cluster --name claims
