from datetime import datetime, timezone


class DoorService:
    """Provide door status and alarm information for a shipment."""

    def __init__(self, repository):
        self.repository = repository

    def latest(self, shipment_id):
        items = self.repository.door_history(shipment_id, 1)

        return {
            "item": items[0] if items else None,
            "checked_at": datetime.now(timezone.utc),
            "shipment_id": shipment_id,
        }

    def history(self, shipment_id, limit=100):
        items = self.repository.door_history(shipment_id, limit)

        return {
            "items": items,
            "total": len(items),
            "shipment_id": shipment_id,
        }