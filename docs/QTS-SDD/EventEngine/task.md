# 事件驱动任务基类设计

## 概述

`TaskMeta` 定义可由一个或多个事件类型触发的同步任务。任务只负责处理参数并返回结果数据；事件匹配、任务生命周期管理、结果事件创建与发布均由 `EventEngine` 负责。`EventBus` 协议及传输实现属于 EventEngine 模块，Task 不直接持有或调用 EventBus。

DataAgent 启动后消费 Redis Stream 事件，并将收到的事件类型与注册 Task 的 trigger 精确比较；只有匹配时才执行对应任务。DataAgent 不按自身固定间隔调度任务，trigger 的发出时机由事件源控制，时间类 trigger 可由 TimeAgent 发出。

## 功能需求

1. 每个具体 `TaskMeta` 子类必须实现 `run(param: dict[str, Any]) -> dict[str, Any]`。
2. 初始化时传入结果事件类型 `event_type` 和非空 `list[str]` 触发类型 `trigger`。结果事件类型须符合 Event 的三段式命名格式；触发类型只校验字符串类型，不做格式校验。
3. 触发类型通过 `trigger()` 读取，返回列表副本；`add_trigger()` 添加不重复的字符串，`remove_trigger()` 删除匹配项，不存在时保持不变。
4. EventEngine 对 trigger 做完全相等匹配，将输入 Event 的 `event_data` 作为参数字典调用 `run()`。
5. `run()` 返回的字典由 EventEngine 包装为任务的结果事件：事件类型取任务实例的 `event_type`，source 取任务类名，trace_id 沿用触发事件，并通过 EventBus 发布。
6. Task 异常向调用方传播；任务失败时不发布成功结果事件。
7. 同一 Task 实例不可并发运行；并发调用时抛出 `RuntimeError`。EventEngine 在任务正常返回或异常退出后均清除运行状态。
8. 结果事件及 EventEngine 创建的分发事件过期时长由 `event_expiration_seconds` 配置，默认 60 秒。DataAgent 使用 3600 秒。

## 进度与状态

- `progress` 初始值为 `0`，范围为 0 至 100；只要取值有效，任务运行期间或之外都可设置，也允许回退。
- `reset_progress()` 将进度设为 `0`；是否在每次 `run()` 开始时重置由具体任务决定。
- `status()` 返回任务当前是否正在运行。
- 进度值读取与设置、运行状态及触发器访问具备线程安全保护。

## 接口设计

```python
class TaskMeta(ABC):
    def __init__(self, event_type: str, trigger: list[str]) -> None:
        ...

    def trigger(self) -> list[str]:
        ...

    def add_trigger(self, trigger: str) -> None:
        ...

    def remove_trigger(self, trigger: str) -> None:
        ...

    @property
    def progress(self) -> float:
        ...

    @progress.setter
    def progress(self, value: float) -> None:
        ...

    def reset_progress(self) -> None:
        ...

    def status(self) -> bool:
        ...

    @abstractmethod
    def run(self, param: dict[str, Any]) -> dict[str, Any]:
        ...
```

Task 子类只实现业务处理并返回结果数据，不创建事件、不发布事件，也不依赖 EventEngine。EventEngine 负责将结果包装成事件，并通过 EventBus 发布以便下游继续处理。

## 测试要求

单元测试至少覆盖：

- 匹配 trigger 后将事件数据传给 `run()`，并发布类型、载荷及 trace_id 正确的结果事件。
- 不匹配 trigger 时不执行任务。
- 任务失败时保留异常并且不发布结果事件；运行状态恢复为非运行。
- 触发类型的复制、增删、重复输入与非法类型处理。
- 进度边界、无效值、允许回退及运行状态。
- 同一任务实例并发执行被拒绝。
- EventEngine 默认和自定义过期时长正确应用于分发事件及任务结果事件。
