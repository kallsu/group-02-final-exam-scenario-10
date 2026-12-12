"""Correlate requested commands with independently received live reports."""

from datetime import datetime, timezone
from collections import deque
from threading import RLock
import time
from uuid import UUID, uuid4

from app.entities.actuator import ActuatorError, command_request, public_status
from app.entities.actuator_transport_port import ActuatorTransportPort


class ActuatorService:
    REPORT_HISTORY_LIMIT = 256
    REPORT_FRESHNESS_SECONDS = 15
    COMMAND_TIMEOUT_SECONDS = 10

    def __init__(
        self,
        registrations,
        transport: ActuatorTransportPort,
        clock=time.monotonic,
        utcnow=lambda: datetime.now(timezone.utc),
    ):
        self.registrations = registrations
        self.transport = transport
        self.clock = clock
        self.utcnow = utcnow

        self._lock = RLock()
        self._observed = {}
        self._commands = {}
        self._sessions = {}
        self._reports = {}
        self._retired_sessions = {}
        self._generation = 0

    def start(self):
        self.transport.start(self.receive, self.reconnected)

    def stop(self):
        self.transport.stop()

    def reconnected(self):
        """Invalidate observations received before the latest reconnection."""
        with self._lock:
            self._generation += 1

    def _registered(self):
        return {
            row["device_id"]: row
            for row in self.registrations.registrations()["registrations"]
            if row["kind"] == "actuator"
        }

    def _expire(self, device_id):
        """Expire a command that has not received matching live confirmation."""
        command = self._commands.get(device_id)

        if (
            command
            and command["state"] == "pending"
            and self.clock() - command["monotonic"]
            >= self.COMMAND_TIMEOUT_SECONDS
        ):
            command["state"] = "timed_out"

    def command(self, device_id, payload):
        """Handle ordinary HTTP actuator commands with a generated UUID."""
        value = command_request(device_id, payload)
        return self._dispatch_command(device_id, value, str(uuid4()))

    def command_with_id(self, device_id, value, command_id):
        """Dispatch an internal command with a persistent UUID.

        Used by trusted backend workflows such as shipment alarm dispatch.
        This method is not exposed as an HTTP request field.
        """
        if type(value) is not bool:
            raise ActuatorError(
                400,
                "invalid_request",
                "Actuator value must be a JSON boolean.",
            )

        try:
            parsed_id = UUID(command_id)
        except (ValueError, TypeError, AttributeError):
            raise ActuatorError(
                400,
                "invalid_request",
                "Command ID must be a valid UUID.",
            ) from None

        if str(parsed_id) != command_id:
            raise ActuatorError(
                400,
                "invalid_request",
                "Command ID must use canonical UUID format.",
            )

        # Reuse the existing registry and command validation.
        command_request(
            device_id,
            {"command": "set_power", "value": value},
        )

        return self._dispatch_command(device_id, value, command_id)

    def _dispatch_command(self, device_id, value, command_id):
        """Validate registration, record the command, then publish it."""
        registered = self._registered().get(device_id)

        if registered is None:
            raise ActuatorError(
                409,
                "not_registered",
                "Register this actuator before issuing commands.",
            )

        if registered["activation"] != "active":
            raise ActuatorError(
                503,
                "service_unavailable",
                "Gateway activation is unavailable or pending.",
            )

        with self._lock:
            self._expire(device_id)

            existing = self._commands.get(device_id)

            # A retry with the same command ID must not publish a duplicate
            # while the original command is still awaiting confirmation.
            if existing and existing.get("state") == "pending":
                if (
                    existing.get("command_id") == command_id
                    and existing.get("value") is value
                ):
                    return {
                        "command_id": command_id,
                        "state": existing["state"],
                    }

                raise ActuatorError(
                    409,
                    "command_pending",
                    "A command is already pending for this actuator.",
                )

            command = {
                "command_id": command_id,
                "value": value,
                "state": "pending",
                "requested_at": self.utcnow(),
                "monotonic": self.clock(),
            }

            # Record before publish because callbacks can confirm the command
            # before the MQTT publication call returns.
            self._commands[device_id] = command

        try:
            published = self.transport.publish(
                {
                    "device_id": device_id,
                    "command": "set_power",
                    "value": value,
                    "command_id": command_id,
                },
                timeout=2,
            )
        except Exception:
            published = False

        if not published:
            with self._lock:
                # Independent live evidence proves application even if
                # publication acknowledgement was lost.
                if command["state"] != "observed":
                    command["state"] = "publication_failed"

                    raise ActuatorError(
                        503,
                        "publication_failed",
                        "MQTT publication was not acknowledged.",
                    )

        return {
            "command_id": command_id,
            "state": "pending",
        }

    def receive(self, payload):
        """Accept a live actuator report and correlate matching commands."""
        device_id, report = public_status(payload)

        if (
            not self.transport.connected
            or device_id not in self._registered()
        ):
            return

        with self._lock:
            if "report_id" in report:
                history, reports = self._reports.setdefault(
                    device_id,
                    (deque(), set()),
                )

                retired = self._retired_sessions.setdefault(
                    device_id,
                    set(),
                )

                current = self._sessions.get(device_id)
                session = report["session_id"]

                if (
                    report["report_id"] in reports
                    or session in retired
                    or (
                        current
                        and session == current[0]
                        and report["sequence"] <= current[1]
                    )
                ):
                    return

                if current and session != current[0]:
                    retired.add(current[0])

                self._sessions[device_id] = (
                    session,
                    report["sequence"],
                )

                if len(history) == self.REPORT_HISTORY_LIMIT:
                    reports.remove(history.popleft())

                history.append(report["report_id"])
                reports.add(report["report_id"])

            # Retain the command ID so that persistent workflows can reconcile
            # database commands against fresh physical actuator reports.
            self._observed[device_id] = {
                "value": report["value"],
                "command_id": report.get("command_id"),
                "received_at": self.utcnow(),
                "environment_sync": report.get(
                    "environment_sync",
                    "unknown",
                ),
                "monotonic": self.clock(),
                "generation": self._generation,
            }

            self._expire(device_id)
            command = self._commands.get(device_id)

            if (
                command
                and command["state"] == "pending"
                and report.get("command_id") == command["command_id"]
                and report["value"] is command["value"]
            ):
                command["state"] = "observed"

    def observed_report(self, device_id):
        """Return a fresh live report for trusted internal workflows.

        Returns None if no report exists, the MQTT connection is unavailable,
        the report belongs to an older connection, or the report is stale.
        """
        with self._lock:
            observed = self._observed.get(device_id)

            if observed is None:
                return None

            fresh = (
                self.transport.connected
                and observed["generation"] == self._generation
                and self.clock() - observed["monotonic"]
                < self.REPORT_FRESHNESS_SECONDS
            )

            if not fresh:
                return None

            return {
                "device_id": device_id,
                "value": observed["value"],
                "command_id": observed["command_id"],
                "received_at": observed["received_at"],
                "environment_sync": observed["environment_sync"],
            }

    def actuators(self):
        """Return the existing public actuator status projection."""
        registered = self._registered()

        with self._lock:
            states = []

            for device_id, registration in sorted(registered.items()):
                self._expire(device_id)
                observed = self._observed.get(device_id)

                if observed is None:
                    projection = {
                        "state": "unknown",
                        "value": None,
                        "received_at": None,
                        "environment_sync": "unknown",
                    }
                else:
                    fresh = (
                        self.transport.connected
                        and observed["generation"] == self._generation
                        and self.clock() - observed["monotonic"]
                        < self.REPORT_FRESHNESS_SECONDS
                    )

                    projection = {
                        key: observed[key]
                        for key in (
                            "value",
                            "received_at",
                            "environment_sync",
                        )
                    }

                    projection["state"] = (
                        "fresh" if fresh else "stale"
                    )

                command = self._commands.get(device_id)

                states.append(
                    {
                        "device_id": device_id,
                        "activation": registration["activation"],
                        "observed": projection,
                        "command": {
                            key: value
                            for key, value in command.items()
                            if key != "monotonic"
                        } if command else None,
                    }
                )

            return {"actuators": states}
