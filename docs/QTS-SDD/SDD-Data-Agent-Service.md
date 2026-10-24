# DataAgent 源码服务定义

## 概述

本文定义将原 `data_engine` 模块更名为 `data_agent`，并采用与 `event_engine` 相同的源码目录布局。`data_service.py` 作为 systemd 前台服务入口，创建 Redis Stream 消费者及 `DataAgent`。DataAgent 监听指定的 TimeAgent 时间点事件，并在独立子进程中运行基于 `TaskMeta` 的 SSE 股票代码任务；任务将抓取结果发布为 `data.get.finish` 事件，DataAgent 再将股票列表写入 MySQL。DataAgent 也消费新浪财经历史日K完成事件，将经验证的日线记录写入 `stock_daily`。

本次调整变更模块包名、源码路径和进程托管方式，并增加由时间事件驱动的子进程抓取流程；现有完成事件处理、数据库表操作及数据校验逻辑继续保留。

## 需求

1. Python 包名由 `data_engine` 改为 `data_agent`，源码直接位于仓库 `src/data_agent/`，部署后位于 `/opt/application/src/data_agent/`。
2. 服务入口位于 `/opt/application/src/data_service.py`，以前台方式运行，由 systemd 控制生命周期。
3. 服务通过 `REDIS_URL`、`REDIS_USERNAME` 和 `REDIS_PASSWORD` 连接 Redis；地址缺省为 `redis://localhost:6379/0`，用户名和密码必须由环境提供。
4. DataAgent 使用 `time` Stream 消费 TimeAgent 事件；当前触发器为 `time.timepoint.01h00m`（北京时间 01:00），后续可通过任务声明及 JSON 注册表调整。
5. 收到匹配的时间点事件后，DataAgent 以 `multiprocessing` 启动独立子进程。子进程通过 `EventEngine` 触发 `SSEStockCodeTask`，该任务继承 `TaskMeta` 并调用 `SiteSSE.fetch_stock_code()`。
6. `SSEStockCodeTask.run()` 将抓取结果规范化为 `{"stocks": [{"code": "...", "name": "...", "publish_date": "..."}]}`，把 SSE 字段 `list_date` 改名为 `publish_date`，并将数据装入 `data.get.finish` 事件写入 `data` Stream。
7. DataAgent 使用 `data` Stream 消费 `data.get.finish`，将结果转换为现有 `stock_index` 表接口所需的字段后进行校验、归一化和事务性 upsert。保留对既有 `data.task.finished` 事件的兼容处理；历史的 `data.fetch.requested` 直接抓取方式仅供本地兼容，不作为服务的周期触发流程。
8. `data_agent/data-events.json` 和 `data_agent/time-events.json` 分别将两个 Stream 的事件类型映射至代码显式登记的处理函数；`data` 和 `time` Stream 使用独立消费者组，并由 EventBus 定期热加载各自的注册文件。
9. DataAgent 消费 `task_type="historical_kline"` 且 `source="sina"` 的 `data.task.finished` 事件，将 `rows` 委托给 `stock_daily` 表操作对象，在单个事务中按 `(symbol, trade_date)` 幂等写入。
10. `stock_daily` 表使用 `StockDailyBar` 字段，并以 `(symbol, trade_date)` 为主键或唯一键；表须由部署/数据库初始化流程预先创建。
11. 服务使用现有 `SERVER_NAME` 白名单策略选择数据库，生产机名称须以 `Ubuntu_` 开头；主机、端口、用户名和密码可由 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USERNAME`、`MYSQL_PASSWORD` 配置，用户名缺省为 `stock`，密码缺省为空。
12. 服务停止时关闭 DataAgent 管理的数据库连接、等待或终止仍在运行的任务子进程，并关闭 `data` 与 `time` Redis 事件总线；初始化或运行异常必须写入日志并以非零状态退出。
13. 服务日志写入标准输出，由 `journald` 收集。
14. 不要求部署时安装 `hermes-data-engine` 或 `hermes-data-agent` 分发包；依赖库须已存在于服务使用的 Python 虚拟环境。
15. Redis 事件总线通过 `event_service.create_redis_event_bus()` 创建；DataAgent 入口通过总线执行 ping，并在服务停止时关闭其内部 Redis 客户端。

## 源码布局

部署目录遵循以下结构，应用源码根目录即 Python 模块搜索路径：

```text
/opt/application/src/
├── data_service.py
├── data_agent/
│   ├── __init__.py
│   ├── data_agent.py
│   ├── data-events.json
│   ├── time-events.json
│   ├── constants.py
│   ├── mysql_meta.py
│   ├── mysql_table.py
│   ├── models.py
│   ├── stock_tables.py
│   └── tasks/
│       ├── __init__.py
│       └── sse_stock_code_task.py
├── event_engine/
    └── ...
└── website_agent/
    └── src/
        └── website_agent/
            └── ...
```

项目内引用统一使用 `data_agent.*`，不保留 `data_engine` 兼容导入路径。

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
- MySQL 驱动 `PyMySQL`。
- SSE 抓取任务使用 `event_engine.TaskMeta`、`EventEngine` 和 `SiteSSE`；DataAgent 的 `data`/`time` Stream 消费者使用各自的事件注册 JSON 文件和不同消费者组。
- `SERVER_NAME` 必须符合 `resolve_stock_connection` 现有白名单；默认数据库用户为 `stock`，密码为空，可使用 `MYSQL_USERNAME`、`MYSQL_PASSWORD` 覆盖。
- 服务监听北京时间 `time.timepoint.01h00m`，在子进程执行 SSE 股票代码任务并消费 `data.get.finish`；DataAgent 同时兼容消费旧 SSE 完成事件与新浪历史日K完成事件。

## 参考

- 数据代理设计：[`../DataAgent/CDD-DataAgent.md`](../DataAgent/CDD-DataAgent.md)
- 数据引擎设计约束：[`../DataEngine/`](../DataEngine/)
- 新浪历史日K抓取与落库：[`./SDD-Sina-Historical-Kline.md`](./SDD-Sina-Historical-Kline.md)
- 事件服务定义：[`./SDD-Event-Service.md`](./SDD-Event-Service.md)
