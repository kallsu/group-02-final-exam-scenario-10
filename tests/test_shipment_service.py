import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend-api"),
)

from app.services.shipment_service import ShipmentService


class ShipmentServiceTests(unittest.TestCase):

    def setUp(self):
        self.repository = Mock()
        self.service = ShipmentService(self.repository)

        self.fresh_state = {
            "event_id": "s10-rule-09-fresh",
            "shipment_id": "SHIP-01",
            "link_state": "fresh",
            "last_state_time": "2026-11-25T12:09:00Z",
        }

        self.stale_state = {
            "event_id": "s10-rule-09",
            "shipment_id": "SHIP-01",
            "link_state": "stale",
            "last_state_time": "2026-11-25T12:00:00Z",
        }

        self.authorization = {
            "event_id": "s10-rule-08",
            "destination_code": "D-01",
            "authorised_destination": "D-01",
            "role": "operator",
        }

    def test_stale_communication_denies_release(self):
        self.repository.latest_state.return_value = self.stale_state

        result = self.service.release(
            "SHIP-01",
            "D-01",
            "operator",
        )

        self.assertEqual(result["release_status"], "denied")
        self.assertEqual(result["reason"], "stale_communication")
        self.assertEqual(result["source_event_id"], "s10-rule-09")

        self.repository.release_authorization_history.assert_not_called()

    def test_fresh_state_and_valid_authorization_allow_release(self):
        self.repository.latest_state.return_value = self.fresh_state
        self.repository.release_authorization_history.return_value = [
            self.authorization
        ]

        result = self.service.release(
            "SHIP-01",
            "D-01",
            "operator",
        )

        self.assertEqual(result["release_status"], "released")
        self.assertEqual(result["reason"], "authorized")
        self.assertEqual(result["source_event_id"], "s10-rule-09-fresh")
        self.assertEqual(
            result["authorization_event_id"],
            "s10-rule-08",
        )

        self.repository.release_authorization_history.assert_called_once_with(
            "SHIP-01",
            limit=1,
        )

    def test_wrong_destination_denies_release(self):
        self.repository.latest_state.return_value = self.fresh_state
        self.repository.release_authorization_history.return_value = [
            self.authorization
        ]

        result = self.service.release(
            "SHIP-01",
            "D-99",
            "operator",
        )

        self.assertEqual(result["release_status"], "denied")
        self.assertEqual(result["reason"], "unauthorized_destination")

    def test_wrong_role_denies_release(self):
        self.repository.latest_state.return_value = self.fresh_state
        self.repository.release_authorization_history.return_value = [
            self.authorization
        ]

        result = self.service.release(
            "SHIP-01",
            "D-01",
            "viewer",
        )

        self.assertEqual(result["release_status"], "denied")
        self.assertEqual(result["reason"], "unauthorized_role")

    def test_missing_communication_state_denies_release(self):
        self.repository.latest_state.return_value = None

        result = self.service.release(
            "SHIP-01",
            "D-01",
            "operator",
        )

        self.assertEqual(result["release_status"], "denied")
        self.assertEqual(
            result["reason"],
            "communication_state_unavailable",
        )

        self.repository.release_authorization_history.assert_not_called()

    def test_missing_authorization_denies_release(self):
        self.repository.latest_state.return_value = self.fresh_state
        self.repository.release_authorization_history.return_value = []

        result = self.service.release(
            "SHIP-01",
            "D-01",
            "operator",
        )

        self.assertEqual(result["release_status"], "denied")
        self.assertEqual(result["reason"], "authorization_unavailable")


if __name__ == "__main__":
    unittest.main()
