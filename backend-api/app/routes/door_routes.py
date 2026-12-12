from fastapi import APIRouter, Query


class DoorRoutes:
    """Expose shipment door status and alarm events."""

    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1/shipments")

        self.router.add_api_route(
            "/{shipment_id}/door/latest", self.latest, methods=["GET"]
        )
        self.router.add_api_route(
            "/{shipment_id}/door/history", self.history, methods=["GET"]
        )

    def latest(self, shipment_id: str):
        return self.service.latest(shipment_id)

    def history(
        self,
        shipment_id: str,
        limit: int = Query(100, ge=1, le=1000),
    ):
        return self.service.history(shipment_id, limit)