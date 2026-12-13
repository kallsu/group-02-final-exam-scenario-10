-- Restore durable pipeline trace recording on fresh and existing databases.
CREATE TABLE IF NOT EXISTS ingestion_trace_events (
    trace_event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trace_id UUID NOT NULL,
    event_id UUID,
    stage TEXT NOT NULL,
    outcome TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    device_id TEXT,
    worker_name TEXT,
    duration_ms INTEGER,
    error_type TEXT,
    error_message TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS ix_ingestion_trace_event_id
    ON ingestion_trace_events (event_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS ix_ingestion_trace_trace_id
    ON ingestion_trace_events (trace_id, occurred_at DESC);
