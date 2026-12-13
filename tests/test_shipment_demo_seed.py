"""Regression checks for synthetic shipment dashboard startup."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "ingestion")]

from shipping.demo_seed import demo_events
from event_transformer import EventTransformer


class ShipmentDemoTests(unittest.TestCase):
    def test_demo_events_are_valid_and_distinct(self):
        events = demo_events("synthetic-test", datetime.now(timezone.utc))
        transformer = EventTransformer()
        self.assertEqual(len({UUID(e["event_id"]) for e in events}), 5)
        for event in events:
            self.assertEqual(event["run_id"], "synthetic-test")
            self.assertEqual(event["device_id"], "SHIP-01")
            transformer.validate(event)

        temperature, door, auth, stale, fresh = [
            transformer.transform(event) for event in events
        ]
        self.assertEqual(temperature["numeric_value"], 10)
        self.assertEqual(temperature["processing_status"], "refrigeration_required")
        self.assertTrue(door.alarm_required)
        self.assertEqual(auth.authorised_destination, "D-01")
        self.assertEqual(auth.role, "operator")
        self.assertEqual(stale.link_state, "stale")
        self.assertEqual(fresh.link_state, "fresh")
        self.assertLess(stale.observed_at, fresh.observed_at)

    def test_new_seed_uses_new_ids(self):
        self.assertTrue(
            {e["event_id"] for e in demo_events("run")}.isdisjoint(
                e["event_id"] for e in demo_events("run")
            )
        )


class DefaultComposeShipmentTests(unittest.TestCase):
    def test_base_compose_enables_shipment_without_optional_overlay(self):
        import yaml

        services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
        # These settings must exist in the file loaded by plain docker compose up.
        run_ids = {
            services[name]["environment"]["SHIPMENT_MQTT_RUN_ID"]
            for name in ("backend", "ingestion", "container-lock", "demo-seeder")
        }
        self.assertEqual(run_ids, {"${S10_RUN_ID:-synthetic-run-01}"})
        self.assertEqual(services["demo-seeder"]["environment"]["SHIPMENT_DEMO_ENABLED"], "1")
        self.assertIn("--stay-alive", services["demo-seeder"]["command"])
        self.assertEqual(services["frontend"]["depends_on"]["demo-seeder"]["condition"],
                         "service_healthy")
        self.assertIn("healthcheck", services["demo-seeder"])
        self.assertNotIn("PUBLIC_MQTT_RUN_ID", services["gateway"]["environment"])
        self.assertNotIn("PUBLIC_MQTT_RUN_ID", services["ingestion"]["environment"])

    def test_external_overlay_disables_local_seed(self):
        import yaml

        external = yaml.safe_load((ROOT / "compose.external.yaml").read_text())
        self.assertEqual(external["services"]["demo-seeder"]["environment"]
                         ["SHIPMENT_DEMO_ENABLED"], "0")

    def test_default_subscriber_keeps_gateway_and_shipment_topics_separate(self):
        import os
        from queue import Queue
        from unittest.mock import Mock, patch
        from subscriber import Subscriber

        with patch.dict(os.environ, {"SHIPMENT_MQTT_RUN_ID": "local-s10"}, clear=True):
            sub = Subscriber("public-broker", 1883, Queue(), Mock(), Mock(), 1, 1)
            self.assertEqual(sub.topic, "my-house/gw/out")
            self.assertEqual(sub.shipping_topic, "128-354/s10/local-s10/telemetry/+")
            self.assertEqual(sub.run_id, "local-s10")
        with patch.dict(os.environ,
                        {"SHIPMENT_MQTT_RUN_ID": "local-s10", "PUBLIC_MQTT_RUN_ID": "external"},
                        clear=True):
            sub = Subscriber("test.mosquitto.org", 1883, Queue(), Mock(), Mock(), 1, 1)
            self.assertEqual(sub.topic, "iot-class/external/gw/out")
            self.assertEqual(sub.shipping_topic, "128-354/s10/external/telemetry/+")

    def test_lock_backend_uses_local_shipment_namespace(self):
        import os
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / "backend-api"))
        from app.data.lock_mqtt import LockMqtt

        with patch.dict(os.environ, {"SHIPMENT_MQTT_RUN_ID": "local-s10"}, clear=True):
            self.assertEqual(LockMqtt().run_id, "local-s10")
        with patch.dict(os.environ,
                        {"SHIPMENT_MQTT_RUN_ID": "local-s10", "PUBLIC_MQTT_RUN_ID": "external"},
                        clear=True):
            self.assertEqual(LockMqtt().run_id, "external")

    def test_disabled_seeder_does_not_contact_broker_or_api(self):
        import os
        from unittest.mock import patch
        from shipping import demo_seed

        with patch.dict(os.environ, {"SHIPMENT_DEMO_ENABLED": "0"}, clear=True), \
                patch.object(demo_seed, "seed_demo") as seed:
            demo_seed.main([])
            seed.assert_not_called()

    @unittest.skipUnless(__import__("os").getenv("STACK_TEST_RUNTIME") == "1",
                         "Run against the clean default Docker Compose stack")
    def test_default_running_stack_returns_all_five_shipment_fields(self):
        import os
        import json
        from urllib.request import urlopen

        base = os.getenv("STACK_FRONTEND_URL", "http://127.0.0.1:18080")
        base += "/api/v1/shipments/SHIP-01"

        def read(path):
            with urlopen(base + path, timeout=5) as response:
                return json.load(response)

        self.assertEqual(float(read("/temperature/latest")["item"]["numeric_value"]), 10)
        door = read("/door/latest")["item"]
        self.assertEqual(door["door_status"], "open")
        self.assertTrue(door["alarm_required"])
        self.assertEqual(door["alarm_state"], "confirmed")
        self.assertEqual(read("/state/latest")["item"]["link_state"], "fresh")
        self.assertEqual({r["link_state"] for r in read("/state/history")["items"]},
                         {"stale", "fresh"})
        self.assertEqual(read("/lock"), {"lock_state": "locked", "fresh": True})
