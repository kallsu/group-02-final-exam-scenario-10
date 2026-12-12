"""Dispatch persistent shipment door alarms through the actuator service."""

import logging
from threading import Event, Lock, Thread


logger = logging.getLogger(__name__)


class DoorAlarmDispatcher:
    """Reliably dispatch and reconcile shipment door-alarm commands.

    Alarm commands are persisted by DoorRepository. The actuator command ID
    is reused across retries and backend restarts. An alarm is only marked
    confirmed after a fresh physical actuator report matches its command ID
    and requested ON value.
    """

    DEFAULT_DEVICE_ID = "f2"
    DEFAULT_LEASE_SECONDS = 30
    DEFAULT_POLL_INTERVAL = 1.0

    def __init__(
        self,
        repository,
        actuator_service,
        device_id=DEFAULT_DEVICE_ID,
        lease_seconds=DEFAULT_LEASE_SECONDS,
        poll_interval=DEFAULT_POLL_INTERVAL,
    ):
        if not isinstance(device_id, str) or not device_id:
            raise ValueError("A valid alarm actuator device ID is required.")

        if type(lease_seconds) is not int or lease_seconds < 1:
            raise ValueError("lease_seconds must be a positive integer.")

        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or poll_interval <= 0
        ):
            raise ValueError("poll_interval must be positive.")

        self.repository = repository
        self.actuator_service = actuator_service
        self.device_id = device_id
        self.lease_seconds = lease_seconds
        self.poll_interval = float(poll_interval)

        self._stop_event = Event()
        self._thread = None
        self._lifecycle_lock = Lock()

    @staticmethod
    def _command_id(alarm):
        """Normalize PostgreSQL UUID values into canonical strings."""
        command_id = alarm.get("command_id")

        if command_id is None:
            raise ValueError("Alarm has no persistent command ID.")

        return str(command_id)

    def _matching_confirmation(self, command_id):
        """Check whether a fresh physical report confirms this exact command."""
        report = self.actuator_service.observed_report(self.device_id)

        if report is None:
            return False

        return (
            report.get("command_id") == command_id
            and report.get("value") is True
        )

    def reconcile_pending(self):
        """Reconcile saved commands against fresh physical actuator reports."""
        alarms = self.repository.pending_alarm_commands()
        confirmed = 0

        for alarm in alarms:
            try:
                command_id = self._command_id(alarm)

                if self._matching_confirmation(command_id):
                    updated = self.repository.mark_alarm_confirmed(
                        alarm["alarm_event_id"],
                        command_id,
                    )

                    if updated:
                        confirmed += 1
                        logger.info(
                            "Door alarm confirmed: alarm_event_id=%s",
                            alarm["alarm_event_id"],
                        )

            except Exception:
                logger.exception(
                    "Could not reconcile door alarm: alarm_event_id=%s",
                    alarm.get("alarm_event_id"),
                )

        return confirmed

    def dispatch_one(self):
        """Claim and dispatch one alarm, or reconcile an existing confirmation."""
        alarm = self.repository.claim_alarm(
            lease_seconds=self.lease_seconds
        )

        if alarm is None:
            return None

        alarm_event_id = alarm["alarm_event_id"]

        try:
            command_id = self._command_id(alarm)

            # A previous backend process may have delivered this command.
            # Check fresh physical evidence before publishing it again.
            if self._matching_confirmation(command_id):
                self.repository.mark_alarm_confirmed(
                    alarm_event_id,
                    command_id,
                )
                logger.info(
                    "Recovered door alarm confirmation: alarm_event_id=%s",
                    alarm_event_id,
                )
                return "confirmed"

            # Always reuse the UUID stored in PostgreSQL.
            self.actuator_service.command_with_id(
                self.device_id,
                True,
                command_id,
            )

            # The actuator may report before command_with_id returns.
            if self._matching_confirmation(command_id):
                self.repository.mark_alarm_confirmed(
                    alarm_event_id,
                    command_id,
                )
                logger.info(
                    "Door alarm confirmed: alarm_event_id=%s",
                    alarm_event_id,
                )
                return "confirmed"

            updated = self.repository.mark_alarm_pending(
                alarm_event_id,
                command_id,
            )

            if not updated:
                logger.warning(
                    "Alarm state changed before pending update: %s",
                    alarm_event_id,
                )

            return "pending"

        except Exception as exc:
            logger.exception(
                "Door alarm dispatch failed: alarm_event_id=%s",
                alarm_event_id,
            )

            # Keep the persistent command UUID for the next attempt.
            try:
                self.repository.release_alarm_for_retry(
                    alarm_event_id,
                    str(alarm.get("command_id")),
                    exc,
                )
            except Exception:
                logger.exception(
                    "Could not release alarm for retry: alarm_event_id=%s",
                    alarm_event_id,
                )

            return "retry"

    def run_once(self):
        """Perform one reconciliation and dispatch cycle."""
        confirmed = self.reconcile_pending()
        dispatch_result = self.dispatch_one()

        return {
            "confirmed": confirmed,
            "dispatch": dispatch_result,
        }

    def _run(self):
        """Background polling loop."""
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("Door alarm dispatcher cycle failed.")

            self._stop_event.wait(self.poll_interval)

    def start(self):
        """Start the dispatcher background thread exactly once."""
        with self._lifecycle_lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event.clear()

            self._thread = Thread(
                target=self._run,
                name="door-alarm-dispatcher",
                daemon=True,
            )
            self._thread.start()

        logger.info("Door alarm dispatcher started.")

    def stop(self, timeout=5):
        """Stop the background thread cleanly."""
        with self._lifecycle_lock:
            thread = self._thread

            if thread is None:
                return

            self._stop_event.set()

        thread.join(timeout=timeout)

        with self._lifecycle_lock:
            if not thread.is_alive():
                self._thread = None
                logger.info("Door alarm dispatcher stopped.")
            else:
                logger.warning(
                    "Door alarm dispatcher did not stop within %.1f seconds.",
                    timeout,
                )
