CREATE TABLE tasters (
    guest TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    access INTEGER NOT NULL,
    explore INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    CHECK (access IN (0,1)),
    CHECK (explore IN (0,1)),
    CHECK (revision>=1)
);
CREATE TABLE taste_bans (
    guest TEXT NOT NULL REFERENCES tasters(guest),
    sku TEXT NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY(guest,sku),
    CHECK (revision>=1)
);
CREATE TABLE taste_history (
    guest TEXT NOT NULL REFERENCES tasters(guest),
    revision INTEGER NOT NULL,
    category TEXT NOT NULL,
    enabled INTEGER NOT NULL,
    new_ban TEXT,
    PRIMARY KEY(guest,revision),
    CHECK (enabled IN (0,1))
);
CREATE TABLE return_notes (
    note TEXT PRIMARY KEY,
    guest TEXT NOT NULL REFERENCES tasters(guest),
    sku TEXT NOT NULL,
    at INTEGER NOT NULL,
    interest INTEGER NOT NULL,
    CHECK (interest BETWEEN -1 AND 1),
    UNIQUE(guest,sku,at)
);
CREATE INDEX latest_return_by_guest ON return_notes(guest,sku,at DESC);
CREATE INDEX notes_by_observation ON return_notes(guest,at,sku);
CREATE INDEX bans_by_revision ON taste_bans(guest,revision);
CREATE INDEX taste_changes_by_category ON taste_history(category,guest,revision);
