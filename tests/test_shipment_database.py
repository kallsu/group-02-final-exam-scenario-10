
import unittest
from unittest.mock import MagicMock

from psycopg.types.json import Jsonb

from ingestion.database import Database


class ShipmentDatabaseTests(unittest.TestCase):

    def setUp(self):
        self.pool = MagicMock()
        self.connection = MagicMock()

        self.pool.connection.return_value.__enter__.return_value = (
            self.connection
        )
        self.pool.connection.return_value.__exit__.return_value = False

        self.database = Database(self.pool)

        self.event = {
            "event_id": "s10-trace-01",
            "run_id": "synthetic-run-01",
            "shipment_id": "SHIP-01",
            "device_id": "SHIP-01",
            "sensor_field": "container_temperature",
            "numeric_value": 10,
            "unit": "deg C",
            "observed_at": "2026-11-25T12:01:00Z",
            "processing_status": "refrigeration_required",
            "raw_payload": {
                "event_id": "s10-trace-01",
                "value": 10,
                "unit": "deg C",
            },
        }

    # --------------------------------------------------
    # NUMERIC SHIPMENT TELEMETRY
    # --------------------------------------------------

    def test_insert_shipment_event(self):
        self.connection.execute.return_value.rowcount = 1

        result = self.database.insert_shipment(self.event)

        self.assertTrue(result)

        query, values = self.connection.execute.call_args.args

        self.assertIn("shipment_telemetry_events", query)
        self.assertIn("ON CONFLICT (event_id) DO NOTHING", query)

        self.assertEqual(values[:9], (
            "s10-trace-01",
            "synthetic-run-01",
            "SHIP-01",
            "SHIP-01",
            "container_temperature",
            10,
            "deg C",
            "2026-11-25T12:01:00Z",
            "refrigeration_required",
        ))

        self.assertIsInstance(values[9], Jsonb)

    def test_duplicate_shipment_event(self):
        self.connection.execute.return_value.rowcount = 0

        result = self.database.insert_shipment(self.event)

        self.assertFalse(result)

    # --------------------------------------------------
    # RAW SHIPMENT EVENT STORAGE
    # --------------------------------------------------

    def test_insert_shipment_raw_event(self):
        raw = {
            "event_id": "s10-rule-09",
            "run_id": "synthetic-run-01",
            "device_id": "SHIP-01",
            "timestamp": "2026-11-25T12:00:00Z",
            "link_state": "stale",
        }

        self.connection.execute.return_value.fetchone.return_value = {
            "event_id": "s10-rule-09"
        }

        result = self.database.insert_shipment_raw(raw)

        self.assertTrue(result)

        query, values = self.connection.execute.call_args.args

        self.assertIn("shipment_raw_events", query)
        self.assertIn("ON CONFLICT (event_id) DO NOTHING", query)
        self.assertEqual(values[:4], (
            "s10-rule-09",
            "synthetic-run-01",
            "SHIP-01",
            "link_state",
        ))
        self.assertIsInstance(values[4], Jsonb)

    # --------------------------------------------------
    # SHIPMENT COMMUNICATION STATE
    # --------------------------------------------------

    def test_insert_shipment_state(self):
        event = MagicMock()
        event.event_id = "s10-rule-09"
        event.run_id = "synthetic-run-01"
        event.shipment_id = "SHIP-01"
        event.device_id = "SHIP-01"
        event.link_state = "stale"
        event.last_state_time = "2026-11-25T12:00:00Z"
        event.observed_at = "2026-11-25T12:00:00Z"
        event.raw_payload = {
            "event_id": "s10-rule-09",
            "link_state": "stale",
        }

        self.connection.execute.return_value.rowcount = 1

        result = self.database.insert_shipment_state(event)

        self.assertTrue(result)

        query, values = self.connection.execute.call_args.args

        self.assertIn("shipment_state_events", query)
        self.assertIn("ON CONFLICT (event_id) DO NOTHING", query)

        self.assertEqual(values[:7], (
            "s10-rule-09",
            "synthetic-run-01",
            "SHIP-01",
            "SHIP-01",
            "stale",
            "2026-11-25T12:00:00Z",
            "2026-11-25T12:00:00Z",
        ))

        self.assertIsInstance(values[7], Jsonb)

    def test_duplicate_shipment_state(self):
        event = MagicMock()
        event.event_id = "s10-rule-09"
        event.run_id = "synthetic-run-01"
        event.shipment_id = "SHIP-01"
        event.device_id = "SHIP-01"
        event.link_state = "stale"
        event.last_state_time = "2026-11-25T12:00:00Z"
        event.observed_at = "2026-11-25T12:00:00Z"
        event.raw_payload = {}

        self.connection.execute.return_value.rowcount = 0

        result = self.database.insert_shipment_state(event)

        self.assertFalse(result)

    # --------------------------------------------------
    # SHIPMENT RELEASE AUTHORIZATION
    # --------------------------------------------------

    def test_insert_shipment_release_authorization(self):
        event = MagicMock()
        event.event_id = "s10-rule-08"
        event.run_id = "synthetic-run-01"
        event.shipment_id = "SHIP-01"
        event.device_id = "SHIP-01"
        event.destination_code = "D-01"
        event.authorised_destination = "D-01"
        event.role = "operator"
        event.observed_at = "2026-11-25T12:08:00Z"
        event.raw_payload = {
            "event_id": "s10-rule-08",
            "destination_code": "D-01",
            "authorised_destination": "D-01",
            "role": "operator",
        }

        self.connection.execute.return_value.rowcount = 1

        result = self.database.insert_shipment_release(event)

        self.assertTrue(result)

        query, values = self.connection.execute.call_args.args

        self.assertIn("shipment_release_authorizations", query)
        self.assertIn("ON CONFLICT (event_id) DO NOTHING", query)

        self.assertEqual(values[:8], (
            "s10-rule-08",
            "synthetic-run-01",
            "SHIP-01",
            "SHIP-01",
            "D-01",
            "D-01",
            "operator",
            "2026-11-25T12:08:00Z",
        ))

        self.assertIsInstance(values[8], Jsonb)

    def test_duplicate_shipment_release_authorization(self):
        event = MagicMock()
        event.event_id = "s10-rule-08"
        event.run_id = "synthetic-run-01"
        event.shipment_id = "SHIP-01"
        event.device_id = "SHIP-01"
        event.destination_code = "D-01"
        event.authorised_destination = "D-01"
        event.role = "operator"
        event.observed_at = "2026-11-25T12:08:00Z"
        event.raw_payload = {}

        self.connection.execute.return_value.rowcount = 0

        result = self.database.insert_shipment_release(event)

        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
