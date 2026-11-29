#!/opt/application/venv/bin/python3
"""Foreground TimeAgent service entry point for systemd."""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import signal
import threading
from types import FrameType
from typing import Any

from basic_utils.logging import configure_logging, get_logger
from event_service import create_redis_event_bus


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


def main() -> int:
    """Run TimeAgent with its one-minute and five-minute timers."""
    configure_logging()

    # 初始化局部状态：准备本函数执行所需的变量。
    shutdown_requested = threading.Event()
    previous_handlers: dict[signal.Signals, Any] = {}
    event_bus: Any | None = None
    time_agent: Any | None = None
    exit_code = 1

    def request_shutdown(_signum: int, _frame: FrameType | None) -> None:
        """request_shutdown：执行对应的业务操作并返回处理结果。"""
        shutdown_requested.set()

    # 捕获并处理本代码段可能出现的异常。
    try:
        # 通过循环遍历或重复处理相关数据。
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.signal(signum, request_shutdown)

        event_bus = create_redis_event_bus(stream_name="time")
        event_bus.ping()
        from time_agent import TimeAgent
        from time_agent.constants import DEFAULT_TIMEZONE

        time_agent = TimeAgent(
            timezone_name=DEFAULT_TIMEZONE,
            event_bus=event_bus,
        )
        logger.info(f"TimeAgent started with status: {time_agent.status()}")

        time_agent.set_timer_interval(0, 60)
        time_agent.start_timer(0)
        logger.info("Started TimeAgent timer 1 with 1min interval.")

        # time_agent.set_timer_interval(1, 300)
        # time_agent.start_timer(1)
        # logger.info("Started TimeAgent timer 2 with a 300-second interval.")

        shutdown_requested.wait()
        logger.info("TimeAgent shutdown requested.")
        exit_code = 0
    # 针对异常类型执行恢复、记录或清理操作。
    except Exception:
        logger.exception("TimeAgent service stopped because of an unexpected error.")
    finally:
        # 根据条件分支处理后续逻辑。
        if time_agent is not None:
            # 捕获并处理本代码段可能出现的异常。
            try:
                time_agent.stop_timers()
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception:
                logger.exception("Failed to stop TimeAgent timers.")
                exit_code = 1
        # 根据条件分支处理后续逻辑。
        if event_bus is not None:
            # 捕获并处理本代码段可能出现的异常。
            try:
                event_bus.close()
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception:
                logger.exception("Failed to close the Redis event bus.")
                exit_code = 1
        # 通过循环遍历或重复处理相关数据。
        for signum, previous_handler in previous_handlers.items():
            signal.signal(signum, previous_handler)
    return exit_code


# 根据条件分支处理后续逻辑。
if __name__ == "__main__":
    raise SystemExit(main())
