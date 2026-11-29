"""进程内事件调度层：内存 handler 分发与事件驱动任务（TaskMeta）执行。

与 RedisEventBus 的分层关系：bus 负责跨进程传输（Redis Stream），
EventEngine 只负责当前进程内的编排——把事件分发给内存 handler、驱动
TaskMeta 任务执行，并把任务结果事件经 bus 发布回 Stream。
"""

# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from typing import Any, Dict, Iterable, Optional

from .event import EventMeta, EventType
from .event_bus import RedisEventBus
from .task import TaskMeta


class EventEngine:
    """Lightweight event dispatcher that also executes event-driven tasks."""

    def __init__(
        self,
        bus: RedisEventBus,
        *,
        event_expiration_seconds: int = EventMeta.DEFAULT_EXPIRATION_SECONDS,
    ) -> None:
        # 过期时间必须是非负整数；排除 bool 是因为 bool 是 int 的子类，
        # True/False 混进来会静默变成 1/0 秒。
        if (
            isinstance(event_expiration_seconds, bool)
            or not isinstance(event_expiration_seconds, int)
            or event_expiration_seconds < 0
        ):
            raise ValueError(
                "event_expiration_seconds must be a non-negative integer."
            )
        # 初始化局部状态：准备本函数执行所需的变量。
        self.bus = bus
        self.event_expiration_seconds = event_expiration_seconds
        # 内存路由表：event_type -> 本进程内的 handler 列表。
        # 与 bus 的 JSON 注册表是两套独立机制：这里的订阅只在当前进程生效。
        self.handlers: Dict[str, list[Callable[[EventMeta], None]]] = defaultdict(list)
        self._tasks: list[TaskMeta] = []
        # FIXME(遗留): running 标志目前没有任何读取方，start()/stop() 之外
        # 不产生实际效果。
        self.running = False

    def register_task(self, task: TaskMeta) -> None:
        """Register a task to be called when one of its triggers is emitted."""
        # 根据条件分支处理后续逻辑。
        if not isinstance(task, TaskMeta):
            raise TypeError("task must be a TaskMeta instance.")
        # 拒绝重复登记：同一任务实例被触发两次会造成重复的结果事件。
        if task in self._tasks:
            raise ValueError("task is already registered.")
        self._tasks.append(task)

    def unregister_task(self, task: TaskMeta) -> None:
        """Unregister a previously registered task."""
        # 未登记时静默忽略，便于关闭流程中无脑调用。
        if task in self._tasks:
            self._tasks.remove(task)

    def register(self, event_type: str | EventType, handler: Callable[[EventMeta], None]) -> None:
        # EventType 枚举统一归一化为字符串键，与 emit 中的查表方式对齐。
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        self.handlers[name].append(handler)

    def unregister(self, event_type: str | EventType, handler: Callable[[EventMeta], None]) -> None:
        """unregister：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        name = event_type.name if isinstance(event_type, EventType) else str(event_type)
        handlers = self.handlers.get(name, [])
        # 根据条件分支处理后续逻辑。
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
    ) -> EventMeta:
        """在进程内分发事件并驱动匹配的任务。

        FIXME(遗留): priority 参数从未被使用，仅保留在签名中。

        注意：本方法只创建事件并在进程内分发，不会把原始事件写入 Redis
        Stream；只有任务的结果事件会经 bus 发布。
        """
        # Normalize event_type to string for the EventMeta factory
        et = event_type.name if isinstance(event_type, EventType) else str(event_type)
        # Create EventMeta using the canonical factory (EventMeta.create)
        event = EventMeta.create(
            event_type=et,
            source=source,
            event_data=event_data or {},
            # metadata 目前只承载 trace_id，用于串起同一业务链路。
            trace_id=(metadata or {}).get("trace_id") if metadata else None,
            expires_in_seconds=self.event_expiration_seconds,
        )
        # Determine handler key: EventType-like names are registered as strings
        handler_key = (
            event.event_type
            if isinstance(event.event_type, str)
            else event.event_type.name
        )
        # list(...) 复制一份再迭代：handler 内部可能 register/unregister，
        # 直接遍历原列表会因并发修改而漏调或重复调用。
        for handler in list(self.handlers.get(handler_key, [])):
            handler(event)
        # 任务驱动：trigger 匹配当前事件类型的任务依次执行。
        for task in list(self._tasks):
            # 根据条件分支处理后续逻辑。
            if event.event_type not in task.trigger():
                continue
            # _begin_run/_end_run 管理任务进度状态；run 抛异常时 _end_run
            # 仍执行（finally），异常继续向调用方传播且不发布结果事件，
            # 与 CDD-Event 文档约定一致。
            task._begin_run()
            # 捕获并处理本代码段可能出现的异常。
            try:
                result_data = task.run(dict(event.event_data))
                # 根据条件分支处理后续逻辑。
                if not isinstance(result_data, dict):
                    raise TypeError("Task.run() must return a dictionary.")
            finally:
                task._end_run()
            # 结果事件：类型取任务声明的 EVENT_TYPE，source 取任务类名，
            # 继承触发事件的 trace_id 以维持链路追踪。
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
        event_data: Optional[Dict[str, Any]] = None,
        *,
        source: str = "event_engine",
        priority: int = 5,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> EventMeta:
        """分发事件，并尝试通过 bus 发布。

        FIXME(遗留): RedisEventBus 没有 publish 方法，下面的 hasattr 判断
        恒为 False，因此当前行为与 emit() 完全等价——原始事件并不会真正
        写入 Redis Stream。
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        event = self.emit(
            event_type,
            event_data,
            source=source,
            priority=priority,
            metadata=metadata,
        )
        # 根据条件分支处理后续逻辑。
        if hasattr(self.bus, "publish"):
            self.bus.publish(event)
        return event

    def xadd(
        self,
        stream_name: str,
        fields: Mapping[str, str | bytes | int | float],
    ) -> str | bytes:
        """Append fields to a Redis Stream through the configured event bus."""
        # 纯透传：便于只持有 engine 的调用方直接写流。
        return self.bus.xadd(stream_name, fields)

    def enqueue(self, queue_name: str, event: EventMeta) -> None:
        """Add an event to a durable queue through the configured event bus."""
        # FIXME(遗留): Redis List 队列路径，仅为旧代码兼容保留。
        self.bus.enqueue(queue_name, event)

    def start(self) -> None:
        # 仅翻转 running 标志；真正的消费循环在 RedisEventBus.start() 中。
        self.running = True

    def stop(self) -> None:
        """stop：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.running = False

    @property
    def subscribers(self) -> Iterable[str]:
        """返回当前有内存 handler 的事件类型列表。"""
        return tuple(self.handlers.keys())

    def __repr__(self) -> str:
        """__repr__：执行对应的业务操作并返回处理结果。"""
        return f"EventEngine(running={self.running}, handlers={len(self.handlers)})"


# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = ["EventMeta", "EventEngine", "RedisEventBus"]
