# DataAgent 源码服务定义

## 概述

本文定义将原 `data_engine` 模块更名为 `data_agent`，并采用与 `event_engine` 相同的源码目录布局。`data_service.py` 作为 systemd 前台服务入口，创建 Redis Stream 消费者及 `DataAgent`。DataAgent 不依赖 TimeAgent 事件总线；启动后监听注入的 Redis Stream，并每 10 分钟重新读取 `src/data-agent-tasks.json` 中的 trigger 与 Task 配置。Redis 路由处理器映射单独存放在 `src/data-event.json`。每次收到事件时，DataAgent 将事件类型与已注册 Task 的 trigger 做精确匹配；仅当收到匹配事件时，才在当前进程中调用相应的 `TaskMeta`。DataAgent 不按内部固定间隔定时运行任务；时间类 trigger 由事件源（例如 TimeAgent）按其自身规则发出。任务返回抓取结果，由 EventEngine 包装为 `data.stocklist.finish` 事件并写入 `data` Stream，DataAgent 再将股票列表写入 MySQL 的 `stock_list` 表。DataAgent 也消费新浪财经历史日K完成事件，将经验证的日线记录写入 `stock_daily`。

任务配对在 DataAgent 内存中去重和管理；Redis Stream 事件分发通过通配处理器将事件交给 DataAgent，由其检查当前 trigger 集合。现有完成事件处理、数据库表操作及数据校验逻辑继续保留。

职责边界：TimeAgent 只提供时间相关方法并产生时间事件，不执行业务任务。DataAgent 消费 Redis 事件并运行匹配的 Task；trigger 事件可由任意事件源产生，DataAgent 不控制触发计划。Task 仅返回结果数据，由 EventEngine 通过其模块内定义的 EventBus 发布结果事件。DataAgent 创建的事件（包括任务结果事件）有效期为 3600 秒；其他 EventEngine 实例默认沿用 Event 的 60 秒有效期。

DataAgent 使用单一布尔属性 `status` 表示运行状态：初始化及停止后为 `False`，成功启动后为 `True`。事件分发及任务注册表重载线程仅在 `status` 为 `True` 时工作；启动失败会恢复为 `False`。`close()` 将状态置为 `False` 并执行资源清理。

## 需求

