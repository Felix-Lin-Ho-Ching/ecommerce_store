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
