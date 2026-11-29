#!/opt/application/venv/bin/python3
"""Foreground DataAgent service entry point for systemd."""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import signal
import threading
from pathlib import Path
from types import FrameType
from typing import Any

from basic_utils.logging import configure_logging, get_logger
from event_service import create_redis_event_bus


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


def main() -> int:
    """Run DataAgent in the foreground until systemd requests shutdown."""
    configure_logging()

    # 初始化局部状态：准备本函数执行所需的变量。
    shutdown_requested = threading.Event()
    redis_event_bus: Any | None = None
    data_agent: Any | None = None
    previous_handlers: dict[signal.Signals, Any] = {}
    exit_code = 1

    def request_shutdown(_signum: int, _frame: FrameType | None) -> None:
        """request_shutdown：执行对应的业务操作并返回处理结果。"""
        shutdown_requested.set()

    # 捕获并处理本代码段可能出现的异常。
    try:
        # 通过循环遍历或重复处理相关数据。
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
    # 针对异常类型执行恢复、记录或清理操作。
    except Exception:
        logger.exception("Data service stopped because of an unexpected error.")
    finally:
        # 根据条件分支处理后续逻辑。
        if data_agent is not None:
            # 捕获并处理本代码段可能出现的异常。
            try:
                data_agent.close()
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception:
                logger.exception("Failed to close DataAgent resources.")
                exit_code = 1
        # 根据条件分支处理后续逻辑。
        if redis_event_bus is not None:
            # 捕获并处理本代码段可能出现的异常。
            try:
                redis_event_bus.close()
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
