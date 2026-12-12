"""Refrigerated-container physics and revision-safe applied-state delivery."""

import json
import threading
from http.server import ThreadingHTTPServer
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from actuators.environment_delivery import EnvironmentDelivery
from configurations.room_layout import ROOM_LAYOUT
from devices.air_conditioner import AirConditioner
from environment.environment import Environment
from environment.main import make_handler
from registration_client import RegistrationClient
from test_registration_sync import snapshot


class EnvironmentProfilesTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.environment = Environment(clock=lambda: self.now)

    def test_fixed_startup_layout_and_idempotent_compatible_post(self):
        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 75.0)
        self.assertIs(self.environment.get_telemetry_value("sm1"), False)
        self.assertIs(self.environment.get_telemetry_value("gl1"), True)

        self.environment.set_disposition(
            {room: list(ids) for room, ids in ROOM_LAYOUT.items()}
        )

        with self.assertRaises(ValueError):
            self.environment.set_disposition({
                "container": [
                    device
                    for ids in ROOM_LAYOUT.values()
                    for device in ids
                ]
            })

        with self.assertRaises(ValueError):
            self.environment.set_actuator_state("t1", True)

        with self.assertRaises(ValueError):
            self.environment.set_actuator_state("ac1", 1)

    def test_ac_room_isolation_elapsed_old_state_and_off_recovery(self):
        self.environment.set_actuator_state("ac1", True)

        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)

        self.now = 30
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        self.now = 60
        self.assertEqual(self.environment.get_telemetry_value("t1"), 8.0)

        # Other rooms must not be affected by ac1.
        self.assertEqual(self.environment.get_telemetry_value("t2"), 12.0)
        self.assertEqual(self.environment.get_telemetry_value("t3"), 12.0)
        self.assertEqual(self.environment.get_telemetry_value("t4"), 12.0)

        # Humidity is not affected by refrigeration.
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 75.0)

        self.environment.set_actuator_state("ac1", False)

        self.now = 90
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        self.now = 120
        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)

    def test_each_air_conditioner_changes_only_its_assigned_room(self):
        actuator_rooms = {
            actuator: room
            for room, devices in ROOM_LAYOUT.items()
            for actuator in devices
            if actuator.startswith("ac")
        }

        for actuator, room in actuator_rooms.items():
            with self.subTest(actuator=actuator):
                now = [0]
                environment = Environment(clock=lambda: now[0])

                room_temperature_sensors = {
                    device
                    for device in ROOM_LAYOUT[room]
                    if device.startswith("t")
                }

                environment.set_actuator_state(actuator, True)
                now[0] = 30

                for index in range(1, 10):
                    sensor = f"t{index}"
                    expected = (
                        10.0
                        if sensor in room_temperature_sensors
                        else 12.0
                    )
                    self.assertEqual(
                        environment.get_telemetry_value(sensor),
                        expected,
                    )

    def test_duplicates_preserve_partial_ticks_and_temperature_limits(self):
        self.environment.set_actuator_state("ac1", True)

        self.now = 29
        self.environment.set_actuator_state("ac1", True)

        # Repeating the same state must not reset the partial tick.
        self.now = 30
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        self.now = 10000
        self.assertEqual(self.environment.get_telemetry_value("t1"), 8.0)

        # Refrigeration does not change humidity.
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 75.0)

        self.environment.set_actuator_state("ac1", False)

        self.now = 10030
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        self.now = 10060
        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)

    def test_dehumidifier_limits_recovery_and_door_communication_values(self):
        self.environment.set_actuator_state("f1", True)

        self.now = 30
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 70.0)
        self.assertEqual(self.environment.get_telemetry_value("pm9"), 70.0)

        self.now = 10000
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 70.0)

        self.environment.set_actuator_state("f1", False)

        self.now = 10030
        self.assertEqual(self.environment.get_telemetry_value("pm1"), 75.0)

        # f2 is an alarm actuator, not an environmental cooling device.
        before = {
            device: self.environment.get_telemetry_value(device)
            for device in ("t1", "pm1", "t9", "pm9")
        }

        self.environment.set_actuator_state("f2", True)
        self.now = 10060

        after = {
            device: self.environment.get_telemetry_value(device)
            for device in ("t1", "pm1", "t9", "pm9")
        }
        self.assertEqual(before, after)

        for device in ("sm1", "sm2"):
            self.assertIs(
                self.environment.get_telemetry_value(device),
                False,
            )

        for device in ("gl1", "gl2"):
            self.assertIs(
                self.environment.get_telemetry_value(device),
                True,
            )


class EnvironmentDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.registration = RegistrationClient(
            acknowledge=False,
            clock=lambda: self.now,
            fetch=Mock(return_value=snapshot("ac1")),
        )
        self.registration.poll_once()

        with patch("devices.actuator.MqttConnection"):
            self.actuator = AirConditioner(
                "ac1",
                registration=self.registration,
            )

        self.environment = Environment(clock=lambda: self.now)
        self.sent = []

        def send(device_id, value, timeout):
            self.sent.append((device_id, value, timeout))
            self.environment.set_actuator_state(device_id, value)
            return {"result": "actuator_state_set"}

        self.delivery = EnvironmentDelivery(self.actuator, send=send)

    def test_failure_retry_latest_state_and_success_failure_transitions(self):
        self.delivery.deliver_once()
        self.assertEqual(self.actuator.environment_sync, "synced")

        original_send = self.delivery.send
        self.delivery.send = Mock(side_effect=OSError("offline"))

        self.assertFalse(self.delivery.deliver_once())
        self.assertEqual(self.actuator.environment_sync, "pending")

        self.actuator.set_status(True)
        self.actuator.set_status(False)
        self.actuator.set_status(True)

        self.delivery.send = original_send

        self.assertTrue(self.delivery.deliver_once())
        self.assertEqual(
            self.sent,
            [("ac1", False, 2), ("ac1", True, 2)],
        )
        self.assertEqual(self.actuator.environment_sync, "synced")

        self.now = 30
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

    def test_late_response_cannot_ack_aba_or_newer_value(self):
        self.actuator.set_status(True)

        def racing_send(*args):
            self.actuator.set_status(False)
            self.actuator.set_status(True)
            return {"result": "actuator_state_set"}

        self.delivery.send = racing_send
        self.delivery.deliver_once()

        self.assertEqual(self.actuator.environment_sync, "pending")

        self.delivery.send = Mock(
            return_value={"result": "actuator_state_set"}
        )
        self.delivery.deliver_once()

        self.assertEqual(self.actuator.environment_sync, "synced")

    def test_expired_registration_stops_delivery_and_late_success_is_pending(self):
        self.delivery.deliver_once()

        self.now = 6
        self.delivery.deliver_once()

        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.actuator.environment_sync, "pending")

        self.registration.poll_once()

        def expires_during_send(*args):
            self.now += 6
            return {"result": "actuator_state_set"}

        self.delivery.send = expires_during_send
        self.delivery.deliver_once()

        self.assertEqual(self.actuator.environment_sync, "pending")

    def test_environment_and_actuator_restart_reconciliation(self):
        self.actuator.set_status(True)
        self.delivery.deliver_once()

        self.now = 60
        self.assertEqual(self.environment.get_telemetry_value("t1"), 8.0)

        # Restarting the environment resets its simulated readings.
        self.environment = Environment(clock=lambda: self.now)
        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)

        self.registration.poll_once()
        self.delivery.deliver_once()

        self.now += 30
        self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        # A restarted actuator begins OFF and must reconcile that state.
        with patch("devices.actuator.MqttConnection"):
            restarted = AirConditioner(
                "ac1",
                registration=self.registration,
            )

        self.registration.poll_once()
        self.delivery.actuator = restarted
        self.delivery.deliver_once()

        self.now += 30
        self.assertEqual(self.environment.get_telemetry_value("t1"), 12.0)

    def test_worker_period_and_bounded_stop(self):
        event = Mock()
        event.is_set.side_effect = [False, False, True]
        self.delivery._stop = event
        self.delivery.clock = Mock(side_effect=[0, 0.5, 2, 4])

        self.delivery._run()

        self.assertEqual(
            [call.args[0] for call in event.wait.call_args_list],
            [1.5, 0],
        )
        self.assertEqual(len(self.sent), 2)

        self.delivery._thread = Mock()
        self.delivery.stop()
        self.delivery._thread.join.assert_called_once_with(timeout=3)

    def test_real_http_adapter_exact_body_and_boundary_validation(self):
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.environment),
        )
        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True,
        )
        thread.start()

        try:
            base = f"http://127.0.0.1:{server.server_port}"
            delivery = EnvironmentDelivery(
                self.actuator,
                base_url=base,
            )

            self.actuator.set_status(True)
            self.assertTrue(delivery.deliver_once())
            self.assertEqual(self.actuator.environment_sync, "synced")

            for body in (
                {"value": 1},
                {"value": False, "extra": 1},
            ):
                request = Request(
                    base + "/actuators/ac1",
                    data=json.dumps(body).encode(),
                    method="PUT",
                )

                with self.assertRaises(HTTPError) as error:
                    urlopen(request, timeout=2)

                self.assertEqual(error.exception.code, 400)

            self.now = 30
            self.assertEqual(self.environment.get_telemetry_value("t1"), 10.0)

        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
