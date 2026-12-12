import sys
from pathlib import Path
import unittest
from unittest.mock import Mock
from uuid import uuid4

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend-api"),
)

from app.services.door_alarm_dispatcher import DoorAlarmDispatcher


class DoorAlarmDispatcherTests(unittest.TestCase):

    def setUp(self):
        self.repository = Mock()
        self.actuator = Mock()

        self.command_id = str(uuid4())

        self.alarm = {
            "alarm_event_id": "alarm-01",
            "command_id": self.command_id,
            "device_id": "sm1",
            "alarm_state": "requested",
        }

        self.repository.claim_alarm.return_value = self.alarm
        self.repository.pending_alarm_commands.return_value = []

        self.dispatcher = DoorAlarmDispatcher(
            self.repository,
            self.actuator,
        )

    def test_dispatches_alarm_to_f2_using_saved_command_id(self):
        self.actuator.observed_report.return_value = None

        result = self.dispatcher.dispatch_one()

        self.actuator.command_with_id.assert_called_once_with(
            "f2",
            True,
            self.command_id,
        )

        self.repository.mark_alarm_pending.assert_called_once_with(
            "alarm-01",
            self.command_id,
        )

        self.assertEqual(result, "pending")

    def test_fresh_matching_report_confirms_without_republishing(self):
        self.actuator.observed_report.return_value = {
            "device_id": "f2",
            "value": True,
            "command_id": self.command_id,
        }

        result = self.dispatcher.dispatch_one()

        self.actuator.command_with_id.assert_not_called()

        self.repository.mark_alarm_confirmed.assert_called_once_with(
            "alarm-01",
            self.command_id,
        )

        self.assertEqual(result, "confirmed")

    def test_wrong_command_id_does_not_confirm(self):
        self.actuator.observed_report.return_value = {
            "device_id": "f2",
            "value": True,
            "command_id": str(uuid4()),
        }

        self.dispatcher.dispatch_one()

        self.repository.mark_alarm_confirmed.assert_not_called()
        self.actuator.command_with_id.assert_called_once()

    def test_false_actuator_report_does_not_confirm(self):
        self.actuator.observed_report.return_value = {
            "device_id": "f2",
            "value": False,
            "command_id": self.command_id,
        }

        self.dispatcher.dispatch_one()

        self.repository.mark_alarm_confirmed.assert_not_called()
        self.repository.mark_alarm_pending.assert_called_once()

    def test_failed_dispatch_releases_alarm_for_retry(self):
        self.actuator.observed_report.return_value = None
        self.actuator.command_with_id.side_effect = RuntimeError(
            "MQTT unavailable"
        )

        result = self.dispatcher.dispatch_one()

        self.repository.release_alarm_for_retry.assert_called_once()

        args = self.repository.release_alarm_for_retry.call_args.args

        self.assertEqual(args[0], "alarm-01")
        self.assertEqual(args[1], self.command_id)
        self.assertIn("MQTT unavailable", str(args[2]))

        self.assertEqual(result, "retry")

    def test_pending_commands_are_reconciled(self):
        self.repository.claim_alarm.return_value = None

        self.repository.pending_alarm_commands.return_value = [
            self.alarm
        ]

        self.actuator.observed_report.return_value = {
            "device_id": "f2",
            "value": True,
            "command_id": self.command_id,
        }

        result = self.dispatcher.reconcile_pending()

        self.repository.mark_alarm_confirmed.assert_called_once_with(
            "alarm-01",
            self.command_id,
        )

        self.assertEqual(result, 1)

    def test_no_alarm_returns_none(self):
        self.repository.claim_alarm.return_value = None

        result = self.dispatcher.dispatch_one()

        self.assertIsNone(result)
        self.actuator.command_with_id.assert_not_called()

    def test_same_saved_uuid_is_used_for_retry(self):
        self.actuator.observed_report.return_value = None

        self.dispatcher.dispatch_one()

        self.actuator.command_with_id.assert_called_once_with(
            "f2",
            True,
            self.command_id,
        )

    def test_invalid_lease_is_rejected(self):
        with self.assertRaises(ValueError):
            DoorAlarmDispatcher(
                self.repository,
                self.actuator,
                lease_seconds=0,
            )


if __name__ == "__main__":
    unittest.main()
