"""Gateway bridge between shipment devices and the application."""

from __future__ import annotations

import json
import logging
import os
import uuid

import paho.mqtt.client as mqtt

from configurations.constants import (
    APPLICATION_IN,
    APPLICATION_OUT,
    PUBLIC_RUN_ID,
    TOPIC_ROOT,
)
from configurations.device_registry import (
    ACTUATOR_IDS,
    SENSOR_METRICS,
    parse_application_command,
    parse_actuator_status,
    sensor_matches,
)
from mqtt_connection import MqttConnection
from registration_client import RegistrationClient

logger = logging.getLogger(__name__)


class Gateway:
    """Validate device messages and relay them between devices and Application."""

    def __init__(self, id: str, registration=None) -> None:
        self.id = id
        self.registration = (
            registration if registration is not None else RegistrationClient()
        )
        self.statuses: dict[str, bool] = {}

        self.private_mqtt = MqttConnection(
            f"{id}-private",
            self._on_private_connect,
            self._on_private_message,
            host=os.getenv("PRIVATE_MQTT_HOST", "localhost"),
            port=int(os.getenv("PRIVATE_MQTT_PORT", "1883")),
        )

        self.public_mqtt = MqttConnection(
            f"{PUBLIC_RUN_ID}-{id}-public"
            if PUBLIC_RUN_ID
            else f"{id}-public",
            self._on_public_connect,
            self._on_public_message,
            host=os.getenv("PUBLIC_MQTT_HOST", "public-broker"),
            port=int(os.getenv("PUBLIC_MQTT_PORT", "1883")),
        )

    def start(self) -> None:
        self.registration.start()
        self.public_mqtt.start()
        self.private_mqtt.start()

    def stop(self) -> None:
        self.registration.stop()
        self.private_mqtt.stop()
        self.public_mqtt.stop()

    def _on_private_connect(self, client: mqtt.Client) -> None:
        """Subscribe to all configured sensor metrics and actuator statuses."""

        for metric in SENSOR_METRICS:
            client.subscribe(f"{TOPIC_ROOT}/+/{metric}", qos=1)

        client.subscribe(f"{TOPIC_ROOT}/+/status", qos=1)

    def _on_public_connect(self, client: mqtt.Client) -> None:
        """Subscribe to application command requests."""

        client.subscribe(APPLICATION_IN, qos=1)

    def _send(self, data: dict) -> None:
        """Publish an application-facing event."""

        result = self.public_mqtt.client.publish(
            APPLICATION_OUT,
            json.dumps(data),
            qos=1,
        )

        if data.get("type") == "telemetry":
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(
                    "Queued telemetry publication event_id=%s device_id=%s",
                    data["event_id"],
                    data["device_id"],
                )
            else:
                logger.error(
                    "Telemetry publication failed event_id=%s rc=%s",
                    data["event_id"],
                    result.rc,
                )

    def _on_public_message(
        self,
        client: mqtt.Client,
        message: mqtt.MQTTMessage,
    ) -> None:
        """Accept commands only from the application input topic."""

        if (
            message.topic == APPLICATION_IN
            and not getattr(message, "retain", False)
        ):
            self._handle_command(message.payload)

    def _on_private_message(
        self,
        client: mqtt.Client,
        message: mqtt.MQTTMessage,
    ) -> None:
        """Validate private device messages before forwarding them."""

        parts = message.topic.split("/")

        if len(parts) != 4 or parts[:2] != ["my-house", "gw"]:
            return

        device_id, metric = parts[2:]

        if not self.registration.admits(device_id):
            return

        try:
            payload = json.loads(message.payload)
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Invalid JSON on %s", message.topic)
            return

        if metric in SENSOR_METRICS:
            if not self._valid_sensor_message(device_id, metric, payload):
                logger.warning(
                    "Invalid sensor data on %s: %r",
                    message.topic,
                    payload,
                )
                return

            event = {
                "type": "telemetry",
                "event_id": str(uuid.uuid4()),
                "device_id": device_id,
                "metric": metric,
                "value": payload["value"],
                "timestamp": payload["timestamp"],
            }

            # Preserve measurement units for numeric sensor readings.
            if metric in ("temperature", "humidity"):
                event["unit"] = payload["unit"]

            self._send(event)

        elif metric == "status" and device_id in ACTUATOR_IDS:
            if getattr(message, "retain", False):
                return

            try:
                status = parse_actuator_status(payload)
            except ValueError:
                return

            # Record the reported actuator state, not the requested command.
            self.statuses[device_id] = status["value"]

            self._send({
                "type": "status",
                "device_id": device_id,
                **status,
            })

            # Publish the latest actuator-state snapshot.
            self.public_mqtt.client.publish(
                APPLICATION_OUT,
                json.dumps({
                    "type": "status_snapshot",
                    "values": self.statuses,
                }),
                qos=1,
                retain=True,
            )

    @staticmethod
    def _valid_sensor_message(
        device_id: str,
        metric: str,
        payload: object,
    ) -> bool:
        """Validate shipping sensor identity, metric, payload and value."""

        if not sensor_matches(device_id, metric):
            return False

        if (
            not isinstance(payload, dict)
            or payload.get("sensor_id") != device_id
        ):
            return False

        expected_keys = {
            "sensor_id",
            "value",
            "timestamp",
        }

        if metric in ("temperature", "humidity"):
            expected_keys.add("unit")

        if metric == "temperature" and payload.get("unit") != "C":
            return False

        if metric == "humidity" and payload.get("unit") != "%RH":
            return False

        if set(payload) != expected_keys:
            return False

        if (
            type(payload["timestamp"]) is not int
            or payload["timestamp"] < 0
        ):
            return False

        value = payload["value"]

        if metric == "temperature":
            return (
                type(value) in (int, float)
                and -30 <= value <= 50
            )

        if metric == "humidity":
            return (
                type(value) in (int, float)
                and 0 <= value <= 100
            )

        if metric in ("door", "communication"):
            return type(value) is bool

        return False

    def _handle_command(self, payload: bytes) -> None:
        """Validate an application command and publish it privately."""

        try:
            data = json.loads(payload)

            device_id, command_name, value = parse_application_command(data)

        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValueError,
            TypeError,
        ) as exc:
            self._send({
                "type": "error",
                "message": str(exc),
            })
            return

        correlation = (
            {"command_id": data["command_id"]}
            if "command_id" in data
            else {}
        )

        if not self.registration.admits(device_id):
            self._send({
                "type": "error",
                "device_id": device_id,
                "message": "Device registration is unavailable",
                **correlation,
            })
            return

        topic = f"{TOPIC_ROOT}/{device_id}/command"

        result = self.private_mqtt.client.publish(
            topic,
            json.dumps({
                "command": command_name,
                "value": value,
                **correlation,
            }),
            qos=1,
        )

        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            self._send({
                "type": "error",
                "message": f"Could not publish command to {device_id}",
                **correlation,
            })
            return

        # This confirms publication, not physical actuator execution.
        self._send({
            "type": "command_sent",
            "device_id": device_id,
            "command": command_name,
            "value": value,
            **correlation,
        })

        logger.info(
            "Sent command %s %s=%s",
            device_id,
            command_name,
            value,
        )
