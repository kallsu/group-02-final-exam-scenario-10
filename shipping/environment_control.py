
"""Environmental control rules for refrigerated shipments."""

TEMPERATURE_LIMIT_C = 8
HUMIDITY_LIMIT_RH = 70


def evaluate_temperature(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("Temperature must be numeric")

    active = value > TEMPERATURE_LIMIT_C

    return {
        "actuator": "refrigeration",
        "command": "cool",
        "state": "on" if active else "off",
        "before": value,
        "after": value - 2 if active else value,
        "unit": "deg C",
    }


def evaluate_humidity(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("Humidity must be numeric")

    if not 0 <= value <= 100:
        raise ValueError("Humidity must be between 0 and 100")

    active = value > HUMIDITY_LIMIT_RH

    return {
        "actuator": "dehumidifier",
        "command": "dehumidify",
        "state": "on" if active else "off",
        "before": value,
        "after": value - 5 if active else value,
        "unit": "%RH",
    }
