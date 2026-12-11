import json
import logging

from psycopg.types.json import Jsonb


class Database:
    """Persist telemetry and shipment events using a shared pool."""

    def __init__(self, pool):
        self.pool = pool
        self.logger = logging.getLogger("ingestion")

    def record_stage(self, row):
        """Log every stage and attempt to persist it."""
        level = (
            logging.WARNING
            if row["outcome"] in ("rejected", "duplicate")
            else logging.ERROR
            if row["outcome"] == "failed"
            else logging.INFO
        )

        self.logger.log(
            level,
            json.dumps({
                k: str(v) if v is not None else None
                for k, v in row.items()
                if k != "details"
            })
        )

        try:
            with self.pool.connection() as conn:
                conn.execute(
                    """
                    INSERT INTO ingestion_trace_events (
                        trace_id, event_id, stage, outcome,
                        occurred_at, device_id, worker_name,
                        duration_ms, error_type, error_message, details
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        row["trace_id"],
                        row["event_id"],
                        row["stage"],
                        row["outcome"],
                        row["occurred_at"],
                        row["device_id"],
                        row["worker_name"],
                        row["duration_ms"],
                        row["error_type"],
                        row["error_message"],
                        Jsonb(row["details"]),
                    )
                )

        except Exception as exc:
            self.logger.error(
                "Trace persistence unavailable at stage %s (%s)",
                row["stage"],
                type(exc).__name__,
            )

    def insert(self, event):
        """Commit one IoT reading and prevent duplicate event IDs."""
        columns = (
            "event_id, device_id, metric, observed_at, "
            "numeric_value, boolean_value, unit, raw_event"
        )

        values = [
            event.event_id,
            event.device_id,
            event.metric,
            event.observed_at,
            event.numeric_value,
            event.boolean_value,
            event.unit,
            Jsonb(event.raw_event),
        ]

        if event.received_at is not None:
            columns += ", received_at"
            values.append(event.received_at)

        placeholders = ",".join(["%s"] * len(values))

        with self.pool.connection() as conn:
            result = conn.execute(
                f"""
                INSERT INTO telemetry_events ({columns})
                VALUES ({placeholders})
                ON CONFLICT (event_id) DO NOTHING
                """,
                values,
            )
            inserted = result.rowcount == 1

        return inserted

    def insert_shipment(self, event):
        """Store processed numeric shipment telemetry."""
        query = """
            INSERT INTO shipment_telemetry_events (
                event_id,
                run_id,
                shipment_id,
                device_id,
                sensor_field,
                numeric_value,
                unit,
                observed_at,
                processing_status,
                raw_payload
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
        """

        values = (
            event["event_id"],
            event["run_id"],
            event["shipment_id"],
            event["device_id"],
            event["sensor_field"],
            event["numeric_value"],
            event["unit"],
            event["observed_at"],
            event["processing_status"],
            Jsonb(event["raw_payload"]),
        )

        with self.pool.connection() as conn:
            result = conn.execute(query, values)
            return result.rowcount == 1

    def insert_shipment_raw(self, raw):
        """Persist the original shipment event independently."""
        query = """
            INSERT INTO shipment_raw_events (
                event_id,
                run_id,
                device_id,
                sensor_field,
                raw_payload
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
        """

        values = (
            raw["event_id"],
            raw["run_id"],
            raw["device_id"],
            raw.get("sensor_field", "link_state"),
            Jsonb(raw),
        )

        with self.pool.connection() as conn:
            result = conn.execute(query, values).fetchone()

        return result is not None

    def insert_shipment_state(self, event):
        """Store processed shipment communication-state events."""
        query = """
            INSERT INTO shipment_state_events (
                event_id,
                run_id,
                shipment_id,
                device_id,
                link_state,
                last_state_time,
                observed_at,
                raw_payload
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
        """

        values = (
            event.event_id,
            event.run_id,
            event.shipment_id,
            event.device_id,
            event.link_state,
            event.last_state_time,
            event.observed_at,
            Jsonb(event.raw_payload),
        )

        with self.pool.connection() as conn:
            result = conn.execute(query, values)
            return result.rowcount == 1

    def insert_shipment_release(self, event):
        """Store shipment release-authorization events."""
        query = """
            INSERT INTO shipment_release_authorizations (
                event_id,
                run_id,
                shipment_id,
                device_id,
                destination_code,
                authorised_destination,
                role,
                observed_at,
                raw_payload
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
        """

        values = (
            event.event_id,
            event.run_id,
            event.shipment_id,
            event.device_id,
            event.destination_code,
            event.authorised_destination,
            event.role,
            event.observed_at,
            Jsonb(event.raw_payload),
        )

        with self.pool.connection() as conn:
            result = conn.execute(query, values)
            return result.rowcount == 1
