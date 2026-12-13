CREATE TABLE ingestion_trace_events (
    trace_event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trace_id       UUID NOT NULL,
    event_id       UUID,
    stage          TEXT NOT NULL
                   CHECK (stage IN (
                       'mqtt_received',
                       'message_validated',
                       'message_rejected',
                       'queue_enqueued',
                       'queue_enqueue_failed',
                       'transform_started',
                       'transform_succeeded',
                       'transform_failed',
                       'database_write_started',
                       'database_inserted',
                       'database_duplicate',
                       'database_write_failed'
                   )),
    outcome        TEXT NOT NULL
                   CHECK (outcome IN (
                       'started',
                       'succeeded',
                       'rejected',
                       'duplicate',
                       'failed'
                   )),
    occurred_at    TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    device_id      TEXT,
    worker_name    TEXT,
    duration_ms    BIGINT CHECK (duration_ms IS NULL OR duration_ms >= 0),
    error_type     TEXT,
    error_message  TEXT,
    details        JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX ix_ingestion_trace_event_time
    ON ingestion_trace_events (event_id, occurred_at);

CREATE INDEX ix_ingestion_trace_id_time
    ON ingestion_trace_events (trace_id, occurred_at);


CREATE TABLE telemetry_events (
    event_id      UUID PRIMARY KEY,
    device_id     TEXT NOT NULL,
    metric        TEXT NOT NULL
                  CHECK (metric IN ('temperature', 'pm25', 'smoke', 'leak')),
    observed_at   TIMESTAMPTZ NOT NULL,
    received_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    numeric_value NUMERIC,
    boolean_value BOOLEAN,
    unit          TEXT,
    raw_event     JSONB NOT NULL,

    CHECK (
        (
            metric IN ('temperature', 'pm25')
            AND numeric_value IS NOT NULL
            AND boolean_value IS NULL
        )
        OR
        (
            metric IN ('smoke', 'leak')
            AND numeric_value IS NULL
            AND boolean_value IS NOT NULL
        )
    )
);

CREATE INDEX ix_telemetry_device_metric_time
    ON telemetry_events (device_id, metric, observed_at DESC);

CREATE TABLE IF NOT EXISTS device_registrations (
    device_id TEXT PRIMARY KEY,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Shipment processed telemetry storage (Member 3)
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

-- Independent raw shipment event storage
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

-- Shipment communication state history (Member 3)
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

-- Shipment release authorization events (Member 3)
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
