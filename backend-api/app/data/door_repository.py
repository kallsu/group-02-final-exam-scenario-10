"""Read door events and manage persistent door-alarm dispatch."""
import os
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row


class DoorRepository:
    """Store and retrieve door events and dispatch their alarm commands."""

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
                       a.alarm_state,
                       a.command_id,
                       a.dispatch_attempts,
                       a.command_requested_at,
                       a.confirmed_at,
                       a.last_error
                FROM shipment_door_events d
                LEFT JOIN shipment_alarm_events a
                       ON a.source_event_id = d.event_id
                WHERE d.shipment_id = %s
                ORDER BY d.observed_at DESC, d.received_at DESC
                LIMIT %s
                """,
                (shipment_id, limit),
            ).fetchall()

    def claim_alarm(self, lease_seconds=30):
        """Atomically claim one alarm, reusing its persistent command ID."""
        with self._connection() as conn:
            alarm = conn.execute(
                """
                SELECT *
                FROM shipment_alarm_events
                WHERE alarm_state IN ('requested', 'dispatching', 'pending')
                  AND (
                      dispatch_lease_until IS NULL
                      OR dispatch_lease_until < now()
                  )
                ORDER BY created_at ASC
                LIMIT 1
                FOR UPDATE SKIP LOCKED
                """
            ).fetchone()

            if alarm is None:
                return None

            command_id = alarm["command_id"] or uuid4()

            return conn.execute(
                """
                UPDATE shipment_alarm_events
                SET alarm_state = 'dispatching',
                    command_id = %s,
                    dispatch_attempts = dispatch_attempts + 1,
                    command_requested_at = COALESCE(
                        command_requested_at, now()
                    ),
                    dispatch_lease_until =
                        now() + (%s * interval '1 second'),
                    updated_at = now(),
                    last_error = NULL
                WHERE alarm_event_id = %s
                RETURNING *
                """,
                (
                    command_id,
                    lease_seconds,
                    alarm["alarm_event_id"],
                ),
            ).fetchone()

    def mark_alarm_pending(self, alarm_event_id, command_id):
        """Record successful MQTT publication, awaiting live confirmation."""
        with self._connection() as conn:
            result = conn.execute(
                """
                UPDATE shipment_alarm_events
                SET alarm_state = 'pending',
                    updated_at = now()
                WHERE alarm_event_id = %s
                  AND command_id = %s
                  AND alarm_state = 'dispatching'
                """,
                (alarm_event_id, command_id),
            )
            return result.rowcount == 1

    def mark_alarm_confirmed(self, alarm_event_id, command_id):
        """Record matching live confirmation from the physical actuator."""
        with self._connection() as conn:
            result = conn.execute(
                """
                UPDATE shipment_alarm_events
                SET alarm_state = 'confirmed',
                    confirmed_at = now(),
                    dispatch_lease_until = NULL,
                    last_error = NULL,
                    updated_at = now()
                WHERE alarm_event_id = %s
                  AND command_id = %s
                  AND alarm_state IN ('dispatching', 'pending')
                """,
                (alarm_event_id, command_id),
            )
            return result.rowcount == 1

    def release_alarm_for_retry(self, alarm_event_id, command_id, error):
        """Release a failed dispatch for retry without replacing its UUID."""
        with self._connection() as conn:
            result = conn.execute(
                """
                UPDATE shipment_alarm_events
                SET alarm_state = 'requested',
                    dispatch_lease_until = NULL,
                    last_error = %s,
                    updated_at = now()
                WHERE alarm_event_id = %s
                  AND command_id = %s
                  AND alarm_state IN ('dispatching', 'pending')
                """,
                (str(error)[:1000], alarm_event_id, command_id),
            )
            return result.rowcount == 1

    def pending_alarm_commands(self):
        """Return alarms awaiting confirmation after publication."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_alarm_events
                WHERE alarm_state IN ('dispatching', 'pending')
                  AND command_id IS NOT NULL
                ORDER BY created_at ASC
                """
            ).fetchall()
