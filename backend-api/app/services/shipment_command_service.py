"""Authorise and route shipment commands to the matching actuator."""

from app.entities.actuator import ActuatorError

AUTHORISED_ROLES = frozenset({"operator"})

# command name -> (actuator type, requested power value)
COMMAND_ACTIONS = {
    "cool": ("refrigeration", True),
    "stop_cooling": ("refrigeration", False),
    "dehumidify": ("dehumidifier", True),
    "stop_dehumidify": ("dehumidifier", False),
    "activate_alarm": ("door_alarm", True),
    "silence_alarm": ("door_alarm", False),
}

# shipment -> actuator device IDs from configurations/device_registry.py
SHIPMENT_ACTUATORS = {
    "SHIP-01": {
        "refrigeration": "ac1",
        "dehumidifier": "f1",
        "door_alarm": "f2",
    },
    "SHIP-02": {
        "refrigeration": "ac2",
        "dehumidifier": "f1",
        "door_alarm": "f2",
    },
}


class ShipmentCommandService:
    """Validate a shipment command, then forward it to its actuator."""

    def __init__(self, actuator_service):
        self.actuators = actuator_service

    def submit(self, shipment_id, command, role):
        # 1. Reject unauthorised requests first.
        if role not in AUTHORISED_ROLES:
            raise ActuatorError(
                403,
                "forbidden",
                "This role is not authorised to command actuators.",
            )

        # 2. Validate the command.
        action = COMMAND_ACTIONS.get(command)

        if action is None:
            raise ActuatorError(
                400,
                "invalid_command",
                "Unsupported shipment command.",
            )

        # 3. Validate the target shipment.
        devices = SHIPMENT_ACTUATORS.get(shipment_id)

        if devices is None:
            raise ActuatorError(
                404,
                "unknown_shipment",
                "Shipment not found.",
            )

        actuator_type, value = action
        device_id = devices[actuator_type]

        # 4. Forward to the actuator; the existing service publishes to MQTT
        #    and tracks pending -> observed / timed_out.
        result = self.actuators.command(
            device_id,
            {"command": "set_power", "value": value},
        )

        return {
            "shipment_id": shipment_id,
            "command": command,
            "device_id": device_id,
            "requested_value": value,
            "command_id": result["command_id"],
            "command_state": result["state"],
        }