1. Python 包名由 `data_engine` 改为 `data_agent`，源码直接位于仓库 `src/data_agent/`，部署后位于 `/opt/application/src/data_agent/`。
2. 服务入口位于 `/opt/application/src/data_service.py`，以前台方式运行，由 systemd 控制生命周期。
3. 服务通过 `REDIS_URL`、`REDIS_USERNAME` 和 `REDIS_PASSWORD` 连接 Redis；地址缺省为 `redis://localhost:6379/0`，用户名和密码必须由环境提供。
4. DataAgent 不创建或依赖 TimeAgent 事件总线；仅消费注入的 Redis Stream 事件总线。
5. DataAgent 启动时读取一次 `src/data-agent-tasks.json`，之后每 600 秒重读；该周期仅用于刷新任务注册配置，不用于定时执行 Task。文件使用数组配置 `{ "trigger": "<事件类型>", "task": "<data_agent.tasks 中的类名>" }`；重复的 trigger/Task 配对在内存中去重。文件无法读取或格式非法时记录错误并保留最近一次有效配置。Redis 路由文件 `src/data-event.json` 使用 JSON 对象将事件类型（可包含 `"*"` 通配路由）映射到 DataAgent 注册的 handler key。
6. 每次收到 Redis 事件，DataAgent 将事件类型与内存中的 trigger/Task 映射精确比较；匹配后通过 `EventEngine` 执行对应任务，不匹配则不运行任务。Task 结果事件通过 EventEngine 模块中的 EventBus 发布。DataAgent 配置的 EventEngine 将其创建的分发事件和任务结果事件均设为 3600 秒后过期。
7. 所有具体 Task 类名使用 `Task` 前缀，SSE 股票代码任务命名为 `TaskSSEStockCode`。任务结果事件类型在 Task 初始化时传给 `TaskMeta` 并保存在实例的 `event_type` 属性中；事件类型符合三段式格式，但不要求 `task.` 前缀，本任务使用 `data.stocklist.finish`。`run(param: dict[str, Any])` 将抓取结果规范化为 `{"stock_list": [{"code": "...", "name": "...", "publish_date": "..."}], "table_name": "stock_list"}`，把 SSE 字段 `list_date` 改名为 `publish_date` 并返回数据。任务所需的输入字段从 `param` 读取；无用的 Event 参数不传入 `run()`。Task 不依赖 EventEngine，也不自行创建或发布事件；EventEngine 将触发 Event 的 `event_data` 作为参数字典传入任务，并将返回数据包装为实例 `event_type` 对应的事件，写入 `data` Stream。
8. `TaskMeta` 初始化时接收实例结果事件类型和至少一个字符串触发类型；结果事件类型只需符合 Event 的三段式格式，不要求 `task.` 前缀。进度初始化为 `0`。触发类型通过 `trigger()` 读取，通过 `add_trigger(str)` 增加，通过 `remove_trigger(str)` 删除匹配项；删除不存在的类型时不改变配置。触发器只要求是字符串，不强制校验三段命名格式。进度可在任务运行时或其他时机设置，允许回退；`reset_progress()` 无参数地将进度设为 `0`，`status()` 返回是否正在运行。EventEngine 开始运行任务时不修改进度；任务可在 `run()` 开始时调用 `reset_progress()`，并按自身逻辑更新进度。EventEngine 不强制覆盖成功任务的进度值。
9. DataAgent 使用 `data` Stream 接收任务触发事件和 `data.stocklist.finish` 结果事件，校验结果中的 `table_name` 为 `stock_list`，并将 `stock_list` 转换为该表接口所需字段后进行校验、归一化和事务性 upsert。保留对既有 `data.task.finished` 事件的兼容处理；历史的 `data.fetch.requested` 直接抓取方式不再作为服务触发流程。
10. DataAgent 消费 `task_type="historical_kline"` 且 `source="sina"` 的 `data.task.finished` 事件，将 `rows` 委托给 `stock_daily` 表操作对象，在单个事务中按 `(symbol, trade_date)` 幂等写入。
11. `stock_daily` 表使用 `StockDailyBar` 字段，并以 `(symbol, trade_date)` 为主键或唯一键；表须由部署/数据库初始化流程预先创建。
12. 服务使用现有 `SERVER_NAME` 白名单策略选择数据库，生产机名称须以 `Ubuntu_` 开头；主机、端口、用户名和密码可由 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USERNAME`、`MYSQL_PASSWORD` 配置，用户名缺省为 `stock`，密码缺省为空。
13. 服务停止时停止 Redis Stream 消费和 10 分钟任务配置重载线程，关闭 DataAgent 管理的数据库连接，并关闭 Redis 事件总线；初始化或运行异常必须写入日志并以非零状态退出。
14. DataAgent 使用唯一布尔属性 `status` 表示运行状态：初始和停止时为 `False`，启动成功时为 `True`；不得另设 `_started`、`_closed` 等并行生命周期标记。启动失败时恢复为 `False`，`close()` 停止工作线程并将状态设为 `False`。
15. 服务日志写入标准输出，由 `journald` 收集。
16. 不要求部署时安装 `hermes-data-engine` 或 `hermes-data-agent` 分发包；依赖库须已存在于服务使用的 Python 虚拟环境。
17. Redis 事件总线通过 `event_service.create_redis_event_bus()` 创建；DataAgent 入口通过总线执行 ping，并在服务停止时关闭其内部 Redis 客户端。
18. `data_agent.models` 使用 SQLAlchemy 声明式 ORM 定义数据表、列类型与主键；ORM 表模型类名必须以 `Table` 开头。当前仅定义 `TableStockList`，其 `__tablename__` 为 `stock_list`；其他数据行模型不注册为 ORM 表。
19. `data_agent.db_manager.DBManager.create_table(model)` 使用 SQLAlchemy 和 MySQL `root` 账户单独创建传入 ORM 模型对应的表；不提供批量 `create_all` 接口。数据库名称复用 `SERVER_NAME` 白名单策略，root 密码从 `MYSQL_ROOT_PASSWORD` 读取，未设置时按空密码处理。目标数据库必须预先创建，建表操作不得删除或重建已有表。
20. `dm` 是独立的数据库表管理命令，安装项目后支持 `dm create <tablename>` 和 `dm drop <tablename>`。命令根据 `Base` 已注册的 ORM 模型及其 `__tablename__` 识别目标表，不为每张表维护单独的命令分支；找不到对应模型时明确报错并列出可用表名。内部接口 `create(model, tablename)` 和 `drop(model, tablename)` 均校验表名与模型声明一致，分别调用 `DBManager.create_table(model)` 和 `DBManager.drop_table(model)`。该命令不是 systemd 数据服务入口；`drop` 会删除指定表及其数据。

ORM 表名和主键约定如下：

| 模型 | 表名 | 主键 |
|---|---|---|
| `TableStockList` | `stock_list` | `stock_code` |

## 源码布局

部署目录遵循以下结构，应用源码根目录即 Python 模块搜索路径：

```text
/opt/application/src/
├── data_service.py
├── dm.py
├── data-event.json
├── data-agent-tasks.json
├── data_agent/
│   ├── __init__.py
│   ├── data_agent.py
│   ├── time-events.json (旧配置文件，DataAgent 不再加载)
│   ├── constants.py
│   ├── mysql_meta.py
│   ├── db_manager.py
│   ├── mysql_table.py
│   ├── models.py
│   ├── stock_tables.py
│   └── tasks/
│       ├── __init__.py
│       └── task_sse_stock_code.py
├── event_engine/
    └── ...
└── website_agent/
    └── src/
        └── website_agent/
            └── ...
