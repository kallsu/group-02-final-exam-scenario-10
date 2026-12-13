"""Simulated container lock: obey unlock commands and report the real state."""
import json
import logging
import os
import time

from mqtt_connection import MqttConnection

REPORT_SECONDS = 2


class ContainerLock:
    def __init__(self, run_id):
        self.run_id = run_id
        self.states = {"SHIP-01": "locked"}

    def handle(self, topic, payload):
        """Apply one command. Return True only if it was accepted."""
        parts = topic.split("/")
        if len(parts) != 5 or parts[2] != self.run_id or parts[4] not in self.states:
            return False
        try:
            command = json.loads(payload)
            accepted = (command["command"] == "unlock"
                        and command["run_id"] == self.run_id
                        and command["device_id"] == parts[4])
        except (ValueError, TypeError, KeyError):
            return False
        if accepted:
            self.states[parts[4]] = "unlocked"
        return accepted

    def reports(self):
        return [(f"128-354/s10/{self.run_id}/state/{device}",
                 json.dumps({"device_id": device, "lock_state": state}))
                for device, state in self.states.items()]


def main():
    logging.basicConfig(level=logging.INFO)
    run_id = os.getenv("PUBLIC_MQTT_RUN_ID") or os.getenv("SHIPMENT_MQTT_RUN_ID")
    if not run_id:
        logging.warning("No shipment MQTT run ID set; container lock is idle")
        while True:
            time.sleep(60)
    lock = ContainerLock(run_id)

    def publish(client):
        for topic, report in lock.reports():
            client.publish(topic, report, qos=1)

    def on_connect(client):
        client.subscribe(f"128-354/s10/{run_id}/command/+", qos=1)

    def on_message(client, message):
        if not message.retain and lock.handle(message.topic, message.payload):
            publish(client)

    connection = MqttConnection(f"s10-{run_id}-lock", on_connect, on_message)
    connection.start()
    while True:
        time.sleep(REPORT_SECONDS)
        if connection.connected.is_set():
            publish(connection.client)


if __name__ == "__main__":
    main()
