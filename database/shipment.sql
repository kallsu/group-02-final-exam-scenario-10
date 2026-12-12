CREATE TABLE IF NOT EXISTS shipment_telemetry_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    shipment_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    sensor_field TEXT NOT NULL,
    numeric_value NUMERIC NOT NULL,
    unit TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    processing_status TEXT NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_shipment_telemetry_latest
    ON shipment_telemetry_events (shipment_id, observed_at DESC);


CREATE TABLE IF NOT EXISTS shipment_raw_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    sensor_field TEXT NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_shipment_raw_run
    ON shipment_raw_events (run_id);


CREATE TABLE IF NOT EXISTS shipment_state_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    shipment_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    link_state TEXT NOT NULL
        CHECK (link_state IN ('fresh', 'stale')),
    last_state_time TIMESTAMPTZ NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_shipment_state_history
    ON shipment_state_events (shipment_id, observed_at DESC);


CREATE TABLE IF NOT EXISTS shipment_release_authorizations (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    shipment_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    destination_code TEXT NOT NULL,
    authorised_destination TEXT NOT NULL,
    role TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_shipment_release_authorizations
    ON shipment_release_authorizations (shipment_id, observed_at DESC);


-- Issue #14: door status and unexpected-opening alarm events

CREATE TABLE IF NOT EXISTS shipment_door_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    shipment_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    door_status TEXT NOT NULL
        CHECK (door_status IN ('open', 'closed')),
    arrival_authorised BOOLEAN NOT NULL,
    alarm_required BOOLEAN NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_shipment_door_latest
    ON shipment_door_events (shipment_id, observed_at DESC);


CREATE TABLE IF NOT EXISTS shipment_alarm_events (
    alarm_event_id TEXT PRIMARY KEY,
    source_event_id TEXT NOT NULL UNIQUE
        REFERENCES shipment_door_events (event_id),
    run_id TEXT NOT NULL,
    shipment_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    alarm_state TEXT NOT NULL DEFAULT 'requested',
    observed_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);