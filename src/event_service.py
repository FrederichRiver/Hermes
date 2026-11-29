#!/opt/application/venv/bin/python3
"""Foreground event-engine service entry point for systemd."""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import importlib
import os
import signal
import threading
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING, Any

from basic_utils.logging import configure_logging, get_logger

# 根据条件分支处理后续逻辑。
if TYPE_CHECKING:
    from event_engine.event_bus import RedisEventBus
    from event_engine.event_engine import EventEngine


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)
_STARTUP_STREAM = "event"
_DEFAULT_REDIS_URL = "redis://localhost:6379/0"


def create_redis_event_bus(
    url: str | None = None,
    *,
    default_url: str = _DEFAULT_REDIS_URL,
    stream_name: str = "event",
    consumer_stream_name: str | None = None,
    consumer_group: str | None = None,
    registration_file: str | Path | None = None,
    poll_interval: float = 60,
) -> RedisEventBus:
    """Create an authenticated Redis event bus.

    Args:
        url: Optional Redis URL, which takes precedence over ``REDIS_URL``.
        default_url: Fallback URL used when ``REDIS_URL`` is not set.
        stream_name: Redis Stream used when publishing events.
        consumer_stream_name: Optional Redis Stream consumed by this module.
        consumer_group: Optional consumer group for Stream consumption.
        registration_file: Optional JSON file mapping event types to handlers.
        poll_interval: Interval in seconds for reloading the registration file.

    Returns:
        The configured ``RedisEventBus``. The Redis client is managed internally.

    Raises:
        KeyError: If ``REDIS_USERNAME`` or ``REDIS_PASSWORD`` is not set.
        RuntimeError: If the ``redis`` package is unavailable.
    """
    # 捕获并处理本代码段可能出现的异常。
    try:
        redis = importlib.import_module("redis")
    # 针对异常类型执行恢复、记录或清理操作。
    except ModuleNotFoundError as error:
        # 根据条件分支处理后续逻辑。
        if error.name != "redis":
            raise
        raise RuntimeError(
            "redis package is required to create a Redis event bus."
        ) from error

    from event_engine.event_bus import RedisEventBus

    # 初始化局部状态：准备本函数执行所需的变量。
    redis_url = (
        url
        if url is not None
        else os.environ.get("REDIS_URL", default_url)
    )
    redis_client = redis.Redis.from_url(
        redis_url,
        username=os.environ["REDIS_USERNAME"],
        password=os.environ["REDIS_PASSWORD"],
        decode_responses=False,
        socket_connect_timeout=5,
        socket_timeout=5,
    )
    return RedisEventBus(
        redis_client,
        stream_name=stream_name,
        consumer_stream_name=consumer_stream_name,
        consumer_group=consumer_group,
        registration_file=registration_file,
        poll_interval=poll_interval,
    )


def main() -> int:
    """Run the event engine in the foreground until systemd requests shutdown."""
    configure_logging()

    # 初始化局部状态：准备本函数执行所需的变量。
    shutdown_requested = threading.Event()
    event_bus: RedisEventBus | None = None
    event_engine: EventEngine | None = None
    previous_handlers: dict[signal.Signals, Any] = {}

    def request_shutdown(_signum: int, _frame: FrameType | None) -> None:
        """request_shutdown：执行对应的业务操作并返回处理结果。"""
        shutdown_requested.set()

    # 捕获并处理本代码段可能出现的异常。
    try:
        # 通过循环遍历或重复处理相关数据。
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.signal(signum, request_shutdown)

        from event_engine.event_engine import EventEngine

        event_bus = create_redis_event_bus(stream_name=_STARTUP_STREAM)
        event_bus.ping()

        event_engine = EventEngine(bus=event_bus)
        event_engine.start()
        startup_event = event_engine.emit(
            "hermes.system.startup",
            {"pid": os.getpid()},
            source="event_service",
        )
        stream_entry_id = event_engine.xadd(_STARTUP_STREAM, startup_event.to_envelope())
        logger.info(
            f"Event engine started; startup event stored with ID {stream_entry_id}."
        )
        shutdown_requested.wait()
        logger.info("Event engine shutdown requested.")
        return 0
    # 针对异常类型执行恢复、记录或清理操作。
    except Exception:
        logger.exception("Event service stopped because of an unexpected error.")
        return 1
    finally:
        # 通过循环遍历或重复处理相关数据。
        for signum, previous_handler in previous_handlers.items():
            signal.signal(signum, previous_handler)
        # 根据条件分支处理后续逻辑。
        if event_engine is not None:
            event_engine.stop()
        # 根据条件分支处理后续逻辑。
        if event_bus is not None:
            event_bus.close()


# 根据条件分支处理后续逻辑。
if __name__ == "__main__":
    raise SystemExit(main())
