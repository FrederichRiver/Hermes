#!/opt/application/venv/bin/python3
"""Foreground DataAgent service entry point for systemd."""

from __future__ import annotations

import signal
import threading
from pathlib import Path
from types import FrameType
from typing import Any

from basic_utils.logging import configure_logging, get_logger
from event_service import create_redis_event_bus


logger = get_logger(__name__)


def main() -> int:
    """Run DataAgent in the foreground until systemd requests shutdown."""
    configure_logging()

    shutdown_requested = threading.Event()
    redis_event_bus: Any | None = None
    data_agent: Any | None = None
    previous_handlers: dict[signal.Signals, Any] = {}
    exit_code = 1

    def request_shutdown(_signum: int, _frame: FrameType | None) -> None:
        shutdown_requested.set()

    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.signal(signum, request_shutdown)

        from data_agent.data_agent import DataAgent

        data_registry = Path(__file__).parent / "data-event.json"
        redis_event_bus = create_redis_event_bus(
            stream_name="data",
            consumer_stream_name="time",
            consumer_group="data-agent",
            registration_file=data_registry,
        )
        redis_event_bus.ping()

        data_agent = DataAgent(event_bus=redis_event_bus)
        data_agent.start()
        logger.info(
            "DataAgent started its Redis Stream consumer and 10-minute "
            "task-registry reload worker."
        )
        shutdown_requested.wait()
        logger.info("DataAgent shutdown requested.")
        exit_code = 0
    except Exception:
        logger.exception("Data service stopped because of an unexpected error.")
    finally:
        if data_agent is not None:
            try:
                data_agent.close()
            except Exception:
                logger.exception("Failed to close DataAgent resources.")
                exit_code = 1
        if redis_event_bus is not None:
            try:
                redis_event_bus.close()
            except Exception:
                logger.exception("Failed to close the Redis event bus.")
                exit_code = 1
        for signum, previous_handler in previous_handlers.items():
            signal.signal(signum, previous_handler)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
