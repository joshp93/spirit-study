CREATE TABLE IF NOT EXISTS entry (
    entry_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    owner TEXT,
    lease_expires_at TEXT,
    parent_id TEXT,
    author_agent TEXT NOT NULL,
    model_profile TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (kind IN ('question', 'finding', 'consultation', 'decision')),
    CHECK (status IN ('open', 'investigating', 'resolved', 'abandoned'))
);

CREATE INDEX IF NOT EXISTS idx_entry_kind_status
    ON entry (kind, status);
CREATE INDEX IF NOT EXISTS idx_entry_parent
    ON entry (parent_id);
CREATE INDEX IF NOT EXISTS idx_entry_run
    ON entry (run_id, created_at);
