-- Applied inside the server's startup transaction. Version 1 is the original design.
CREATE TABLE IF NOT EXISTS cms_versions (
    id INTEGER PRIMARY KEY,
    document TEXT NOT NULL CHECK(json_valid(document)),
    action TEXT NOT NULL,
    source INTEGER REFERENCES cms_versions(id),
    editor TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS cms_state (
    id INTEGER PRIMARY KEY CHECK(id=1),
    revision INTEGER NOT NULL,
    draft INTEGER NOT NULL REFERENCES cms_versions(id),
    applied INTEGER NOT NULL REFERENCES cms_versions(id)
);
CREATE TABLE IF NOT EXISTS cms_media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    alt TEXT NOT NULL,
    rights TEXT NOT NULL CHECK(rights IN ('unverified','demo','owned','licensed')),
    provenance TEXT NOT NULL,
    licence TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    photo BLOB NOT NULL,
    thumb BLOB NOT NULL,
    uploader TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS cms_usage (
    version INTEGER NOT NULL REFERENCES cms_versions(id),
    media INTEGER NOT NULL REFERENCES cms_media(id) ON DELETE RESTRICT,
    slot TEXT NOT NULL,
    visible INTEGER NOT NULL CHECK(visible IN (0,1)),
    PRIMARY KEY(version, slot)
);
CREATE INDEX IF NOT EXISTS cms_usage_by_media ON cms_usage(media,version);

-- Slugs are permanently owned by a stable page ID. Resolve directly to the current publication.
CREATE TABLE IF NOT EXISTS cms_paths (
    slug TEXT PRIMARY KEY,
    page_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cms_reviews (
    session_hash TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL,
    revision INTEGER NOT NULL,
    version INTEGER NOT NULL,
    expires INTEGER NOT NULL
);

-- Do not expose historic demo listings backed by bundled artwork on live databases.
CREATE VIEW IF NOT EXISTS storefront_products AS
SELECT * FROM products WHERE active=1 AND
    ((SELECT mode FROM instance_mode WHERE id=1)='demo' OR image LIKE '/product-photos/%');

-- Keep thumbnails and licensing data in the existing versioned media library.
CREATE TABLE IF NOT EXISTS cms_clips (
    media INTEGER PRIMARY KEY REFERENCES cms_media(id) ON DELETE CASCADE,
    data BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS cms_schedule (
    id INTEGER PRIMARY KEY,
    source INTEGER NOT NULL REFERENCES cms_versions(id),
    baseline INTEGER NOT NULL REFERENCES cms_versions(id),
    page TEXT NOT NULL,
    due INTEGER NOT NULL,
    actor TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Pending','Cancelled','Published','Blocked')),
    result INTEGER REFERENCES cms_versions(id),
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS cms_schedule_due ON cms_schedule(status,due);

-- A private crash-recovery copy is independent of version history.
CREATE TABLE IF NOT EXISTS cms_recovery (
    workspace TEXT PRIMARY KEY,
    draft INTEGER NOT NULL,
    document TEXT NOT NULL CHECK(json_valid(document)),
    expires INTEGER NOT NULL
);
