from fastapi import APIRouter
from pydantic import BaseModel


class ShipmentCommandRequest(BaseModel):
    command: str
    role: str


class ShipmentCommandRoutes:
    """Expose authorised remote commands for a shipment."""

    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1/shipments")

        self.router.add_api_route(
            "/{shipment_id}/commands",
            self.command,
            methods=["POST"],
            status_code=202,
        )

    def command(self, shipment_id: str, body: ShipmentCommandRequest):
        return self.service.submit(shipment_id, body.command, body.role)