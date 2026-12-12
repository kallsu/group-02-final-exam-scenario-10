BEGIN;

-- Persistent command correlation for the physical door alarm.
ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS command_id UUID;

-- Number of dispatch attempts, including retries.
ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS dispatch_attempts INTEGER NOT NULL DEFAULT 0;

-- Track when the command was requested and when activation was confirmed.
ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS command_requested_at TIMESTAMPTZ;

ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ;

-- Preserve safe diagnostic information when dispatch fails.
ALTER TABLE shipment_alarm_events
    ADD COLUMN IF NOT EXISTS last_error TEXT;

-- A command ID must identify at most one alarm command.
CREATE UNIQUE INDEX IF NOT EXISTS
    ux_shipment_alarm_command_id
ON shipment_alarm_events (command_id)
WHERE command_id IS NOT NULL;

-- Efficiently find alarms requiring dispatch or recovery.
CREATE INDEX IF NOT EXISTS
    ix_shipment_alarm_dispatch
ON shipment_alarm_events (created_at)
WHERE alarm_state IN ('requested', 'dispatching', 'pending');

COMMIT;
