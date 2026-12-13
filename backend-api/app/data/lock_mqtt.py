import json
import logging
import os
import time

import paho.mqtt.client as mqtt

from mqtt_connection import MqttConnection

FRESH_SECONDS = 10


class LockMqtt:
    """Send unlock commands and remember the lock state the device reports."""

    def __init__(self, run_id=None, clock=time.monotonic):
        self.run_id = (run_id or os.getenv("PUBLIC_MQTT_RUN_ID")
                       or os.getenv("SHIPMENT_MQTT_RUN_ID"))
        self.clock = clock
        self.connection = None
        self.reported = {}

    def start(self):
        if not self.run_id:
            return
        self.connection = MqttConnection(
            f"s10-{self.run_id}-backend-lock", self._on_connect, self._on_message,
            host=os.getenv("PUBLIC_MQTT_HOST", "public-broker"),
            port=int(os.getenv("PUBLIC_MQTT_PORT", "1883")))
        self.connection.start()

    def stop(self):
        if self.connection:
            self.connection.stop()

    def _on_connect(self, client):
        client.subscribe(f"128-354/s10/{self.run_id}/state/+", qos=1)

    def _on_message(self, client, message):
        if message.retain:
            return
        try:
            report = json.loads(message.payload)
            device, state = report["device_id"], report["lock_state"]
        except (ValueError, TypeError, KeyError):
            logging.warning("Discarded lock state report")
            return
        if device == message.topic.split("/")[-1] and state in ("locked", "unlocked"):
            self.reported[device] = (state, self.clock())

    def state(self, device_id):
        state, seen = self.reported.get(device_id, ("unknown", None))
        fresh = seen is not None and self.clock() - seen < FRESH_SECONDS
        return {"lock_state": state, "fresh": fresh}

    def unlock(self, device_id):
        if not self.connection or not self.connection.connected.is_set():
            return False
        command = {"command": "unlock", "run_id": self.run_id, "device_id": device_id}
        result = self.connection.client.publish(
            f"128-354/s10/{self.run_id}/command/{device_id}", json.dumps(command), qos=1)
        return result.rc == mqtt.MQTT_ERR_SUCCESS
