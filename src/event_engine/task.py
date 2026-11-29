"""事件驱动任务基类及任务执行状态管理。"""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import math
import threading
from abc import ABC, abstractmethod
from typing import Any

from .event import EventMeta

class TaskMeta(ABC):
    """声明任务触发器、结果事件类型及运行进度的抽象基类。

    Args:
        event_type: 符合事件格式的三段式成功结果事件类型。
        trigger: 至少一个字符串类型的触发事件。
    """

    def __init__(self, event_type: str, trigger: list[str]) -> None:
        """初始化任务触发器和运行状态。

        Args:
            event_type: 任务成功结果事件的类型。
            trigger: 至少一个字符串类型的触发事件。

        Raises:
            TypeError: event_type 不是字符串，trigger 不是列表或元素不是字符串。
            ValueError: trigger 为空时抛出。
            EventFormatError: 结果事件类型格式不合法时抛出。
        """
        # 根据条件分支处理后续逻辑。
        if not isinstance(event_type, str):
            raise TypeError("event_type must be a string.")
        EventMeta.validate_event_type(event_type)

        # 初始化局部状态：准备本函数执行所需的变量。
        self._state_lock = threading.Lock()
        self.event_type = event_type
        self._trigger: list[str] = []
        self._progress = 0.0
        self._is_running = False
        # 根据条件分支处理后续逻辑。
        if not isinstance(trigger, list):
            raise TypeError("trigger must be a list of strings.")
        # 根据条件分支处理后续逻辑。
        if not trigger:
            raise ValueError("trigger must contain at least one event type.")
        # 根据条件分支处理后续逻辑。
        if any(not isinstance(value, str) for value in trigger):
            raise TypeError("each trigger must be a string.")
        self._trigger = list(dict.fromkeys(trigger))

    def trigger(self) -> list[str]:
        """返回任务触发类型列表的副本。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            return list(self._trigger)

    def add_trigger(self, trigger: str) -> None:
        """向任务中增加一个触发类型；已存在时保持不变。"""
        # 根据条件分支处理后续逻辑。
        if not isinstance(trigger, str):
            raise TypeError("trigger must be a string.")
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            # 根据条件分支处理后续逻辑。
            if self._is_running:
                raise RuntimeError(
                    "trigger cannot be changed while the task is running."
                )
            # 根据条件分支处理后续逻辑。
            if trigger not in self._trigger:
                self._trigger.append(trigger)

    def remove_trigger(self, trigger: str) -> None:
        """删除匹配的触发类型；不存在时保持不变。"""
        # 根据条件分支处理后续逻辑。
        if not isinstance(trigger, str):
            raise TypeError("trigger must be a string.")
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            # 根据条件分支处理后续逻辑。
            if self._is_running:
                raise RuntimeError(
                    "trigger cannot be changed while the task is running."
                )
            # 根据条件分支处理后续逻辑。
            if trigger in self._trigger:
                self._trigger.remove(trigger)

    @property
    def progress(self) -> float:
        """返回当前运行进度，范围为 0 至 100。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            return self._progress

    @progress.setter
    def progress(self, value: float) -> None:
        """设置进度，取值范围为 0 至 100。"""
        # 根据条件分支处理后续逻辑。
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("progress must be a number.")

        # 捕获并处理本代码段可能出现的异常。
        try:
            progress = float(value)
        # 针对异常类型执行恢复、记录或清理操作。
        except OverflowError as exc:
            raise ValueError("progress must be between 0 and 100.") from exc

        # 根据条件分支处理后续逻辑。
        if not math.isfinite(progress) or not 0 <= progress <= 100:
            raise ValueError("progress must be a finite number between 0 and 100.")

        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            self._progress = progress

    def reset_progress(self) -> None:
        """将任务进度重置为 0。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            self._progress = 0.0

    def status(self) -> bool:
        """返回任务当前是否正在运行。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            return self._is_running

    @abstractmethod
    def run(self, param: dict[str, Any]) -> dict[str, Any]:
        """使用任务参数处理工作并返回结果数据。

        Args:
            param: 当前触发事件的业务数据，具体字段由任务定义。

        Returns:
            用于构造 Task 结果事件的数据字典。
        """
        raise NotImplementedError

    def _begin_run(self) -> None:
        """标记任务开始运行。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            # 根据条件分支处理后续逻辑。
            if self._is_running:
                raise RuntimeError("this task instance is already running.")
            self._is_running = True

    def _end_run(self) -> None:
        """标记任务运行结束。"""
        # 使用上下文管理器安全管理资源与生命周期。
        with self._state_lock:
            self._is_running = False


# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = ["TaskMeta"]
