BEGIN;

ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS dispatch_lease_until TIMESTAMPTZ;

ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS ix_shipment_alarm_recovery
    ON shipment_alarm_events (dispatch_lease_until, created_at)
    WHERE alarm_state IN ('requested', 'dispatching', 'pending');

COMMIT;
