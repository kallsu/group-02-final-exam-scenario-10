import json
import logging
import os
from queue import Full
from uuid import UUID

import paho.mqtt.client as mqtt

from message_trace import MessageTrace


class Subscriber:
    """Receive Gateway messages and enqueue valid telemetry with its trace."""

    def __init__(self, host, port, queue, store, transformer, index, subscribers):
        self.host, self.port, self.queue = host, port, queue
        self.store, self.transformer = store, transformer
        gateway_run_id = os.getenv("PUBLIC_MQTT_RUN_ID")
        # The local shipment namespace is independent of the Lesson 11
        # Gateway topics. External runs keep using the public run ID.
        run_id = gateway_run_id or os.getenv("SHIPMENT_MQTT_RUN_ID")
        namespace = f"iot-class/{gateway_run_id}/gw" if gateway_run_id else "my-house/gw"
        client_id = f"{gateway_run_id}-ingestion-{index}" if gateway_run_id else f"ingestion-{index}"
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.topic = f"$share/ingestion/{namespace}/out" if subscribers > 1 else f"{namespace}/out"

        self.shipping_topic = None
        self.run_id = run_id

        if run_id:
            topic = f"128-354/s10/{run_id}/telemetry/+"

            self.shipping_topic = (
                f"$share/ingestion/{topic}"
                if subscribers > 1
                else topic
            )

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logging.error("MQTT connection failed: %s", reason_code)
            return
        client.subscribe(self.topic, qos=1)
        logging.info("Subscribed to %s", self.topic)

        if self.shipping_topic:
            client.subscribe(self.shipping_topic, qos=1)
            logging.info("Subscribed to %s", self.shipping_topic)

    def on_message(self, client, userdata, message):
        # Recognised Gateway control events are deliberately outside telemetry.
        try:
            raw = json.loads(message.payload)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raw = None
        if isinstance(raw, dict) and raw.get("type") in ("status", "status_snapshot", "command_sent", "error"):
            return
        event_id, trace_id = None, None
        if isinstance(raw, dict):
            try:
                event_id = UUID(str(raw.get("event_id")))
            except (ValueError, TypeError):
                pass
            try:
                trace_id = UUID(str(raw.get("trace_id")))
            except (ValueError, TypeError):
                pass
        device_id = raw.get("device_id") if isinstance(raw, dict) and isinstance(raw.get("device_id"), str) else None
        trace = MessageTrace(event_id, trace_id, device_id, raw)
        trace.record(self.store, "mqtt_received", "succeeded")

        try:
            topic = getattr(message, "topic", "")
        
            if isinstance(topic, str) and topic.startswith("128-354/s10/"):
                parts = topic.split("/")
        
                if len(parts) != 5 or parts[3] != "telemetry":
                    raise ValueError("Invalid shipping telemetry topic")
        
                if not isinstance(raw, dict):
                    raise ValueError("Invalid shipping JSON payload")
        
                if parts[2] != self.run_id or raw.get("run_id") != parts[2]:
                    raise ValueError("Run ID does not match MQTT topic")
        
                if raw.get("device_id") != parts[4]:
                    raise ValueError("Device ID does not match MQTT topic")
        
            self.transformer.validate(raw)

        except (ValueError, TypeError) as exc:
            trace.record(self.store, "message_rejected", "rejected", error=exc)
            return
        trace.record(self.store, "message_validated", "succeeded")
        try:
            # The lock prevents a worker from recording a stage before enqueue.
            with trace.lock:
                trace.mark_enqueued()
                self.queue.put_nowait((raw, trace))
                trace.record(self.store, "queue_enqueued", "succeeded")
        except Full as exc:
            trace.record(self.store, "queue_enqueue_failed", "failed", error=exc)

    def run(self):
        """Run the subscriber network loop, reconnecting after broker outages."""
        self.client.connect_async(self.host, self.port, keepalive=60)
        self.client.loop_forever(retry_first_connection=True)
