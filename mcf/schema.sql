-- Additive, restart-safe migration. Existing orders are never enrolled retroactively.
CREATE TABLE IF NOT EXISTS mcf_mappings(
    scope TEXT NOT NULL, variant TEXT NOT NULL, permit TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 0, checked INTEGER, verified INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(scope,variant)
);
CREATE TABLE IF NOT EXISTS mcf_orders(
    order_id TEXT PRIMARY KEY REFERENCES orders(id), scope TEXT NOT NULL,
    ref TEXT UNIQUE NOT NULL, lines TEXT NOT NULL, fee INTEGER NOT NULL,
    phase TEXT NOT NULL DEFAULT 'awaiting', remote TEXT, cancel INTEGER NOT NULL DEFAULT 0,
    shipments TEXT NOT NULL DEFAULT '[]', last_sync INTEGER, misses INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS mcf_jobs(
    scope TEXT NOT NULL, kind TEXT NOT NULL, target TEXT NOT NULL, due INTEGER,
    lease TEXT, until_time INTEGER, attempts INTEGER NOT NULL DEFAULT 0, error TEXT,
    PRIMARY KEY(scope,kind,target)
);
CREATE INDEX IF NOT EXISTS mcf_due ON mcf_jobs(scope,due);
-- A reviewed estimate is valid once, in its own environment and for its exact destination.
-- No delivery details or raw bearer tokens are stored in this table.
CREATE TABLE IF NOT EXISTS mcf_quotes(
    key_hash TEXT PRIMARY KEY, snapshot TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS mcf_expiry ON mcf_quotes(expires);
CREATE TABLE IF NOT EXISTS mcf_checkouts(
    key_hash TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS mcf_log(
    id INTEGER PRIMARY KEY, scope TEXT NOT NULL, target TEXT NOT NULL, event TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS mcf_mail(
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL, state TEXT NOT NULL, sent INTEGER
);
CREATE TABLE IF NOT EXISTS mcf_mock(
    ref TEXT PRIMARY KEY, items TEXT NOT NULL, step INTEGER NOT NULL, created TEXT NOT NULL
);
