import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class ShipmentRepository:
    """Store and retrieve shipment telemetry, states, and authorizations."""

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

    def ensure_schema(self):
        """Create shipment tables and apply database migrations once."""
        roots = (
            Path(__file__).resolve().parents[2],
            Path(__file__).resolve().parents[3],
        )

        database_root = next(
            (
                root / "database"
                for root in roots
                if (root / "database" / "shipment.sql").is_file()
            ),
            None,
        )

        if database_root is None:
            raise FileNotFoundError(
                "Could not locate database/shipment.sql"
            )

        shipment_sql = database_root / "shipment.sql"
        migrations_dir = database_root / "migrations"

        if not migrations_dir.is_dir():
            raise FileNotFoundError(
                f"Database migrations directory not found: {migrations_dir}"
            )

        migration_files = sorted(migrations_dir.glob("*.sql"))

        with self._connection() as connection:
            # Create the original shipment tables first.
            connection.execute(
                shipment_sql.read_text(encoding="utf-8")
            )

            # Track migrations that have been successfully applied.
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    migration_name TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )

            for migration in migration_files:
                migration_name = migration.name

                already_applied = connection.execute(
                    """
                    SELECT 1
                    FROM schema_migrations
                    WHERE migration_name = %s
                    """,
                    (migration_name,),
                ).fetchone()

                if already_applied:
                    continue

                sql = migration.read_text(encoding="utf-8")

                # Migration files contain BEGIN/COMMIT wrappers.
                # Remove them so the migration and tracking record
                # are committed together.
                sql = "\n".join(
                    line
                    for line in sql.splitlines()
                    if line.strip().upper() not in {"BEGIN;", "COMMIT;"}
                )

                with connection.transaction():
                    connection.execute(sql)

                    connection.execute(
                        """
                        INSERT INTO schema_migrations (migration_name)
                        VALUES (%s)
                        """,
                        (migration_name,),
                    )

    # --------------------------------------------------
    # NUMERIC SHIPMENT TELEMETRY
    # --------------------------------------------------

    def insert(self, event):
        """Insert processed telemetry and prevent duplicates."""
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
            VALUES (
                %(event_id)s,
                %(run_id)s,
                %(shipment_id)s,
                %(device_id)s,
                %(sensor_field)s,
                %(numeric_value)s,
                %(unit)s,
                %(observed_at)s,
                %(processing_status)s,
                %(raw_payload)s
            )
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
        """

        values = dict(event)
        values["raw_payload"] = Jsonb(values["raw_payload"])

        with self._connection() as conn:
            result = conn.execute(query, values).fetchone()

        return result is not None

    def get_by_event_id(self, event_id):
        """Retrieve one processed numeric shipment event."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_telemetry_events
                WHERE event_id = %s
                """,
                (event_id,),
            ).fetchone()

    def history(self, shipment_id, limit=100):
        """Retrieve numeric shipment telemetry chronologically."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_telemetry_events
                WHERE shipment_id = %s
                ORDER BY observed_at ASC, received_at ASC
                LIMIT %s
                """,
                (shipment_id, limit),
            ).fetchall()

    def latest(self, shipment_id):
        """Retrieve the latest numeric shipment event."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_telemetry_events
                WHERE shipment_id = %s
                ORDER BY observed_at DESC, received_at DESC
                LIMIT 1
                """,
                (shipment_id,),
            ).fetchone()

    def latest_temperature(self, shipment_id):
        """Retrieve the newest container temperature reading."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_telemetry_events
                WHERE shipment_id = %s
                  AND sensor_field = 'container_temperature'
                ORDER BY observed_at DESC, received_at DESC
                LIMIT 1
                """,
                (shipment_id,),
            ).fetchone()

    # --------------------------------------------------
    # SHIPMENT COMMUNICATION STATE HISTORY
    # --------------------------------------------------

    def state_by_event_id(self, event_id):
        """Retrieve one shipment communication-state event."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_state_events
                WHERE event_id = %s
                """,
                (event_id,),
            ).fetchone()

    def state_history(self, shipment_id, limit=100):
        """Retrieve communication-state changes chronologically."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_state_events
                WHERE shipment_id = %s
                ORDER BY observed_at ASC, received_at ASC
                LIMIT %s
                """,
                (shipment_id, limit),
            ).fetchall()

    def latest_state(self, shipment_id):
        """Retrieve the latest reported shipment communication state."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_state_events
                WHERE shipment_id = %s
                ORDER BY observed_at DESC, received_at DESC
                LIMIT 1
                """,
                (shipment_id,),
            ).fetchone()

    # --------------------------------------------------
    # SHIPMENT RELEASE AUTHORIZATION
    # --------------------------------------------------

    def insert_release_authorization(self, event):
        """Store a shipment release-authorization event."""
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
            VALUES (
                %(event_id)s,
                %(run_id)s,
                %(shipment_id)s,
                %(device_id)s,
                %(destination_code)s,
                %(authorised_destination)s,
                %(role)s,
                %(observed_at)s,
                %(raw_payload)s
            )
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
        """

        values = {
            "event_id": event.event_id,
            "run_id": event.run_id,
            "shipment_id": event.shipment_id,
            "device_id": event.device_id,
            "destination_code": event.destination_code,
            "authorised_destination": event.authorised_destination,
            "role": event.role,
            "observed_at": event.observed_at,
            "raw_payload": Jsonb(event.raw_payload),
        }

        with self._connection() as conn:
            result = conn.execute(query, values).fetchone()

        return result is not None

    def release_authorization_by_event_id(self, event_id):
        """Retrieve one release-authorization event."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_release_authorizations
                WHERE event_id = %s
                """,
                (event_id,),
            ).fetchone()

    def release_authorization_history(self, shipment_id, limit=100):
        """Retrieve the newest shipment release-authorization events."""
        with self._connection() as conn:
            return conn.execute(
                """
                SELECT *
                FROM shipment_release_authorizations
                WHERE shipment_id = %s
                ORDER BY observed_at DESC, received_at DESC
                LIMIT %s
                """,
                (shipment_id, limit),
            ).fetchall()
