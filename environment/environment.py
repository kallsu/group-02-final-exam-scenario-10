"""Simulate temperature and humidity in a refrigerated shipment container."""

from __future__ import annotations

import time
from threading import Lock

from configurations.device_registry import DEVICE_REGISTRY
from configurations.room_layout import ROOM_LAYOUT, DEVICE_ROOMS


class Environment:
    """Calculate sensor readings from confirmed actuator states and elapsed time."""

    TICK_SECONDS = 30

    TEMPERATURE_START = 12.0
    TEMPERATURE_LIMIT = 8.0
    TEMPERATURE_STEP = 2.0

    HUMIDITY_START = 75.0
    HUMIDITY_LIMIT = 70.0
    HUMIDITY_STEP = 5.0

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = Lock()

        self._rooms = dict(ROOM_LAYOUT)
        self._device_room = dict(DEVICE_ROOMS)

        # These are confirmed actuator states, not requested commands.
        self._states: dict[str, bool] = {}

        self._defaults = {}
        for device_id, spec in DEVICE_REGISTRY.items():
            if spec.kind != "sensor":
                continue

            if spec.metric == "temperature":
                self._defaults[device_id] = self.TEMPERATURE_START
            elif spec.metric == "humidity":
                self._defaults[device_id] = self.HUMIDITY_START
            elif spec.metric in ("door", "communication"):
                self._defaults[device_id] = False if spec.metric == "door" else True

        self._values = dict(self._defaults)
        now = self._clock()
        self._updated = {device_id: now for device_id in self._values}

    def set_disposition(self, rooms: object) -> None:
        """Accept the complete fixed container layout."""

        if not isinstance(rooms, dict) or not rooms:
            raise ValueError("Expected a nonempty rooms object")

        device_room: dict[str, str] = {}
        clean_rooms: dict[str, tuple[str, ...]] = {}

        for room, devices in rooms.items():
            if (
                not isinstance(room, str)
                or not room
                or not isinstance(devices, list)
                or not devices
            ):
                raise ValueError("Each container section needs a name and a nonempty device list")

            for device_id in devices:
                if (
                    not isinstance(device_id, str)
                    or device_id not in DEVICE_REGISTRY
                    or device_id in device_room
                ):
                    raise ValueError(f"Unknown or duplicate device: {device_id}")

                device_room[device_id] = room

            clean_rooms[room] = tuple(devices)

        if set(device_room) != set(DEVICE_REGISTRY):
            raise ValueError("Disposition must include every supported device exactly once")

        with self._lock:
            if self._rooms and self._rooms != clean_rooms:
                raise ValueError("Disposition cannot change while Environment is running")

            self._rooms = clean_rooms
            self._device_room = device_room

    def _profile(self, device_id: str, metric: str):
        """Return (interval, step, target) for the sensor's current control state."""

        if metric == "temperature":
            room = self._device_room[device_id]
            refrigeration_units = [
                item for item in self._rooms[room]
                if item in ("ac1", "ac2", "ac3", "ac4")
            ]

            if not refrigeration_units:
                return None

            if any(self._states.get(item) is True for item in refrigeration_units):
                return (
                    self.TICK_SECONDS,
                    -self.TEMPERATURE_STEP,
                    self.TEMPERATURE_LIMIT,
                )

            if any(item in self._states for item in refrigeration_units):
                return (
                    self.TICK_SECONDS,
                    self.TEMPERATURE_STEP,
                    self.TEMPERATURE_START,
                )

            return None

        if metric == "humidity":
            # The dehumidifier controls humidity across the entire container.
            if self._states.get("f1") is True:
                return (
                    self.TICK_SECONDS,
                    -self.HUMIDITY_STEP,
                    self.HUMIDITY_LIMIT,
                )

            if "f1" in self._states:
                return (
                    self.TICK_SECONDS,
                    self.HUMIDITY_STEP,
                    self.HUMIDITY_START,
                )

        return None

    def _advance(self, device_id: str, now: float) -> None:
        """Apply all complete simulation ticks for one sensor."""

        metric = DEVICE_REGISTRY[device_id].metric

        if metric not in ("temperature", "humidity"):
            return

        profile = self._profile(device_id, metric)

        if profile is None:
            self._updated[device_id] = now
            return

        interval, step, target = profile
        ticks = int(max(0, now - self._updated[device_id]) // interval)

        if ticks == 0:
            return

        value = self._values[device_id] + ticks * step

        if step < 0:
            value = max(target, value)
        else:
            value = min(target, value)

        self._values[device_id] = round(value, 1)
        self._updated[device_id] += ticks * interval

    def _affected_sensors(self, actuator_id: str) -> list[str]:
        """Return only sensors affected by the specified actuator."""

        if actuator_id in ("ac1", "ac2", "ac3", "ac4"):
            room = self._device_room[actuator_id]
            return [
                device_id
                for device_id in self._rooms[room]
                if DEVICE_REGISTRY[device_id].kind == "sensor"
                and DEVICE_REGISTRY[device_id].metric == "temperature"
            ]

        if actuator_id == "f1":
            return [
                device_id
                for device_id, spec in DEVICE_REGISTRY.items()
                if spec.kind == "sensor" and spec.metric == "humidity"
            ]

        # The door alarm does not change environmental readings.
        return []

    def set_actuator_state(self, device_id: str, value: object) -> None:
        """Record an applied actuator state received from its delivery worker."""

        if (
            type(device_id) is not str
            or device_id not in DEVICE_REGISTRY
            or DEVICE_REGISTRY[device_id].kind != "actuator"
        ):
            raise ValueError("Unknown actuator")

        if type(value) is not bool:
            raise ValueError("Actuator state must be a JSON boolean")

        with self._lock:
            if device_id not in self._device_room:
                raise ValueError("Disposition has not been set")

            # Duplicate status reports must not reset a pending simulation tick.
            if self._states.get(device_id) is value:
                return

            now = self._clock()
            affected = self._affected_sensors(device_id)

            previous_profiles = {
                sensor_id: self._profile(
                    sensor_id, DEVICE_REGISTRY[sensor_id].metric
                )
                for sensor_id in affected
            }

            # First account for elapsed time under the previous applied state.
            for sensor_id in affected:
                self._advance(sensor_id, now)

            self._states[device_id] = value

            # Start a fresh interval only when the control profile changes.
            for sensor_id, previous_profile in previous_profiles.items():
                metric = DEVICE_REGISTRY[sensor_id].metric
                if previous_profile != self._profile(sensor_id, metric):
                    self._updated[sensor_id] = now

    def get_telemetry_value(self, device_id: str) -> float | int | bool:
        """Return the latest simulated reading for one sensor."""

        with self._lock:
            if device_id not in self._values:
                raise ValueError("Unknown sensor")

            if device_id not in self._device_room:
                raise ValueError("Disposition has not been set")

            self._advance(device_id, self._clock())
            return self._values[device_id]
