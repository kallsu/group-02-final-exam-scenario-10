import logging
from threading import current_thread
from time import monotonic


class Worker:
    """Transform queued events and record their database outcomes."""

    def __init__(self, queue, store, transformer):
        self.queue = queue
        self.store = store
        self.transformer = transformer

    def process(self, raw, trace):
        """Process IoT, shipment, state, release, and door events."""
        name = current_thread().name

        with trace.lock:
            wait = max(
                0,
                int((monotonic() - trace.enqueued_at) * 1000)
            )

            trace.record(
                self.store,
                "transform_started",
                "started",
                worker_name=name,
                duration_ms=wait,
            )

        try:
            event = self.transformer.transform(raw)

        except Exception as exc:
            trace.record(
                self.store,
                "transform_failed",
                "failed",
                worker_name=name,
                error=exc,
            )
            return

        trace.record(
            self.store,
            "transform_succeeded",
            "succeeded",
            worker_name=name,
        )

        trace.record(
            self.store,
            "database_write_started",
            "started",
            worker_name=name,
        )

        started = monotonic()

        try:
            is_shipment = (
                isinstance(event, dict)
                or hasattr(event, "link_state")
                or hasattr(event, "authorised_destination")
                or hasattr(event, "door_status")
            )

            if is_shipment:
                raw_inserted = self.store.insert_shipment_raw(raw)

                if not raw_inserted:
                    trace.record(
                        self.store,
                        "database_duplicate",
                        "duplicate",
                        worker_name=name,
                        duration_ms=max(
                            0,
                            int((monotonic() - started) * 1000),
                        ),
                    )
                    return

                if isinstance(event, dict):
                    inserted = self.store.insert_shipment(event)

                elif hasattr(event, "link_state"):
                    inserted = self.store.insert_shipment_state(event)

                elif hasattr(event, "door_status"):
                    inserted = self.store.insert_shipment_door(event)

                else:
                    inserted = self.store.insert_shipment_release(event)

            else:
                # Existing IoT telemetry path.
                inserted = self.store.insert(event)

        except Exception as exc:
            error = RuntimeError(
                f"Database write failed ({type(exc).__name__})"
            )

            trace.record(
                self.store,
                "database_write_failed",
                "failed",
                worker_name=name,
                duration_ms=max(
                    0,
                    int((monotonic() - started) * 1000),
                ),
                error=error,
            )
            return

        trace.record(
            self.store,
            "database_inserted" if inserted else "database_duplicate",
            "succeeded" if inserted else "duplicate",
            worker_name=name,
            duration_ms=max(
                0,
                int((monotonic() - started) * 1000),
            ),
        )

    def run(self):
        """Consume queue entries and continue after unexpected errors."""
        while True:
            raw, trace = self.queue.get()

            try:
                self.process(raw, trace)

            except Exception:
                logging.exception("Unexpected worker error")

            finally:
                self.queue.task_done()