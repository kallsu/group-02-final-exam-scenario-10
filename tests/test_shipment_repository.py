
import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend-api"),
)

from app.data.shipment_repository import ShipmentRepository
from psycopg.types.json import Jsonb


class ShipmentRepositoryTests(unittest.TestCase):

    def setUp(self):
        self.repository = ShipmentRepository("postgresql://test")

        self.connection = Mock()
        self.connection.__enter__ = Mock(return_value=self.connection)
        self.connection.__exit__ = Mock(return_value=False)

        self.patch = patch(
            "app.data.shipment_repository.psycopg.connect",
            return_value=self.connection,
        )
        self.connect = self.patch.start()
        self.addCleanup(self.patch.stop)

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

    def test_insert_new_shipment_event(self):
        self.connection.execute.return_value.fetchone.return_value = {
            "event_id": "s10-trace-01"
        }

        result = self.repository.insert(self.event)

        self.assertTrue(result)

        query, values = self.connection.execute.call_args.args

        self.assertIn("ON CONFLICT (event_id) DO NOTHING", query)
        self.assertEqual(values["event_id"], "s10-trace-01")
        self.assertIsInstance(values["raw_payload"], Jsonb)

    def test_duplicate_event_is_not_inserted(self):
        self.connection.execute.return_value.fetchone.return_value = None

        result = self.repository.insert(self.event)

        self.assertFalse(result)

    def test_get_event_by_id(self):
        expected = {"event_id": "s10-trace-01"}
        self.connection.execute.return_value.fetchone.return_value = expected

        result = self.repository.get_by_event_id("s10-trace-01")

        self.assertEqual(result, expected)
        self.assertEqual(
            self.connection.execute.call_args.args[1],
            ("s10-trace-01",),
        )

    def test_shipment_history(self):
        expected = [{"event_id": "s10-trace-01"}]
        self.connection.execute.return_value.fetchall.return_value = expected

        result = self.repository.history("SHIP-01", 100)

        self.assertEqual(result, expected)

        query, params = self.connection.execute.call_args.args
        self.assertIn("ORDER BY observed_at ASC", query)
        self.assertEqual(params, ("SHIP-01", 100))

    def test_latest_shipment_event(self):
        expected = {"event_id": "s10-trace-01"}
        self.connection.execute.return_value.fetchone.return_value = expected

        result = self.repository.latest("SHIP-01")

        self.assertEqual(result, expected)

        query, params = self.connection.execute.call_args.args
        self.assertIn("ORDER BY observed_at DESC", query)
        self.assertEqual(params, ("SHIP-01",))

    # --------------------------------------------------
    # SHIPMENT COMMUNICATION STATE
    # --------------------------------------------------

    def test_shipment_state_by_event_id(self):
        expected = {
            "event_id": "s10-rule-09",
            "link_state": "stale",
        }
        self.connection.execute.return_value.fetchone.return_value = expected

        result = self.repository.state_by_event_id("s10-rule-09")

        self.assertEqual(result, expected)
        self.assertEqual(
            self.connection.execute.call_args.args[1],
            ("s10-rule-09",),
        )

    def test_shipment_state_history(self):
        expected = [
            {"event_id": "s10-rule-09", "link_state": "stale"},
            {"event_id": "s10-rule-09-fresh", "link_state": "fresh"},
        ]
        self.connection.execute.return_value.fetchall.return_value = expected

        result = self.repository.state_history("SHIP-01", 100)

        self.assertEqual(result, expected)

        query, params = self.connection.execute.call_args.args
        self.assertIn("ORDER BY observed_at ASC", query)
        self.assertEqual(params, ("SHIP-01", 100))

    def test_latest_shipment_state(self):
        expected = {
            "event_id": "s10-rule-09-fresh",
            "link_state": "fresh",
        }
        self.connection.execute.return_value.fetchone.return_value = expected

        result = self.repository.latest_state("SHIP-01")

        self.assertEqual(result, expected)

        query, params = self.connection.execute.call_args.args
        self.assertIn("ORDER BY observed_at DESC", query)
        self.assertEqual(params, ("SHIP-01",))

    # --------------------------------------------------
    # SHIPMENT RELEASE AUTHORIZATION
    # --------------------------------------------------

    def test_release_authorization_by_event_id(self):
        expected = {
            "event_id": "s10-rule-08",
            "destination_code": "D-01",
            "role": "operator",
        }
        self.connection.execute.return_value.fetchone.return_value = expected

        result = self.repository.release_authorization_by_event_id(
            "s10-rule-08"
        )

        self.assertEqual(result, expected)
        self.assertEqual(
            self.connection.execute.call_args.args[1],
            ("s10-rule-08",),
        )

    def test_release_authorization_history(self):
        expected = [{"event_id": "s10-rule-08"}]
        self.connection.execute.return_value.fetchall.return_value = expected

        result = self.repository.release_authorization_history(
            "SHIP-01",
            1,
        )

        self.assertEqual(result, expected)

        query, params = self.connection.execute.call_args.args
        self.assertIn("ORDER BY observed_at DESC", query)
        self.assertEqual(params, ("SHIP-01", 1))


if __name__ == "__main__":
    unittest.main()
