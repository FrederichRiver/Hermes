"""进程内事件分发、任务执行和 Redis 发布入口。"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

from .event import EventMeta, EventType
from .event_bus import RedisEventBus
from .task import TaskMeta


class EventEngine:
    """进程内事件分发器和任务执行器。"""

    def __init__(
        self,
        bus: RedisEventBus,
        *,
        event_expiration_seconds: int = EventMeta.DEFAULT_EXPIRATION_SECONDS,
    ) -> None:
        if (
            isinstance(event_expiration_seconds, bool)
            or not isinstance(event_expiration_seconds, int)
            or event_expiration_seconds < 0
        ):
            raise ValueError("event_expiration_seconds must be a non-negative integer.")

        self.bus = bus
        self.event_expiration_seconds = event_expiration_seconds
        self.handlers: dict[str, list[Callable[[EventMeta], None]]] = defaultdict(list)
        self._tasks: list[TaskMeta] = []

    def register_task(self, task: TaskMeta) -> None:
        """注册事件驱动任务。"""
        if not isinstance(task, TaskMeta):
            raise TypeError("task must be a TaskMeta instance.")
        if task in self._tasks:
            raise ValueError("task is already registered.")
        self._tasks.append(task)

    def unregister_task(self, task: TaskMeta) -> None:
        """取消已注册任务。"""
        if task in self._tasks:
            self._tasks.remove(task)

    def register(
        self,
        event_type: str | EventType,
        handler: Callable[[EventMeta], None],
    ) -> None:
        """注册进程内事件处理器。"""
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        self.handlers[name].append(handler)

    def unregister(
        self,
        event_type: str | EventType,
        handler: Callable[[EventMeta], None],
    ) -> None:
        """取消进程内事件处理器。"""
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        handlers = self.handlers.get(name, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit(
        self,
        event_type: str | EventType,
        event_data: dict[str, Any] | None = None,
        *,
        source: str = "event_engine",
        trace_id: str | None = None,
    ) -> EventMeta:
        """创建事件，并只在当前进程内分发处理器和任务。"""
        event_type_name = (
            event_type.name
            if isinstance(event_type, EventType)
            else str(event_type)
        )
        event = EventMeta.create(
            event_type=event_type_name,
            source=source,
            event_data=event_data or {},
            trace_id=trace_id,
            expires_in_seconds=self.event_expiration_seconds,
        )

        for handler in list(self.handlers.get(event.event_type, [])):
            handler(event)

        for task in list(self._tasks):
            if event.event_type not in task.trigger():
                continue

            task._begin_run()
            try:
                result_data = task.run(dict(event.event_data))
                if not isinstance(result_data, dict):
                    raise TypeError("Task.run() must return a dictionary.")
            finally:
                task._end_run()

            result_event = EventMeta.create(
                event_type=task.event_type,
                source=type(task).__name__,
                event_data=result_data,
                trace_id=event.trace_id,
                expires_in_seconds=self.event_expiration_seconds,
            )
            self.bus.publish_stream(result_event)

        return event

    def publish(
        self,
        event_type: str | EventType,
        event_data: dict[str, Any] | None = None,
        *,
        source: str = "event_engine",
        trace_id: str | None = None,
    ) -> EventMeta:
        """在当前进程分发事件，并发布原始事件到 Redis Stream。"""
        event = self.emit(
            event_type,
            event_data,
            source=source,
            trace_id=trace_id,
        )
        self.bus.publish_stream(event)
        return event

    @property
    def subscribers(self) -> Iterable[str]:
        """返回当前进程内已注册处理器的事件类型。"""
        return tuple(self.handlers)

    def __repr__(self) -> str:
        return f"EventEngine(handlers={len(self.handlers)}, tasks={len(self._tasks)})"


__all__ = ["EventMeta", "EventEngine", "RedisEventBus"]
