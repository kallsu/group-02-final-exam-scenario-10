from __future__ import annotations

from devices.sensor import Sensor


class CommunicationMonitor(Sensor):
    """Publish whether the shipment communication link is fresh."""

    metric = "communication"
    interval_seconds = 10

    def get_data(self) -> bool:
        value = super().get_data()
        if type(value) is not bool:
            raise ValueError("Communication monitor must return a boolean")
        return value


# Backward-compatible class name.
GasLeakSensor = CommunicationMonitor