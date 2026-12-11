CREATE TABLE vouchers (
    voucher TEXT PRIMARY KEY,
    campaign TEXT NOT NULL REFERENCES campaigns(campaign),
    guest TEXT NOT NULL REFERENCES tasters(guest),
    tray TEXT NOT NULL REFERENCES trays(tray),
    at INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    campaign_revision INTEGER NOT NULL,
    tray_revision INTEGER NOT NULL,
    taste_revision INTEGER NOT NULL,
    sample INTEGER NOT NULL,
    state TEXT NOT NULL,
    UNIQUE(campaign,guest),
    CHECK (at<expires),
    CHECK (sample IN (0,1)),
    CHECK (state IN ('held','redeemed','declined'))
);
CREATE TABLE voucher_checks (
    voucher TEXT PRIMARY KEY REFERENCES vouchers(voucher),
    at INTEGER NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT,
    CHECK (decision IN ('redeemed','declined')),
    CHECK ((decision='redeemed')=(reason IS NULL))
);
CREATE INDEX voucher_campaign_time ON vouchers(campaign,at,state);
CREATE INDEX voucher_tray_state ON vouchers(tray,state,expires);
