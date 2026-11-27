-- Reference data (Phase 4 replaces the source with the curated lakehouse via reverse ETL).
CREATE TABLE policies (
    policy_number     TEXT PRIMARY KEY,
    insured_name      TEXT NOT NULL,
    property_address  TEXT NOT NULL,
    term_start        DATE NOT NULL,
    term_end          DATE NOT NULL,
    form              TEXT NOT NULL,
    coverage_a_limit  NUMERIC(12, 2) NOT NULL,
    deductible        NUMERIC(12, 2) NOT NULL,
    endorsements      TEXT[] NOT NULL DEFAULT '{}',
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    document_id  UUID PRIMARY KEY,
    claim_id     TEXT NOT NULL REFERENCES claims (claim_id),
    doc_type     TEXT NOT NULL,
    uri          TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    page_count   INT  NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (claim_id, sha256)
);

CREATE TABLE extraction_runs (
    run_id          UUID PRIMARY KEY,
    document_id     UUID NOT NULL REFERENCES documents (document_id),
    model           TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    run_index       INT  NOT NULL,
    output          JSONB,
    error           TEXT,
    input_tokens    INT  NOT NULL,
    output_tokens   INT  NOT NULL,
    cost_usd        NUMERIC(12, 6) NOT NULL,
    latency_ms      INT  NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (document_id, model, prompt_version, run_index)
);

-- Append-only and versioned: a reviewer correction is a new version, never an update.
CREATE TABLE extracted_fields (
    id          BIGSERIAL PRIMARY KEY,
    claim_id    TEXT NOT NULL REFERENCES claims (claim_id),
    field_name  TEXT NOT NULL,
    value       JSONB,
    agreement   DOUBLE PRECISION NOT NULL,
    run_ids     UUID[] NOT NULL DEFAULT '{}',
    version     INT  NOT NULL,
    created_by  TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (claim_id, field_name, version)
);

CREATE TABLE check_results (
    id          BIGSERIAL PRIMARY KEY,
    claim_id    TEXT NOT NULL REFERENCES claims (claim_id),
    check_id    TEXT NOT NULL,
    passed      BOOLEAN NOT NULL,
    reason      TEXT NOT NULL,
    fields      TEXT[] NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agent_recommendations (
    recommendation_id  UUID PRIMARY KEY,
    claim_id           TEXT NOT NULL REFERENCES claims (claim_id),
    route              TEXT NOT NULL,
    coverage_position  TEXT NOT NULL,
    cited_clauses      TEXT[] NOT NULL,
    rationale          TEXT NOT NULL,
    model              TEXT NOT NULL,
    prompt_version     TEXT NOT NULL,
    gate_results       JSONB NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE review_decisions (
    decision_id     UUID PRIMARY KEY,
    claim_id        TEXT NOT NULL REFERENCES claims (claim_id),
    reviewer        TEXT NOT NULL,
    action          TEXT NOT NULL,
    final_route     TEXT NOT NULL,
    final_coverage  TEXT NOT NULL,
    reason          TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tool_call_log (
    id           BIGSERIAL PRIMARY KEY,
    role         TEXT NOT NULL,
    tool         TEXT NOT NULL,
    args_sha256  TEXT NOT NULL,
    status       TEXT NOT NULL,
    latency_ms   INT  NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
