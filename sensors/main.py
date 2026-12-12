"""Start all 22 refrigerated-shipment sensors."""

from __future__ import annotations

import logging
import signal
import time
from urllib.error import URLError

from configurations import logging_configuration  # noqa: F401
from devices.temperature_sensor import ContainerTemperatureSensor
from devices.pm25_sensor import ContainerHumiditySensor
from devices.smoke_sensor import ContainerDoorSensor
from devices.gas_leak_sensor import CommunicationMonitor

logger = logging.getLogger(__name__)


def create_sensors():
    """Create all configured shipment sensors."""

    return (
        [ContainerTemperatureSensor(f"t{i}") for i in range(1, 10)]
        + [ContainerHumiditySensor(f"pm{i}") for i in range(1, 10)]
        + [ContainerDoorSensor(f"sm{i}") for i in range(1, 3)]
        + [CommunicationMonitor(f"gl{i}") for i in range(1, 3)]
    )


def main() -> None:
    """Connect sensors and publish readings on their configured schedules."""

    signal.signal(signal.SIGTERM, signal.default_int_handler)

    sensors = create_sensors()

    for sensor in sensors:
        sensor.start()

    due = {sensor.id: time.monotonic() for sensor in sensors}

    logger.info(
        "Shipment sensors started: %s",
        ", ".join(sensor.id for sensor in sensors),
    )

    try:
        while True:
            now = time.monotonic()

            for sensor in sensors:
                if now >= due[sensor.id]:
                    try:
                        message = sensor.publish_reading()
                    except (OSError, URLError, ValueError, KeyError) as exc:
                        logger.warning(
                            "Reading %s from Environment failed: %s",
                            sensor.id,
                            exc,
                        )
                        message = None

                    if message is not None:
                        logger.info("%s -> %s", sensor.topic, message)
                        due[sensor.id] = now + sensor.interval_seconds

            time.sleep(0.25)

    except KeyboardInterrupt:
        pass

    finally:
        for sensor in sensors:
            sensor.stop()


if __name__ == "__main__":
    main()