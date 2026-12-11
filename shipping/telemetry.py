
"""Create synthetic shipment telemetry events."""

from datetime import datetime, timezone


def create_telemetry_event(
    event_id,
    run_id,
    device_id,
    sensor_type,
    value,
    unit,
    command,
    sensor_field,
):
    """Create a shipment event while preserving its original event ID."""

    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("event_id must be a non-empty string")

    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("Telemetry value must be numeric")

    return {
        "event_id": event_id,
        "run_id": run_id,
        "device_id": device_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sensor_type": sensor_type,
        "value": value,
        "unit": unit,
        "command": command,
        "sensor_field": sensor_field,
    }


def telemetry_topic(run_id, device_id):
    return f"128-354/s10/{run_id}/telemetry/{device_id}"


def command_topic(run_id, device_id):
    return f"128-354/s10/{run_id}/command/{device_id}"


def state_topic(run_id, device_id):
    return f"128-354/s10/{run_id}/state/{device_id}"
