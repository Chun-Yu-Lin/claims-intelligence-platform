CREATE TABLE claims (
    claim_id          TEXT PRIMARY KEY,
    policy_number     TEXT NOT NULL,
    reported_date     DATE NOT NULL,
    cat_event_code    TEXT,
    status            TEXT NOT NULL,
    attempts          INT  NOT NULL DEFAULT 0,
    lease_owner       TEXT,
    lease_expires_at  TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX claims_status_idx ON claims (status, created_at);

-- Append-only audit trail of every lifecycle transition.
CREATE TABLE claim_status_events (
    event_id     BIGSERIAL PRIMARY KEY,
    claim_id     TEXT NOT NULL REFERENCES claims (claim_id),
    from_status  TEXT,
    to_status    TEXT NOT NULL,
    actor        TEXT NOT NULL,
    reason       TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX claim_status_events_claim_idx ON claim_status_events (claim_id, event_id);
