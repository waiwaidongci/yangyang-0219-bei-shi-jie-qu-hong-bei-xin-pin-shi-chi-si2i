CREATE TABLE tasting_weights (
    store TEXT NOT NULL,
    sku TEXT NOT NULL,
    measured_interest INTEGER NOT NULL,
    observed_at INTEGER NOT NULL,
    PRIMARY KEY(store,sku),
    CHECK (measured_interest BETWEEN -20 AND 20)
);
CREATE TABLE weight_changes (
    store TEXT NOT NULL,
    sku TEXT NOT NULL,
    observed_at INTEGER NOT NULL,
    measured_interest INTEGER NOT NULL,
    note TEXT NOT NULL,
    PRIMARY KEY(store,sku,observed_at)
);
CREATE INDEX weight_history_lookup ON weight_changes(store,sku,observed_at DESC);
CREATE VIEW shelf_blend AS
SELECT t.*,w.measured_interest,w.observed_at
FROM visible_trays t LEFT JOIN tasting_weights w
ON w.store=t.store AND w.sku=t.sku;
CREATE TRIGGER live_weight_monotonic BEFORE UPDATE OF observed_at ON tasting_weights
WHEN NEW.observed_at<=OLD.observed_at
BEGIN
  SELECT RAISE(ABORT,'weight cursor must advance');
END;
