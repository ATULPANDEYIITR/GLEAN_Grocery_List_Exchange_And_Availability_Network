CREATE TABLE IF NOT EXISTS entities (
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(kind, id)
);

CREATE INDEX IF NOT EXISTS idx_entities_kind_owner_created
    ON entities(kind, owner_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_entities_kind_created
    ON entities(kind, created_at DESC);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    metadata TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_actor_created
    ON audit_events(actor_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_resource_created
    ON audit_events(resource_type, resource_id, created_at DESC);
