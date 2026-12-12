from __future__ import annotations

from devices.sensor import Sensor


class ContainerDoorSensor(Sensor):
    """Publish container door open/closed readings."""

    metric = "door"
    interval_seconds = 5

    def get_data(self) -> bool:
        value = super().get_data()
        if type(value) is not bool:
            raise ValueError("Door sensor must return a boolean")
        return value


# Backward-compatible class name.
SmokeSensor = ContainerDoorSensor