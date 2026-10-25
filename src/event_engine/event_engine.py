from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from typing import Any, Dict, Iterable, Optional

from .event import Event, EventType
from .event_bus import EventBus, InMemoryEventBus
from .event_meta import EventMeta
from .task import TaskMeta


class EventEngine:
    """Lightweight event dispatcher that also executes event-driven tasks."""

    def __init__(
        self,
        bus: Optional[EventBus] = None,
        *,
        event_expiration_seconds: int = Event.DEFAULT_EXPIRATION_SECONDS,
    ) -> None:
        if (
            isinstance(event_expiration_seconds, bool)
            or not isinstance(event_expiration_seconds, int)
            or event_expiration_seconds < 0
        ):
            raise ValueError(
                "event_expiration_seconds must be a non-negative integer."
            )
        self.bus = bus or InMemoryEventBus(stream_name="event")
        self.event_expiration_seconds = event_expiration_seconds
        self.handlers: Dict[str, list[Callable[[Event], None]]] = defaultdict(list)
        self._tasks: list[TaskMeta] = []
        self.running = False

    def register_task(self, task: TaskMeta) -> None:
        """Register a task to be called when one of its triggers is emitted."""
        if not isinstance(task, TaskMeta):
            raise TypeError("task must be a TaskMeta instance.")
        if task in self._tasks:
            raise ValueError("task is already registered.")
        self._tasks.append(task)

    def unregister_task(self, task: TaskMeta) -> None:
        """Unregister a previously registered task."""
        if task in self._tasks:
            self._tasks.remove(task)

    def register(self, event_type: str | EventType, handler: Callable[[Event], None]) -> None:
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        self.handlers[name].append(handler)

    def unregister(self, event_type: str | EventType, handler: Callable[[Event], None]) -> None:
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        handlers = self.handlers.get(name, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit(
        self,
        event_type: str | EventType,
        event_data: Optional[Dict[str, Any]] = None,
        *,
        source: str = "event_engine",
        priority: int = 5,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Event:
        # Normalize event_type to string for the Event factory
        et = event_type.name if isinstance(event_type, EventType) else str(event_type)
        # Create Event using the canonical factory (Event.create)
        event = Event.create(
            event_type=et,
            source=source,
            event_data=event_data or {},
            trace_id=(metadata or {}).get("trace_id") if metadata else None,
            expires_in_seconds=self.event_expiration_seconds,
        )
        # Determine handler key: EventType-like names are registered as strings
        handler_key = (
            event.event_type
            if isinstance(event.event_type, str)
            else event.event_type.name
        )
        for handler in list(self.handlers.get(handler_key, [])):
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
            result_event = Event.create(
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
        event_data: Optional[Dict[str, Any]] = None,
        *,
        source: str = "event_engine",
        priority: int = 5,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Event:
        event = self.emit(
            event_type,
            event_data,
            source=source,
            priority=priority,
            metadata=metadata,
        )
        if hasattr(self.bus, "publish"):
            self.bus.publish(event)
        return event

    def xadd(
        self,
        stream_name: str,
        fields: Mapping[str, str | bytes | int | float],
    ) -> str | bytes:
        """Append fields to a Redis Stream through the configured event bus."""
        return self.bus.xadd(stream_name, fields)

    def enqueue(self, queue_name: str, event: Event) -> None:
        """Add an event to a durable queue through the configured event bus."""
        self.bus.enqueue(queue_name, event)

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    @property
    def subscribers(self) -> Iterable[str]:
        return tuple(self.handlers.keys())

    def __repr__(self) -> str:
        return f"EventEngine(running={self.running}, handlers={len(self.handlers)})"


__all__ = ["Event", "EventEngine", "EventMeta", "EventBus"]
