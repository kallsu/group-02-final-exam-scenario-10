from __future__ import annotations

from devices.sensor import Sensor


class ContainerTemperatureSensor(Sensor):
    """Publish refrigerated-container temperature readings in Celsius."""

    metric = "temperature"
    interval_seconds = 10

    def get_data(self) -> float:
        return float(super().get_data())

    def get_message(self) -> dict:
        return {**super().get_message(), "unit": "C"}


# Backward-compatible class name.
TemperatureSensor = ContainerTemperatureSensor