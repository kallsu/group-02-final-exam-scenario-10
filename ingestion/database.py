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
                raw_payload,
                text_value
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
            event.get("text_value"),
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

        sensor_field = raw.get("sensor_field")

        if not sensor_field:
            if "authorised_destination" in raw or "destination_code" in raw:
                sensor_field = "destination_code"
            elif "link_state" in raw:
                sensor_field = "link_state"
            elif "door_status" in raw:
                sensor_field = "door_status"
            elif "container_temperature_deg_c" in raw:
                sensor_field = "container_temperature"
            elif "container_humidity_pct_rh" in raw:
                sensor_field = "container_humidity"
            else:
                raise ValueError("Unknown shipment sensor field")

        values = (
            raw["event_id"],
            raw["run_id"],
            raw["device_id"],
            sensor_field,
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
        
    def insert_shipment_door(self, event):
        """Store a door event and, when needed, its alarm event atomically."""
        door_query = """
            INSERT INTO shipment_door_events (
                event_id, run_id, shipment_id, device_id, door_status,
                arrival_authorised, alarm_required, observed_at, raw_payload
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
        """

        alarm_query = """
            INSERT INTO shipment_alarm_events (
                alarm_event_id, source_event_id, run_id, shipment_id,
                device_id, reason, alarm_state, observed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_event_id) DO NOTHING
        """

        with self.pool.connection() as conn:
            result = conn.execute(
                door_query,
                (
                    event.event_id,
                    event.run_id,
                    event.shipment_id,
                    event.device_id,
                    event.door_status,
                    event.arrival_authorised,
                    event.alarm_required,
                    event.observed_at,
                    Jsonb(event.raw_payload),
                ),
            )
            inserted = result.rowcount == 1

            if inserted and event.alarm_required:
                conn.execute(
                    alarm_query,
                    (
                        f"alarm-{event.event_id}",
                        event.event_id,
                        event.run_id,
                        event.shipment_id,
                        event.device_id,
                        "unexpected_door_open",
                        "requested",
                        event.observed_at,
                    ),
                )

        return inserted