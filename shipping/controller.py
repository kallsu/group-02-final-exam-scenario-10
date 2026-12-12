
"""Connect shipment telemetry to environmental control commands."""

from shipping.telemetry import create_telemetry_event
from shipping.environment_control import (
    evaluate_temperature,
    evaluate_humidity,
)


class ShippingController:
    def __init__(self, publisher, run_id, device_id):
        self.publisher = publisher
        self.run_id = run_id
        self.device_id = device_id
        self.processed_event_ids = set()

    def process_temperature(self, event_id, value):
        # Prevent processing the same event twice.
        if event_id in self.processed_event_ids:
            return {
                "duplicate": True,
                "event_id": event_id,
                "message": "Event already processed",
            }

        result = evaluate_temperature(value)

        event = create_telemetry_event(
            event_id=event_id,
            run_id=self.run_id,
            device_id=self.device_id,
            sensor_type="container temperature",
            value=value,
            unit="deg C",
            command="cool",
            sensor_field="container_temperature",
        )

        self.publisher.publish_telemetry(event)

        command_payload = {
            "event_id": event_id,
            "run_id": self.run_id,
            "device_id": self.device_id,
            "actuator": result["actuator"],
            "command": result["command"],
            "state": result["state"],
            "value": result["state"] == "on",
            "measured_value": value,
            "unit": result["unit"],
        }

        self.publisher.publish_command(
            self.device_id,
            command_payload,
        )

        state_payload = {
            "event_id": event_id,
            "run_id": self.run_id,
            "device_id": self.device_id,
            "actuator": "refrigeration",
            "state": result["state"],
            "temperature_before": result["before"],
            "temperature_after": result["after"],
            "unit": "deg C",
        }

        self.publisher.publish_state(
            self.device_id,
            state_payload,
        )

        # Remember the event after publishing succeeds.
        self.processed_event_ids.add(event_id)

        return result

    def process_humidity(self, event_id, value):
        if event_id in self.processed_event_ids:
            return {
                "duplicate": True,
                "event_id": event_id,
                "message": "Event already processed",
            }

        result = evaluate_humidity(value)

        event = create_telemetry_event(
            event_id=event_id,
            run_id=self.run_id,
            device_id=self.device_id,
            sensor_type="container humidity",
            value=value,
            unit="%RH",
            command="dehumidify",
            sensor_field="container_humidity",
        )

        self.publisher.publish_telemetry(event)

        command_payload = {
            "event_id": event_id,
            "run_id": self.run_id,
            "device_id": self.device_id,
            "actuator": result["actuator"],
            "command": result["command"],
            "state": result["state"],
            "value": result["state"] == "on",
            "measured_value": value,
            "unit": result["unit"],
        }

        self.publisher.publish_command(
            self.device_id,
            command_payload,
        )

        self.processed_event_ids.add(event_id)

        return result
