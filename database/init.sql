CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id      UUID PRIMARY KEY,
    device_id     TEXT NOT NULL,

    metric        TEXT NOT NULL
                  CHECK (
                      metric IN (
                          'temperature',
                          'humidity',
                          'door',
                          'communication'
                      )
                  ),

    observed_at   TIMESTAMPTZ NOT NULL,
    received_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    numeric_value NUMERIC,
    boolean_value BOOLEAN,
    unit          TEXT,

    raw_event     JSONB NOT NULL,

    CONSTRAINT telemetry_events_value_type_check
    CHECK (
        (
            metric IN ('temperature', 'humidity')
            AND numeric_value IS NOT NULL
            AND boolean_value IS NULL
        )
        OR
        (
            metric IN ('door', 'communication')
            AND numeric_value IS NULL
            AND boolean_value IS NOT NULL
        )
    )
);

CREATE INDEX IF NOT EXISTS ix_telemetry_device_metric_time
    ON telemetry_events (device_id, metric, observed_at DESC);