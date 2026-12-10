-- Freight Control Tower - schema
-- SQLite syntax. Works in SQL Server / PostgreSQL with minor type changes.

DROP TABLE IF EXISTS load_events;
DROP TABLE IF EXISTS loads;
DROP TABLE IF EXISTS inventory;
DROP TABLE IF EXISTS lanes;
DROP TABLE IF EXISTS skus;
DROP TABLE IF EXISTS carriers;
DROP TABLE IF EXISTS dcs;

CREATE TABLE dcs (
    dc_id    TEXT PRIMARY KEY,
    dc_name  TEXT NOT NULL,
    city     TEXT,
    state    TEXT
);

CREATE TABLE carriers (
    carrier_id             TEXT PRIMARY KEY,
    carrier_name           TEXT NOT NULL,
    mode                   TEXT CHECK (mode IN ('FTL','LTL','IMDL')),
    contract_rate_per_mile REAL
);

CREATE TABLE lanes (
    lane_id      TEXT PRIMARY KEY,
    origin_city  TEXT,
    origin_state TEXT,
    dest_dc_id   TEXT REFERENCES dcs(dc_id),
    miles        INTEGER
);

CREATE TABLE skus (
    sku         TEXT PRIMARY KEY,
    description TEXT,
    category    TEXT,
    unit_cost   REAL
);

CREATE TABLE loads (
    load_id             TEXT PRIMARY KEY,
    po_number           TEXT,
    lane_id             TEXT REFERENCES lanes(lane_id),
    carrier_id          TEXT REFERENCES carriers(carrier_id),
    mode                TEXT,
    sku                 TEXT REFERENCES skus(sku),
    units               INTEGER,
    pallets             INTEGER,
    pickup_ts           TEXT,   -- 'YYYY-MM-DD HH:MM'
    planned_delivery_ts TEXT,
    actual_delivery_ts  TEXT,   -- NULL until delivered
    status              TEXT CHECK (status IN ('Scheduled','In Transit','Delivered')),
    tender_rejections   INTEGER DEFAULT 0,
    detention_minutes   INTEGER DEFAULT 0,
    freight_value       REAL,
    linehaul_cost       REAL,
    detention_cost      REAL,
    weather_flag        INTEGER DEFAULT 0
);

CREATE TABLE load_events (
    event_id   INTEGER PRIMARY KEY,
    load_id    TEXT REFERENCES loads(load_id),
    event_ts   TEXT,
    event_type TEXT,
    detail     TEXT
);

CREATE TABLE inventory (
    snapshot_date    TEXT,
    dc_id            TEXT REFERENCES dcs(dc_id),
    sku              TEXT REFERENCES skus(sku),
    on_hand_units    INTEGER,
    avg_daily_demand INTEGER,
    inbound_units    INTEGER,
    inbound_eta      TEXT,
    PRIMARY KEY (snapshot_date, dc_id, sku)
);
