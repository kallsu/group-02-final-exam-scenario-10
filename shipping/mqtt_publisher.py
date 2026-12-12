"""MQTT publisher for Scenario 10 shipping devices."""

import json

import paho.mqtt.client as mqtt

from mqtt_connection import MqttConnection
from shipping.telemetry import (
    telemetry_topic,
    command_topic,
    state_topic,
)


BROKER_HOST = "broker.emqx.io"
BROKER_PORT = 1883


class ShippingMqttPublisher:
    def __init__(self, run_id, role="publisher"):
        self.run_id = run_id

        self.connection = MqttConnection(
            client_id=f"s10-{run_id}-{role}",
            host=BROKER_HOST,
            port=BROKER_PORT,
        )

    def start(self):
        self.connection.start()

    def stop(self):
        self.connection.stop()

    def publish_json(self, topic, payload, timeout=5):
        """Publish a JSON message and wait for broker delivery."""

        if not self.connection.connected.wait(timeout):
            raise TimeoutError("MQTT broker connection timed out")

        message = json.dumps(payload, ensure_ascii=False)

        info = self.connection.client.publish(
            topic,
            message,
            qos=1,
            retain=False,
        )

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish failed with code {info.rc}")

        info.wait_for_publish(timeout=timeout)

        if not info.is_published():
            raise TimeoutError("MQTT message was not confirmed as published")

        return True

    def publish_telemetry(self, event):
        topic = telemetry_topic(
            event["run_id"],
            event["device_id"],
        )
        return self.publish_json(topic, event)

    def publish_command(self, device_id, payload):
        topic = command_topic(self.run_id, device_id)
        return self.publish_json(topic, payload)
    
    def publish_state(self, device_id, payload):
        topic = state_topic(self.run_id, device_id)
        return self.publish_json(topic, payload)