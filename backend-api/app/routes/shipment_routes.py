
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field


class ShipmentReleaseRequest(BaseModel):
    """Validate a shipment release request."""

    model_config = ConfigDict(extra="forbid")

    destination_code: str = Field(min_length=1, max_length=50)
    role: str = Field(min_length=1, max_length=30)


class ShipmentRoutes:
    """Expose shipment telemetry, state history, and release APIs."""

    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1/shipments")

        self.router.add_api_route(
            "/{shipment_id}/latest",
            self.latest,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/temperature/latest",
            self.latest_temperature,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/history",
            self.history,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/events/{event_id}",
            self.get_by_event_id,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/state/latest",
            self.latest_state,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/state/history",
            self.state_history,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/state/events/{event_id}",
            self.get_state_by_event_id,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/lock",
            self.lock_state,
            methods=["GET"],
        )

        self.router.add_api_route(
            "/{shipment_id}/release",
            self.release,
            methods=["POST"],
        )

    # --------------------------------------------------
    # NUMERIC TELEMETRY
    # --------------------------------------------------

    def latest(self, shipment_id: str):
        return self.service.latest(shipment_id)

    def lock_state(self, shipment_id: str):
        return self.service.lock_state(shipment_id)

    def latest_temperature(self, shipment_id: str):
        return self.service.latest_temperature(shipment_id)

    def history(
        self,
        shipment_id: str,
        limit: int = Query(100, ge=1, le=1000),
    ):
        return self.service.history(shipment_id, limit)

    def get_by_event_id(self, event_id: str):
        event = self.service.get_by_event_id(event_id)

        if event is None:
            raise HTTPException(
                status_code=404,
                detail="Shipment event not found",
            )

        return event

    # --------------------------------------------------
    # COMMUNICATION STATE
    # --------------------------------------------------

    def latest_state(self, shipment_id: str):
        return self.service.latest_state(shipment_id)

    def state_history(
        self,
        shipment_id: str,
        limit: int = Query(100, ge=1, le=1000),
    ):
        return self.service.state_history(shipment_id, limit)

    def get_state_by_event_id(self, event_id: str):
        event = self.service.get_state_by_event_id(event_id)

        if event is None:
            raise HTTPException(
                status_code=404,
                detail="Shipment state event not found",
            )

        return event

    # --------------------------------------------------
    # RELEASE PROTECTION
    # --------------------------------------------------

    def release(
        self,
        shipment_id: str,
        request: ShipmentReleaseRequest,
    ):
        return self.service.release(
            shipment_id=shipment_id,
            destination_code=request.destination_code,
            role=request.role,
        )
