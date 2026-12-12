from __future__ import annotations

from devices.sensor import Sensor


class ContainerHumiditySensor(Sensor):
    """Publish refrigerated-container humidity readings."""

    metric = "humidity"
    interval_seconds = 20

    def get_data(self) -> float:
        return float(super().get_data())

    def get_message(self) -> dict:
        return {**super().get_message(), "unit": "%RH"}


# Backward-compatible class name.
Pm25Sensor = ContainerHumiditySensor