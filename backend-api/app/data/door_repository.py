import os

import psycopg
from psycopg.rows import dict_row


class DoorRepository:
    """Read door events and the alarm events they generated."""

    def __init__(self, database_url=None):
        self.url = database_url or os.getenv(
            "DATABASE_URL",
            "postgresql://postgres:postgres@postgres:5432/postgres",
        )

    def _connection(self):
        return psycopg.connect(
            self.url,
            row_factory=dict_row,
            connect_timeout=5,
        )

    def door_history(self, shipment_id, limit=100):
        """Return door events newest first, with any linked alarm event."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT d.event_id,
                       d.shipment_id,
                       d.device_id,
                       d.door_status,
                       d.arrival_authorised,
                       d.alarm_required,
                       d.observed_at,
                       a.alarm_event_id,
                       a.alarm_state
                FROM shipment_door_events d
                LEFT JOIN shipment_alarm_events a
                       ON a.source_event_id = d.event_id
                WHERE d.shipment_id = %s
                ORDER BY d.observed_at DESC, d.received_at DESC
                LIMIT %s
                """,
                (shipment_id, limit),
            ).fetchall()