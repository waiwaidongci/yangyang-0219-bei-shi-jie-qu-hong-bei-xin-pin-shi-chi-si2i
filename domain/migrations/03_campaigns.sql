CREATE TABLE campaigns (
    campaign TEXT PRIMARY KEY,
    store TEXT NOT NULL,
    day INTEGER NOT NULL,
    opens INTEGER NOT NULL,
    closes INTEGER NOT NULL,
    quota INTEGER NOT NULL,
    minimum_samples INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    paused INTEGER NOT NULL DEFAULT 0,
    UNIQUE(store,day),
    CHECK (opens<closes),
    CHECK (quota>0),
    CHECK (minimum_samples BETWEEN 0 AND quota),
    CHECK (paused IN (0,1))
);
CREATE TABLE tasting_policies (
    campaign TEXT NOT NULL REFERENCES campaigns(campaign),
    revision INTEGER NOT NULL,
    quota INTEGER NOT NULL,
    minimum_samples INTEGER NOT NULL,
    paused INTEGER NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(campaign,revision)
);
CREATE TABLE tasting_counters (
    campaign TEXT PRIMARY KEY REFERENCES campaigns(campaign),
    allocated INTEGER NOT NULL DEFAULT 0,
    samples INTEGER NOT NULL DEFAULT 0,
    CHECK (allocated>=0 AND samples BETWEEN 0 AND allocated)
);
CREATE INDEX campaign_day_calendar ON campaigns(store,opens,closes,day);
CREATE TRIGGER counters_within_quota BEFORE UPDATE OF allocated ON tasting_counters
WHEN NEW.allocated>(SELECT quota FROM campaigns WHERE campaign=NEW.campaign)
BEGIN
  SELECT RAISE(ABORT,'campaign quota exceeded');
END;
