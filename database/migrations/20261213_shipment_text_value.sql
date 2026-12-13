-- Align processed shipment storage with the ingestion event transformer.
-- Destination codes are text; temperature and humidity remain numeric.
ALTER TABLE shipment_telemetry_events
    ADD COLUMN IF NOT EXISTS text_value TEXT;

ALTER TABLE shipment_telemetry_events
    ALTER COLUMN numeric_value DROP NOT NULL;

ALTER TABLE shipment_telemetry_events
    ADD CONSTRAINT shipment_telemetry_value_type_check CHECK (
        (sensor_field = 'destination_code'
         AND text_value IS NOT NULL AND numeric_value IS NULL)
        OR
        (sensor_field <> 'destination_code'
         AND numeric_value IS NOT NULL AND text_value IS NULL)
    ) NOT VALID;