```

项目内引用统一使用 `data_agent.*`，不保留 `data_engine` 兼容导入路径。

## ORM 数据表与初始化入口

`models.py` 中的 ORM 模型继承共享的 `Base`，通过 `Mapped[...]` 与 `mapped_column()` 声明列和主键。当前仅包含 `TableStockList`，映射到 `stock_list` 表，并以 `stock_code` 为主键；`SymbolInfo`、`StockDailyBar` 和 `FundNav` 仍是数据行模型，不由 ORM 建表入口创建。

`DBManager.from_env()` 读取 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_ROOT_PASSWORD`，并调用现有 `SERVER_NAME` 解析逻辑选择 `test` 或 `stock_data` 数据库。root 密码环境变量缺省为空，适用于本地免密 MySQL。`DBManager.create_table(model)` 和 `DBManager.drop_table(model)` 分别单独创建和删除传入模型对应的表。安装根目录的命令行工具后，`dm` 根据 `Base` 注册表中的 `__tablename__` 查找 ORM 模型；新增 ORM 表模型后即可使用对应表名，无需修改命令分发逻辑。`create(model, tablename)` 和 `drop(model, tablename)` 均校验表名与模型声明是否一致；不匹配或未注册时明确失败。`drop` 会删除该表及其数据，请谨慎执行。命令不负责数据库本身创建、结构迁移或已有表变更。

```console
python -m pip install -e .
dm create stock_list
dm drop stock_list
```

从仓库根目录执行安装命令后即可使用 `dm`。`stock_list` 为示例；未来新增 ORM 表后，可将对应的 `__tablename__` 传给 `create` 或 `drop` 子命令。

## systemd 服务示例

服务单元以前台方式启动，不使用 daemonize、PID 文件或应用内自动重启。

```ini
[Unit]
Description=Hermes DataAgent service
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/application
EnvironmentFile=/etc/hermes/data-service.env
ExecStart=/opt/application/venv/bin/python3 /opt/application/src/data_service.py
Restart=on-failure
RestartSec=5
KillSignal=SIGTERM
TimeoutStopSec=30
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

运行配置可通过受限权限的 `/etc/hermes/data-service.env` 提供，例如 `SERVER_NAME=Ubuntu_production`、`MYSQL_HOST=172.18.0.2`、`MYSQL_PORT=3306`、`MYSQL_USERNAME=stock`、`MYSQL_PASSWORD`、`REDIS_URL=redis://172.18.0.7:6379/0`、`REDIS_USERNAME` 和 `REDIS_PASSWORD`。Ubuntu Docker Compose 的默认值使用 `SERVER_NAME=Ubuntu_docker` 和 `MYSQL_HOST=172.18.0.2`；这些值可由部署环境覆盖。`SERVER_NAME` 仍负责选择数据库名；连接用户名和密码由环境变量提供。

## 兼容性与依赖

- Python 3.10+。
- `event_engine`、`website_agent` 源码与 Redis 客户端 `redis`。
- ORM 库 `SQLAlchemy` 2.x 和 MySQL 驱动 `PyMySQL`。
- SSE 抓取任务使用 `event_engine.TaskMeta` 和 `SiteSSE`；具体任务类名以 `Task` 开头。任务初始化时向 `TaskMeta` 传入实例 `event_type` 和非空触发器列表，进度初始化为 `0`。Task 通过 `trigger()` 读取触发列表，通过 `add_trigger()` 和 `remove_trigger()` 修改；触发器仅校验字符串类型，不强制要求特定段数。`run(param: dict[str, Any])` 接收触发事件的业务数据字典，不接收 Event；由 `EventEngine` 登记并调用任务，再将返回结果包装为 Task 实例 `event_type` 的事件。进度可以回退，且由 Task 自行管理，查询运行状态使用 `status()`，重置进度使用 `reset_progress()`。DataAgent 的 Redis handler 路由配置位于 `src/data-event.json`，trigger/Task 配对配置位于 `src/data-agent-tasks.json`；不创建 `time` Stream 消费者。
- `SERVER_NAME` 必须符合 `resolve_stock_connection` 现有白名单；默认数据库用户为 `stock`，密码为空，可使用 `MYSQL_USERNAME`、`MYSQL_PASSWORD` 覆盖。
- Redis 事件类型到 DataAgent handler key 的映射配置在 `src/data-event.json`；当前 SSE 股票代码任务的 trigger 与任务类配对配置在 `src/data-agent-tasks.json`，trigger 为 `time.timepoint.12h00m`。任务在 DataAgent 进程内执行并消费其发布的 `data.stocklist.finish` 结果；DataAgent 同时兼容消费旧 SSE 完成事件与新浪历史日K完成事件。

## 参考

- 数据代理设计：[`../DataAgent/CDD-DataAgent.md`](../DataAgent/CDD-DataAgent.md)
- 数据引擎设计约束：[`../DataEngine/`](../DataEngine/)
- 新浪历史日K抓取与落库：[`./SDD-Sina-Historical-Kline.md`](./SDD-Sina-Historical-Kline.md)
- 事件服务定义：[`./SDD-Event-Service.md`](./SDD-Event-Service.md)
