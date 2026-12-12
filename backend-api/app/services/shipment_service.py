from datetime import datetime, timezone


class ShipmentService:
    """Provide shipment telemetry, state history, and release protection."""

    def __init__(self, repository, lock=None):
        self.repository = repository
        self.lock = lock

    def lock_state(self, shipment_id):
        if self.lock is None:
            return {"lock_state": "unknown", "fresh": False}
        return self.lock.state(shipment_id)

    # --------------------------------------------------
    # NUMERIC SHIPMENT TELEMETRY
    # --------------------------------------------------

    def latest(self, shipment_id):
        event = self.repository.latest(shipment_id)

        return {
            "item": event,
            "checked_at": datetime.now(timezone.utc),
        }

    def latest_temperature(self, shipment_id):
        return {
            "item": self.repository.latest_temperature(shipment_id),
            "checked_at": datetime.now(timezone.utc),
        }

    def history(self, shipment_id, limit=100):
        events = self.repository.history(shipment_id, limit)

        return {
            "items": events,
            "total": len(events),
            "shipment_id": shipment_id,
        }

    def get_by_event_id(self, event_id):
        return self.repository.get_by_event_id(event_id)

    # --------------------------------------------------
    # SHIPMENT COMMUNICATION STATE
    # --------------------------------------------------

    def latest_state(self, shipment_id):
        event = self.repository.latest_state(shipment_id)

        return {
            "item": event,
            "checked_at": datetime.now(timezone.utc),
            "shipment_id": shipment_id,
        }

    def state_history(self, shipment_id, limit=100):
        events = self.repository.state_history(shipment_id, limit)

        return {
            "items": events,
            "total": len(events),
            "shipment_id": shipment_id,
        }

    def get_state_by_event_id(self, event_id):
        return self.repository.state_by_event_id(event_id)

    # --------------------------------------------------
    # SHIPMENT RELEASE AUTHORIZATION
    # --------------------------------------------------

    def release(self, shipment_id, destination_code, role):
        """Allow release only when state and stored authorization pass."""

        state = self.repository.latest_state(shipment_id)

        # Fail closed when communication state is unavailable.
        if state is None:
            return {
                "shipment_id": shipment_id,
                "release_status": "denied",
                "reason": "communication_state_unavailable",
                "message": (
                    "Shipment release denied: "
                    "communication state is unavailable."
                ),
            }

        # Stale communication always takes priority.
        if state["link_state"] != "fresh":
            return {
                "shipment_id": shipment_id,
                "release_status": "denied",
                "reason": "stale_communication",
                "link_state": state["link_state"],
                "source_event_id": state["event_id"],
                "last_state_time": state["last_state_time"],
                "message": (
                    "Shipment release denied: "
                    "communication state is stale."
                ),
            }

        # Retrieve the latest stored X08 authorization.
        authorizations = (
            self.repository.release_authorization_history(
                shipment_id,
                limit=1,
            )
        )

        if not authorizations:
            return {
                "shipment_id": shipment_id,
                "release_status": "denied",
                "reason": "authorization_unavailable",
                "message": (
                    "Shipment release denied: "
                    "no authorization record is available."
                ),
            }

        authorization = authorizations[0]

        # The requested destination must match both X08 fields.
        if (
            destination_code != authorization["destination_code"]
            or destination_code != authorization["authorised_destination"]
        ):
            return {
                "shipment_id": shipment_id,
                "release_status": "denied",
                "reason": "unauthorized_destination",
                "authorization_event_id": authorization["event_id"],
                "message": (
                    "Shipment release denied: "
                    "destination does not match authorization."
                ),
            }

        # The stored event must identify an operator.
        if role != "operator" or authorization["role"] != "operator":
            return {
                "shipment_id": shipment_id,
                "release_status": "denied",
                "reason": "unauthorized_role",
                "authorization_event_id": authorization["event_id"],
                "message": (
                    "Shipment release denied: "
                    "operator authorization is required."
                ),
            }

        # The reported lock state, not this reply, shows whether it opened.
        sent = self.lock is not None and self.lock.unlock(shipment_id)

        return {
            "shipment_id": shipment_id,
            "lock_command": "sent" if sent else "not_sent",
            "release_status": "released",
            "reason": "authorized",
            "link_state": state["link_state"],
            "source_event_id": state["event_id"],
            "authorization_event_id": authorization["event_id"],
            "last_state_time": state["last_state_time"],
            "destination_code": destination_code,
            "message": "Shipment release authorized.",
        }
