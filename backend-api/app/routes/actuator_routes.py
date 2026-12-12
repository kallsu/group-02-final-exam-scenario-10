from fastapi import APIRouter, Body, Header

from app.entities.actuator import ActuatorError


class ActuatorRoutes:
    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1")
        self.router.add_api_route("/actuators", self.actuators, methods=["GET"])
        self.router.add_api_route("/actuators/{device_id}/commands", self.command, methods=["POST"], status_code=202)

    def actuators(self):
        return self.service.actuators()

    def command(self, device_id: str, payload: object = Body(...),
                x_demo_role: str | None = Header(default=None)):
        # Demo check only: the caller supplies the role.
        if x_demo_role != "operator":
            raise ActuatorError(403, "forbidden", "This role is not authorised to command actuators.")
        return self.service.command(device_id, payload)
