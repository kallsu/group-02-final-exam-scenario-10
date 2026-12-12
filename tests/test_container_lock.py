import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend-api")]

from actuators.container_lock import ContainerLock
from app.services.shipment_service import ShipmentService


class ContainerLockTests(unittest.TestCase):

    def service(self):
        repository = Mock()
        repository.latest_state.return_value = {
            "link_state": "fresh", "event_id": "s",
            "last_state_time": datetime.now(timezone.utc)}
        repository.release_authorization_history.return_value = [{
            "destination_code": "D-01", "authorised_destination": "D-01",
            "role": "operator", "event_id": "a"}]
        lock = Mock()
        return ShipmentService(repository, lock), lock

    def test_operator_at_destination_sends_unlock(self):
        service, lock = self.service()
        self.assertEqual(service.release("SHIP-01", "D-01", "operator")["release_status"], "released")
        lock.unlock.assert_called_once_with("SHIP-01")

    def test_wrong_destination_or_role_never_unlocks(self):
        service, lock = self.service()
        for destination, role in (("D-02", "operator"), ("D-01", "viewer")):
            self.assertEqual(service.release("SHIP-01", destination, role)["release_status"], "denied")
        lock.unlock.assert_not_called()

    def test_lock_changes_only_on_a_valid_unlock(self):
        lock = ContainerLock("r1")
        topic = "128-354/s10/r1/command/SHIP-01"
        self.assertFalse(lock.handle(topic, "{}"))
        self.assertEqual(lock.states["SHIP-01"], "locked")
        self.assertTrue(lock.handle(topic, json.dumps(
            {"command": "unlock", "run_id": "r1", "device_id": "SHIP-01"})))
        self.assertEqual(lock.states["SHIP-01"], "unlocked")
