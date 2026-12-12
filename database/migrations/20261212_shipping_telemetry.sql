BEGIN;

-- Remove old smart-home metric constraints.
ALTER TABLE telemetry_events
    DROP CONSTRAINT IF EXISTS telemetry_events_metric_check;

ALTER TABLE telemetry_events
    DROP CONSTRAINT IF EXISTS telemetry_events_check;

ALTER TABLE telemetry_events
    DROP CONSTRAINT IF EXISTS telemetry_events_value_type_check;

-- Allow refrigerated-shipment metrics.
ALTER TABLE telemetry_events
    ADD CONSTRAINT telemetry_events_metric_check
    CHECK (
        metric IN (
            'temperature',
            'humidity',
            'door',
            'communication'
        )
    ) NOT VALID;

-- Enforce the correct value type for each metric.
ALTER TABLE telemetry_events
    ADD CONSTRAINT telemetry_events_value_type_check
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
    ) NOT VALID;

COMMIT;