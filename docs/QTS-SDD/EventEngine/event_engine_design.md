# EventEngine 模块设计

## 模块结构

```text
EventEngine
├── event.py
│   └── Event
├── event_bus.py
│   └── EventBus
├── event_engine.py
│   └── EventEngine
└── task.py
    └── TaskMeta
```

## 概述

EventEngine 提供事件定义、事件分发及事件驱动任务的基础能力。任务订阅一个或多个完整事件类型；收到匹配事件后同步执行任务，并可在执行期间报告进度。任务返回的数据由 EventEngine 包装为结果事件并发布到配置的 EventBus，结果事件可以继续触发下游任务，形成事件链。

## 公共约束

1. 事件类型使用三段式点分格式 `<领域>.<实体>.<动作>`，与 `docs/EventEngine/CDD-Event.md` 定义一致。
2. EventEngine 接收外部事件、分发已注册处理器，并同步运行 trigger 匹配的 Task；Task 不依赖 EventEngine，也不自行创建或发布事件。
3. EventEngine 将 Task 的返回字典包装为其配置的结果事件类型，并通过 EventBus 发布。结果事件可再次触发 EventEngine 或 Agent 中注册的任务。
4. `event_expiration_seconds` 控制 EventEngine 创建的输入分发事件和任务结果事件的过期时间，默认沿用 Event 的 60 秒；DataAgent 将其设为 3600 秒。
5. Task 的执行和结果事件发布均为同步操作；本设计不提供后台线程或持久化进度。
6. EventEngine 负责任务处理而不负责计时；TimeAgent 只提供时间相关方法并产生时间事件，不运行业务 Task。DataAgent 等业务 Agent 可产生事件并处理由其他事件触发的任务。
7. EventBus 协议及其传输实现属于 EventEngine 模块，定义于 `event_engine.event_bus`；Task 只返回结果数据，由 EventEngine 统一调用 EventBus 发布结果。

## 子模块

- [task.py：事件驱动任务基类](./task.md)

## 兼容性与依赖

- Python 3.10+。
- 依赖 `event_engine.event.Event` 和 `event_engine.event_engine.EventEngine`。

## 参考

- [EventMeta 类设计](../../EventEngine/CDD-Event.md)
- [系统架构](../../system-framework.md)
