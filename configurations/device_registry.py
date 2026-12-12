"""Supported device catalogue for refrigerated-shipment monitoring.

Provisioning is separate from saved operator registration and connection state.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping
from uuid import UUID

from configurations.command_spec import CommandSpec
from configurations.device_spec import DeviceSpec


_POWER_COMMANDS = MappingProxyType({
    "set_power": CommandSpec(bool, (False, True))
})

_SUPPORTED_SENSOR_METRICS = frozenset((
    "temperature",
    "humidity",
    "door",
    "communication",
))


def _sensor(metric: str, device_type: str, display_name: str) -> DeviceSpec:
    return DeviceSpec(
        kind="sensor",
        metric=metric,
        device_type=device_type,
        display_name=display_name,
    )


def _actuator(device_type: str, display_name: str) -> DeviceSpec:
    return DeviceSpec(
        kind="actuator",
        commands=_POWER_COMMANDS,
        device_type=device_type,
        display_name=display_name,
    )


_devices = {}

for number in range(1, 10):
    _devices[f"t{number}"] = _sensor(
        "temperature",
        "container_temperature_sensor",
        f"Container Temperature Probe {number:02d}",
    )

for number in range(1, 10):
    _devices[f"pm{number}"] = _sensor(
        "humidity",
        "container_humidity_sensor",
        f"Container Humidity Probe {number:02d}",
    )

for number in range(1, 3):
    _devices[f"sm{number}"] = _sensor(
        "door",
        "container_door_sensor",
        f"Container Door Contact {number:02d}",
    )

for number in range(1, 3):
    _devices[f"gl{number}"] = _sensor(
        "communication",
        "communication_monitor",
        f"Shipment Link Monitor {number:02d}",
    )

for number in range(1, 5):
    _devices[f"ac{number}"] = _actuator(
        "refrigeration_unit",
        f"Container Refrigeration Unit {number:02d}",
    )

_devices["f1"] = _actuator(
    "dehumidifier",
    "Container Dehumidifier 01",
)

_devices["f2"] = _actuator(
    "door_alarm",
    "Container Door Alarm 01",
)

DEVICE_REGISTRY: Mapping[str, DeviceSpec] = MappingProxyType(_devices)


SENSOR_METRICS = tuple(dict.fromkeys(
    spec.metric
    for spec in DEVICE_REGISTRY.values()
    if spec.kind == "sensor"
))


ACTUATOR_IDS = frozenset(
    device_id
    for device_id, spec in DEVICE_REGISTRY.items()
    if spec.kind == "actuator"
)


def sensor_matches(device_id: str, metric: str) -> bool:
    """Return whether this ID is a configured sensor for this metric."""

    spec = DEVICE_REGISTRY.get(device_id)
    return (
        spec is not None
        and spec.kind == "sensor"
        and spec.metric == metric
    )


def validate_command(device_id: object, command: object, value: object) -> None:
    """Reject an unknown actuator, command name, or command value."""

    if type(device_id) is not str:
        raise ValueError("device_id must be a string")

    spec = DEVICE_REGISTRY.get(device_id)

    if spec is None or spec.kind != "actuator":
        raise ValueError("Unknown actuator device_id")

    if type(command) is not str:
        raise ValueError("command must be a string")

    command_spec = spec.commands.get(command)

    if command_spec is None:
        raise ValueError(f"Unsupported command for {device_id}: {command}")

    if not command_spec.accepts(value):
        raise ValueError(f"Invalid value for {command}: expected a JSON boolean")


def parse_application_command(payload: object) -> tuple[str, str, bool]:
    """Validate the Application-to-Gateway JSON command shape."""

    if not isinstance(payload, dict) or set(payload) not in (
        {"device_id", "command", "value"},
        {"device_id", "command", "value", "command_id"},
    ):
        raise ValueError("Expected device_id, command, and value")

    device_id = payload["device_id"]
    command = payload["command"]
    value = payload["value"]

    validate_command(device_id, command, value)

    if "command_id" in payload:
        validate_uuid(payload["command_id"])

    return device_id, command, value


def parse_device_command(device_id: str, payload: object) -> tuple[str, bool]:
    """Validate the Gateway-to-actuator JSON command shape."""

    if not isinstance(payload, dict) or set(payload) not in (
        {"command", "value"},
        {"command", "value", "command_id"},
    ):
        raise ValueError("Expected command and value")

    command = payload["command"]
    value = payload["value"]

    validate_command(device_id, command, value)

    if "command_id" in payload:
        validate_uuid(payload["command_id"])

    return command, value


def validate_uuid(value: object) -> None:
    if type(value) is not str:
        raise ValueError("Expected UUID string")

    try:
        if str(UUID(value)) != value:
            raise ValueError("Expected canonical UUID string")
    except (ValueError, AttributeError) as exc:
        raise ValueError("Expected canonical UUID string") from exc


def parse_actuator_status(payload: object) -> dict:
    """Validate live evidence, keeping legacy boolean reports uncorrelated."""

    if type(payload) is bool:
        return {"value": payload}

    fields = {
        "value",
        "report_id",
        "session_id",
        "sequence",
        "command_id",
        "environment_sync",
    }

    if type(payload) is not dict or set(payload) != fields:
        raise ValueError("Invalid actuator status fields")

    if (
        type(payload["value"]) is not bool
        or type(payload["sequence"]) is not int
        or payload["sequence"] <= 0
    ):
        raise ValueError("Invalid actuator status value or sequence")

    if (
        type(payload["environment_sync"]) is not str
        or payload["environment_sync"] not in ("pending", "synced")
    ):
        raise ValueError("Invalid Environment sync state")

    for field in ("report_id", "session_id"):
        validate_uuid(payload[field])

    if payload["command_id"] is not None:
        validate_uuid(payload["command_id"])

    return dict(payload)


def _check_registry() -> None:
    """Fail at startup if any configured device has invalid rules."""

    for device_id, spec in DEVICE_REGISTRY.items():
        if not spec.display_name or not spec.device_type:
            raise RuntimeError(f"Missing device metadata for {device_id}")

        if spec.kind == "sensor":
            if (
                spec.metric not in _SUPPORTED_SENSOR_METRICS
                or spec.commands
            ):
                raise RuntimeError(
                    "Sensor registry entries need a supported metric and no commands"
                )

        elif spec.kind == "actuator":
            command = spec.commands.get("set_power")

            if (
                spec.metric is not None
                or set(spec.commands) != {"set_power"}
                or command.value_type is not bool
                or command.allowed_values != (False, True)
                or any(type(value) is not bool for value in command.allowed_values)
            ):
                raise RuntimeError(
                    "Actuators must support set_power with true and false"
                )


def catalogue_entry(device_id: str) -> dict:
    """Serialise capabilities from trusted provisioning, never browser input."""

    from configurations.room_layout import DEVICE_ROOMS

    spec = DEVICE_REGISTRY[device_id]

    entry = dict(
        device_id=device_id,
        kind=spec.kind,
        device_type=spec.device_type,
        display_name=spec.display_name,
        metric=spec.metric,
        commands={
            name: list(command.allowed_values)
            for name, command in spec.commands.items()
        },
        room=DEVICE_ROOMS[device_id],
    )

    if spec.kind == "sensor":
        entry["interval_seconds"] = {
            "temperature": 10,
            "humidity": 20,
            "door": 5,
            "communication": 10,
        }[spec.metric]

        if spec.metric == "temperature":
            entry.update(min=-30.0, max=50.0, unit="C")

        elif spec.metric == "humidity":
            entry.update(min=0, max=100, unit="%RH")

        elif spec.metric == "door":
            entry.update(unit=None)

        elif spec.metric == "communication":
            entry.update(unit=None)

    return entry


_check_registry()

from configurations.room_layout import validate_layout

validate_layout(DEVICE_REGISTRY)
