CREATE TABLE trays (
    tray TEXT PRIMARY KEY,
    store TEXT NOT NULL,
    sku TEXT NOT NULL,
    category TEXT NOT NULL,
    baked_at INTEGER NOT NULL,
    starts_at INTEGER NOT NULL,
    use_by INTEGER NOT NULL,
    available_units INTEGER NOT NULL,
    status TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    CHECK (status IN ('sample','regular','withdrawn')),
    CHECK (baked_at<=starts_at AND starts_at<use_by),
    CHECK (available_units>=0),
    CHECK (revision>=1)
);
CREATE TABLE tray_history (
    tray TEXT NOT NULL REFERENCES trays(tray),
    revision INTEGER NOT NULL,
    at INTEGER NOT NULL,
    reason TEXT NOT NULL,
    old_use_by INTEGER,
    new_use_by INTEGER NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY(tray,revision)
);
CREATE INDEX tray_service_windows ON trays(store,starts_at,use_by,tray) WHERE status!='withdrawn';
CREATE INDEX tray_history_day ON tray_history(at,tray,revision);
CREATE VIEW visible_trays AS
SELECT tray,sku,store,category,starts_at,use_by,status,revision,available_units
FROM trays WHERE status!='withdrawn' AND available_units>0;
CREATE INDEX trays_by_expiry ON trays(store,use_by,starts_at)
WHERE available_units>0 AND status!='withdrawn';
