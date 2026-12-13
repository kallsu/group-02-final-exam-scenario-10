"""Populate the local-only S10 dashboard through the real MQTT ingestion path."""

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from urllib.request import Request, urlopen
from uuid import uuid4

from mqtt_connection import MqttConnection


def demo_events(run_id, now=None):
    """Build synthetic readings with unique IDs and actual UTC timestamps."""
    now = now or datetime.now(timezone.utc)

    def event(fields, observed_at=now):
        return {
            "event_id": str(uuid4()),
            "run_id": run_id,
            "shipment_id": "SHIP-01",
            "device_id": "SHIP-01",
            "timestamp": observed_at.isoformat(),
            **fields,
        }

    return [
        event({"container_temperature_deg_c": 10}),
        event({"door_status": "open", "arrival_authorised": False}),
        event({"destination_code": "D-01", "authorised_destination": "D-01",
               "role": "operator"}),
        event({"link_state": "stale",
               "last_state_time": (now - timedelta(minutes=5)).isoformat()},
              now - timedelta(seconds=1)),
        event({"link_state": "fresh", "last_state_time": now.isoformat()}),
    ]


READY_FILE = Path("/tmp/shipment-demo-ready")


def seed_demo():
    # The seeder is for the isolated local test broker only. It must never
    # automatically publish the demonstration authorization to a public broker.
    if os.getenv("MQTT_HOST", "localhost") not in ("public-broker", "127.0.0.1", "localhost"):
        raise RuntimeError("The shipment demo may only seed a local broker")
    run_id = os.getenv("PUBLIC_MQTT_RUN_ID") or os.getenv("SHIPMENT_MQTT_RUN_ID")
    if not run_id:
        raise RuntimeError("A shipment MQTT run ID is required")
    base = os.environ["BACKEND_API_URL"].rstrip("/") + "/api/v1"

    def request(path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request(base + path, data=body,
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=5) as response:
            return json.load(response)

    def wait_for(check, description, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if check():
                    return
            except (OSError, ValueError):
                pass
            time.sleep(1)
        raise RuntimeError(f"Timed out waiting for {description}")

    # The alarm dispatcher can only command a registered, activated actuator.
    request("/registrations", {"device_id": "f2"})
    wait_for(lambda: any(
        r["device_id"] == "f2" and r["activation"] == "active"
        for r in request("/registrations")["registrations"]
    ), "door alarm actuator registration")

    connection = MqttConnection(f"s10-{run_id}-demo-seeder")
    connection.start()
    try:
        if not connection.connected.wait(15):
            raise RuntimeError("Cannot connect to the local MQTT broker")
        events = demo_events(run_id)
        temperature, door, _authorization, stale, fresh = events
        topic = f"128-354/s10/{run_id}/telemetry/SHIP-01"
        deadline = time.monotonic() + 60

        # Retry the same event IDs until ingestion has processed them; the
        # database deduplicates retries. Do not continuously overwrite manual
        # stale-link or door test cases after startup.
        while time.monotonic() < deadline:
            for event in events:
                info = connection.client.publish(topic, json.dumps(event), qos=1)
                info.wait_for_publish(timeout=5)
                if not info.is_published():
                    raise RuntimeError("Demo telemetry was not acknowledged")

            time.sleep(2)
            try:
                checks = [
                    request(f"/shipments/events/{temperature['event_id']}"),
                    request("/shipments/SHIP-01/door/history")["items"],
                    request(f"/shipments/state/events/{stale['event_id']}"),
                    request(f"/shipments/state/events/{fresh['event_id']}"),
                ]
                if any(row["event_id"] == door["event_id"] for row in checks[1]):
                    break
            except (OSError, ValueError):
                continue
        else:
            raise RuntimeError("Demo readings did not reach the shipment API")

        wait_for(lambda: any(
            row["event_id"] == door["event_id"] and row["alarm_state"] == "confirmed"
            for row in request("/shipments/SHIP-01/door/history")["items"]
        ), "door alarm actuator confirmation")
        wait_for(lambda: request("/shipments/SHIP-01/lock")["fresh"],
                 "reported container lock state")
        print("Synthetic shipment temperature, door and communication events ingested; lock report received.", flush=True)
    finally:
        connection.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stay-alive", action="store_true",
                        help="Keep the Compose startup service running after it is ready")
    args = parser.parse_args(argv)
    if args.stay_alive:
        READY_FILE.unlink(missing_ok=True)

    if os.getenv("SHIPMENT_DEMO_ENABLED", "1") == "1":
        seed_demo()
    else:
        print("Local shipment demo is disabled; no events published.", flush=True)

    if args.stay_alive:
        READY_FILE.touch()
        # Do not continuously republish fresh data: manual stale/door/release
        # tests must remain visible until another real test event arrives.
        Event().wait()


if __name__ == "__main__":
    main()
