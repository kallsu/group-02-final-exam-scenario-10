from dataclasses import dataclass
from datetime import datetime

DOOR_STATES = ("open", "closed")


@dataclass
class ShipmentDoorEvent:
    """Represent a door-status reading and its alarm decision."""

    event_id: str
    run_id: str
    shipment_id: str
    device_id: str
    door_status: str
    arrival_authorised: bool
    alarm_required: bool
    observed_at: datetime
    raw_payload: dict


def is_door_event(raw):
    """Recognise S10-X07 (door_status key) and S10-X03 (sensor_field)."""
    return isinstance(raw, dict) and (
        "door_status" in raw or raw.get("sensor_field") == "door_status"
    )


def _door_value(raw):
    return raw["door_status"] if "door_status" in raw else raw.get("value")


def _parse_time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO date string")

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")

    return parsed


def validate_door(raw):
    """Validate a shipment door-status event."""
    try:
        for field in ("event_id", "run_id", "device_id"):
            if not isinstance(raw[field], str) or not raw[field].strip():
                raise ValueError(f"{field} must be a non-empty string")

        if "shipment_id" in raw and (
            not isinstance(raw["shipment_id"], str)
            or not raw["shipment_id"].strip()
        ):
            raise ValueError("shipment_id must be a non-empty string")

        if _door_value(raw) not in DOOR_STATES:
            raise ValueError("door_status must be open or closed")

        if (
            "arrival_authorised" in raw
            and type(raw["arrival_authorised"]) is not bool
        ):
            raise ValueError("arrival_authorised must be a Boolean")

        _parse_time(raw["timestamp"])

    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Invalid shipment door event") from exc


def transform_door(raw):
    """Convert a door event; open without authorised arrival needs an alarm."""
    door_status = _door_value(raw)
    authorised = raw.get("arrival_authorised", False)

    return ShipmentDoorEvent(
        event_id=raw["event_id"],
        run_id=raw["run_id"],
        shipment_id=raw.get("shipment_id", raw["device_id"]),
        device_id=raw["device_id"],
        door_status=door_status,
        arrival_authorised=authorised,
        alarm_required=door_status == "open" and not authorised,
        observed_at=_parse_time(raw["timestamp"]),
        raw_payload=raw,
    )