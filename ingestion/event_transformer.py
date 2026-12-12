import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from door_events import is_door_event, validate_door, transform_door
from telemetry_event import TelemetryEvent


@dataclass
class ShipmentStateEvent:
    """Represent a shipment communication-state event."""

    event_id: str
    run_id: str
    shipment_id: str
    device_id: str
    link_state: str
    last_state_time: datetime
    observed_at: datetime
    raw_payload: dict


@dataclass
class ShipmentReleaseAuthorizationEvent:
    """Represent a shipment release-authorization event."""

    event_id: str
    run_id: str
    shipment_id: str
    device_id: str
    destination_code: str
    authorised_destination: str
    role: str
    observed_at: datetime
    raw_payload: dict


class EventTransformer:
    """Validate and transform IoT and shipment telemetry."""

    def validate(self, raw):
        """Dispatch validation based on the incoming event format."""

        if not isinstance(raw, dict):
            raise ValueError("Expected an event dictionary")

        if raw.get("type") == "telemetry":
            return self.validate_iot(raw)

        if "authorised_destination" in raw:
            return self.validate_shipment_release(raw)

        if "link_state" in raw:
            return self.validate_shipment_state(raw)

        if is_door_event(raw):
            return validate_door(raw)

        return self.validate_shipment(raw)

    def validate_iot(self, raw):
        """Validate Gateway telemetry for refrigerated-shipment sensors."""

        if not isinstance(raw, dict) or raw.get("type") != "telemetry":
            raise ValueError("Expected a telemetry envelope")

        try:
            if not isinstance(raw["event_id"], str):
                raise ValueError("event_id must be a UUID string")

            UUID(raw["event_id"])

            if "trace_id" in raw:
                UUID(str(raw["trace_id"]))

            device, metric, value, timestamp = (
                raw[key]
                for key in ("device_id", "metric", "value", "timestamp")
            )

            if not isinstance(device, str) or not device.strip():
                raise ValueError("device_id must be a non-empty string")

            if type(timestamp) is not int or timestamp < 0:
                raise ValueError(
                    "timestamp must be a non-negative Unix timestamp"
                )

            datetime.fromtimestamp(timestamp, timezone.utc)

            # Numeric refrigerated-shipment measurements
            if metric in ("temperature", "humidity"):

                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(
                        "Numeric metric requires a finite number"
                    )

                expected_unit = (
                    "C" if metric == "temperature" else "%RH"
                )

                if raw.get("unit") != expected_unit:
                    raise ValueError(
                        f"{metric} requires unit {expected_unit}"
                    )

                if metric == "humidity" and not 0 <= value <= 100:
                    raise ValueError(
                        "Humidity must be between 0 and 100"
                    )

            # Boolean refrigerated-shipment measurements
            elif metric in ("door", "communication"):

                if type(value) is not bool:
                    raise ValueError(
                        "Boolean metric requires a Boolean value"
                    )

                if "unit" in raw:
                    raise ValueError(
                        "Boolean metrics must not include a unit"
                    )

            else:
                raise ValueError("Unknown metric")

        except (KeyError, TypeError, OverflowError, OSError) as exc:
            raise ValueError("Invalid telemetry envelope") from exc

    def _shipment_fields(self, raw):
        """Extract the shipment sensor field, value, and unit."""

        if any(key in raw for key in ("sensor_field", "value", "unit")):
            return raw["sensor_field"], raw["value"], raw["unit"]

        fields = [
            (
                "container_temperature_deg_c",
                "container_temperature",
                "deg C",
            ),
            (
                "container_humidity_pct_rh",
                "container_humidity",
                "%RH",
            ),
        ]

        present = [
            item for item in fields
            if item[0] in raw
        ]

        if len(present) != 1:
            raise ValueError("Expected one shipment sensor reading")

        key, sensor_field, unit = present[0]

        return sensor_field, raw[key], unit

    def validate_shipment(self, raw):
        """Validate numeric and destination shipment events."""

        if not isinstance(raw, dict):
            raise ValueError("Expected a shipment event")

        try:
            for field in ("event_id", "run_id", "device_id"):
                if (
                    not isinstance(raw[field], str)
                    or not raw[field].strip()
                ):
                    raise ValueError(
                        f"{field} must be a non-empty string"
                    )

            sensor_field, value, unit = self._shipment_fields(raw)

            expected_units = {
                "container_temperature": "deg C",
                "container_humidity": "%RH",
                "destination_code": "code",
            }

            if sensor_field not in expected_units:
                raise ValueError("Unknown shipment sensor field")

            if unit != expected_units[sensor_field]:
                raise ValueError("Invalid shipment measurement unit")

            if sensor_field == "destination_code":

                if not isinstance(value, str) or not value.strip():
                    raise ValueError(
                        "Destination code must be a non-empty string"
                    )

            elif (
                type(value) not in (int, float)
                or not math.isfinite(value)
            ):
                raise ValueError(
                    "Shipment value must be a finite number"
                )

            if not isinstance(raw["timestamp"], str):
                raise ValueError(
                    "Shipment timestamp must be an ISO date string"
                )

            timestamp = datetime.fromisoformat(
                raw["timestamp"].replace("Z", "+00:00")
            )

            if timestamp.tzinfo is None:
                raise ValueError(
                    "Shipment timestamp must include a timezone"
                )

        except KeyError as exc:
            raise ValueError(
                f"Missing shipment field: {exc}"
            ) from exc

        except (TypeError, OverflowError) as exc:
            raise ValueError("Invalid shipment event") from exc

    def validate_shipment_state(self, raw):
        """Validate shipment communication-state events."""

        if not isinstance(raw, dict):
            raise ValueError("Expected a shipment state event")

        try:
            for field in (
                "event_id",
                "run_id",
                "device_id",
                "shipment_id",
            ):
                if (
                    not isinstance(raw[field], str)
                    or not raw[field].strip()
                ):
                    raise ValueError(
                        f"{field} must be a non-empty string"
                    )

            if raw["link_state"] not in ("fresh", "stale"):
                raise ValueError(
                    "link_state must be fresh or stale"
                )

            for field in ("timestamp", "last_state_time"):

                if not isinstance(raw[field], str):
                    raise ValueError(
                        f"{field} must be an ISO date string"
                    )

                parsed = datetime.fromisoformat(
                    raw[field].replace("Z", "+00:00")
                )

                if parsed.tzinfo is None:
                    raise ValueError(
                        f"{field} must include a timezone"
                    )

        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                "Invalid shipment state event"
            ) from exc

    def validate_shipment_release(self, raw):
        """Validate shipment release-authorization events."""

        if not isinstance(raw, dict):
            raise ValueError("Expected a shipment release event")

        try:
            for field in (
                "event_id",
                "run_id",
                "device_id",
                "destination_code",
                "authorised_destination",
                "role",
            ):
                if (
                    not isinstance(raw[field], str)
                    or not raw[field].strip()
                ):
                    raise ValueError(
                        f"{field} must be a non-empty string"
                    )

            if not isinstance(raw["timestamp"], str):
                raise ValueError(
                    "timestamp must be an ISO date string"
                )

            timestamp = datetime.fromisoformat(
                raw["timestamp"].replace("Z", "+00:00")
            )

            if timestamp.tzinfo is None:
                raise ValueError(
                    "timestamp must include a timezone"
                )

        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                "Invalid shipment release event"
            ) from exc

    def transform(self, raw):
        """Convert an event into its appropriate database representation."""

        if not isinstance(raw, dict):
            raise ValueError("Expected an event dictionary")

        if raw.get("type") == "telemetry":
            return self.transform_iot(raw)

        if "authorised_destination" in raw:
            return self.transform_shipment_release(raw)

        if "link_state" in raw:
            return self.transform_shipment_state(raw)

        if is_door_event(raw):
            return transform_door(raw)

        return self.transform_shipment(raw)

    def transform_iot(self, raw):
        """Convert refrigerated-shipment IoT telemetry into a database event."""

        metric = raw["metric"]
        value = raw["value"]

        numeric_metrics = ("temperature", "humidity")
        boolean_metrics = ("door", "communication")

        return TelemetryEvent(
            event_id=UUID(raw["event_id"]),
            device_id=raw["device_id"],
            metric=metric,
            observed_at=datetime.fromtimestamp(
                raw["timestamp"],
                timezone.utc,
            ),
            numeric_value=(
                Decimal(str(value))
                if metric in numeric_metrics
                else None
            ),
            boolean_value=(
                value
                if metric in boolean_metrics
                else None
            ),
            unit=raw.get("unit"),
            raw_event=raw,
        )

    def transform_shipment(self, raw):
        """Convert shipment telemetry without changing its raw payload."""

        sensor_field, value, unit = self._shipment_fields(raw)

        is_destination = sensor_field == "destination_code"

        numeric_value = (
            None
            if is_destination
            else Decimal(str(value))
        )

        observed_at = datetime.fromisoformat(
            raw["timestamp"].replace("Z", "+00:00")
        )

        status = "normal"

        if is_destination:
            status = "destination_observed"

        elif (
            sensor_field == "container_temperature"
            and numeric_value > Decimal("8")
        ):
            status = "refrigeration_required"

        elif (
            sensor_field == "container_humidity"
            and numeric_value > Decimal("70")
        ):
            status = "dehumidification_required"

        return {
            "event_id": raw["event_id"],
            "run_id": raw["run_id"],
            "shipment_id": raw.get(
                "shipment_id",
                raw["device_id"],
            ),
            "device_id": raw["device_id"],
            "sensor_field": sensor_field,
            "numeric_value": numeric_value,
            "text_value": value if is_destination else None,
            "unit": unit,
            "observed_at": observed_at,
            "processing_status": status,
            "raw_payload": raw,
        }

    def transform_shipment_state(self, raw):
        """Convert shipment state into a separate state-history record."""

        return ShipmentStateEvent(
            event_id=raw["event_id"],
            run_id=raw["run_id"],
            shipment_id=raw["shipment_id"],
            device_id=raw["device_id"],
            link_state=raw["link_state"],
            last_state_time=datetime.fromisoformat(
                raw["last_state_time"].replace("Z", "+00:00")
            ),
            observed_at=datetime.fromisoformat(
                raw["timestamp"].replace("Z", "+00:00")
            ),
            raw_payload=raw,
        )

    def transform_shipment_release(self, raw):
        """Convert release authorization into a separate event record."""

        return ShipmentReleaseAuthorizationEvent(
            event_id=raw["event_id"],
            run_id=raw["run_id"],
            shipment_id=raw.get(
                "shipment_id",
                raw["device_id"],
            ),
            device_id=raw["device_id"],
            destination_code=raw["destination_code"],
            authorised_destination=raw["authorised_destination"],
            role=raw["role"],
            observed_at=datetime.fromisoformat(
                raw["timestamp"].replace("Z", "+00:00")
            ),
            raw_payload=raw,
        )
