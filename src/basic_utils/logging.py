"""Configure application logging for foreground services."""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import logging
import os
import sys
import threading


# 模块级状态初始化：集中声明配置、常量或缓存。
_MANAGED_HANDLER_ATTRIBUTE = "_hermes_logging_handler"
_CONFIGURATION_LOCK = threading.RLock()
_LOG_FORMAT = "{asctime} {levelname} {name}: {message}"
_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"


def _resolve_level(level: int | str | None) -> int:
    """_resolve_level：执行对应的业务操作并返回处理结果。"""
    # 根据条件分支处理后续逻辑。
    if level is None:
        level = os.environ.get("LOG_LEVEL", "INFO")

    # 根据条件分支处理后续逻辑。
    if isinstance(level, str):
        resolved_level = logging.getLevelName(level.upper())
        # 根据条件分支处理后续逻辑。
        if not isinstance(resolved_level, int):
            raise ValueError(f"Invalid logging level: {level}")
        return resolved_level

    # 根据条件分支处理后续逻辑。
    if not isinstance(level, int):
        raise TypeError("level must be an integer, a level name, or None")

    return level


def configure_logging(level: int | str | None = None) -> None:
    """Configure the root logger to write formatted records to stdout."""
    # 使用上下文管理器安全管理资源与生命周期。
    with _CONFIGURATION_LOCK:
        root_logger = logging.getLogger()
        root_logger.setLevel(_resolve_level(level))

        # 通过循环遍历或重复处理相关数据。
        for handler in list(root_logger.handlers):
            # 根据条件分支处理后续逻辑。
            if getattr(handler, _MANAGED_HANDLER_ATTRIBUTE, False):
                root_logger.removeHandler(handler)
                handler.close()

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(
            logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT, style="{")
        )
        setattr(console_handler, _MANAGED_HANDLER_ATTRIBUTE, True)
        root_logger.addHandler(console_handler)


def get_logger(module_name: str) -> logging.Logger:
    """Return a standard logger identified by its module name."""
    # 根据条件分支处理后续逻辑。
    if not module_name:
        raise ValueError("module_name must not be empty")

    return logging.getLogger(module_name)
