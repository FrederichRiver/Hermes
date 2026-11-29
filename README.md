# Hermes

Hermes 是一个面向量化交易研究与数据服务的模块化 Python 项目。项目以事件驱动为核心，通过 Redis 传递模块状态和任务结果，并围绕数据采集、数据库存储、定时任务、行情站点适配、策略研究、回测与 Web 用户界面组织功能。

当前仓库同时包含可运行的业务服务、容器化部署配置、模块设计文档、离线策略研究工具和较完整的测试集。

> **图片预留位 1：项目概览图**
>
> 建议补充一张横向架构示意图，展示“网站行情采集 → DataAgent/DataEngine → Redis Event Bus → TimeAgent/EventEngine → 策略与回测 → Django WebUI → MySQL”之间的数据流和协作关系。尺寸建议为 1600 × 700，浅色或深色背景均可，并保留透明或纯色留白供 GitHub 展示。

## 当前能力

- **事件引擎**：定义事件、事件信封、Redis Stream 事件总线、任务触发、执行状态和结果事件。
- **数据引擎**：提供 MySQL 元数据、表操作、数据库代理和股票数据持久化能力。
- **时间代理**：提供时区、时间事件、计时核心、定时器和周期任务入口。
- **网站代理**：封装 HTTP 客户端、解析器、站点适配和交易所行情抓取任务。
- **离线策略研究**：在 `strategy/` 中提供行情模型、合成路径、交易信号和无未来信息泄漏回测。
- **Web 管理界面**：基于 Django、Django REST Framework 和 Chart.js 展示统计、持仓、行情、信号、风控与净值等页面。
- **容器化部署**：提供 Ubuntu、Redis、MySQL 和 Apache/Nginx 相关 Docker 镜像及 Compose 配置。

> **图片预留位 2：运行界面截图**
>
> 建议补充 2 到 3 张截图：WebUI 仪表盘、净值曲线或风险面板，以及 Docker/Supervisor 服务运行状态。尺寸建议统一为 1600 × 900；如展示真实数据，请确认截图不含账户、IP、密码、令牌或其他敏感信息。

## 系统架构

```mermaid
flowchart LR
    Site[WebsiteAgent / 交易所站点适配] -->|抓取与解析| Data[DataAgent / DataEngine]
    Data -->|持久化| MySQL[(MySQL)]
    Data -->|发布事件| Redis[(Redis Event Bus)]
    Time[TimeAgent] -->|周期时间事件| Redis
    Redis --> Engine[EventEngine]
    Engine --> Task[TaskMeta / 具体任务]
    Task -->|结果事件| Redis
    Redis --> Web[Django WebUI]
    Backtest[离线策略与回测] --> Strategy[策略研究结果]
    Strategy --> Web
```

当前容器布局以 Ubuntu 应用容器、MySQL、Redis 和 Apache 为主要基础设施。Ubuntu 应用容器由 Supervisor 管理数据、事件和时间代理；具体运行约定以
[系统架构文档](docs/system-framework.md)为准。

## 核心模块

| 模块 | 主要职责 | 关键目录 |
|---|---|---|
| EventEngine | Event、EventMeta、Redis Stream、EventEngine、TaskMeta 和任务调度 | `src/event_engine/` |
| DataEngine | MySQL 连接、表结构、增删改查、数据库代理和股票数据存储 | `src/data_agent/` |
| TimeAgent | 时区、时间事件、计时核心、定时器和周期调度 | `src/time_agent/` |
| WebsiteAgent | HTTP 客户端、内容解析、站点适配和交易所数据抓取 | `src/website_agent/` |
| 基础设施与配置 | 日志、HTTP 工具、解析工具、配置和通用模型 | `src/basic_utils/`、`src/config/`、`src/core/` |
| 策略研究 | 收益模型、合成行情、策略信号、交易成本和回测 | `strategy/` |
| WebUI | Django 页面、REST API、数据模型和前端静态资源 | `webui/` |
| 部署 | MySQL、Redis、Apache 和 Ubuntu 容器配置 | `docker_lib/` |

详细模块关系和类定义见：

- [系统架构](docs/system-framework.md)
- [系统设计草案](docs/System_Design.md)
- [数据引擎文档](docs/DataEngine/)
- [事件引擎文档](docs/EventEngine/)
- [时间代理文档](docs/TimeAgent/)
- [网站代理文档](docs/WebsiteAgent/)
- [需求与设计文档](docs/QTS-SDD/)

## 仓库目录

```text
Hermes/
├── AGENTS.md                 # 仓库级编码代理指令
├── README.md                 # 项目介绍、架构、部署与使用说明
├── requirements.txt          # Python 依赖清单
├── src/                      # 核心业务代码和前台服务入口
│   ├── basic_utils/          # 日志、HTTP、解析等基础工具
│   ├── config/               # 配置资源
│   ├── core/                 # 核心事件、信号、订单等类型
│   ├── data_agent/           # 数据代理和 MySQL 持久化
│   ├── event_engine/         # Event、Redis、任务和调度引擎
│   ├── time_agent/           # 时间事件和定时器
│   ├── website_agent/        # 网站抓取、解析和站点适配
│   ├── backtest/             # 回测包
│   ├── market/               # 行情模型包
│   ├── execution/            # 执行模型包
│   ├── data_service.py       # DataAgent 服务入口
│   ├── event_service.py      # EventEngine 服务入口
│   └── time_agent_service.py # TimeAgent 服务入口
├── strategy/                 # 离线策略研究和严格防未来信息泄漏回测
├── webui/                    # Django 和 REST Web 用户界面
├── docker_lib/               # Docker 镜像、Compose、入口脚本和服务配置
├── docs/                     # 架构、模块、需求、设计与研究文档
├── tests/                    # 单元、集成和功能测试及测试过程文件
├── scripts/                  # 构建、部署、同步和运维脚本
└── release/                  # 历史发布归档
```

## 环境准备

建议使用 Python 虚拟环境。仓库根目录中的依赖清单适用于 Python 服务：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

实际运行还需要以下外部环境：

- MySQL：保存股票和应用数据。
- Redis：承载事件流、消费者组和模块间通信。
- Docker 与 Docker Compose：用于一体化或隔离运行容器。
- 可选 WebUI 环境变量：在运行 Django 前提供数据库、密钥和服务配置。

不要把真实密码、Redis 凭据、MySQL 凭据或 Django 密钥提交到仓库。

## Docker 部署

仓库提供 Linux 下的容器部署脚本。先在仓库根目录生成受保护的运行环境文件：

```bash
bash scripts/create_docker_env.sh
```

脚本会在相关镜像目录生成 `.env.secrets`；该文件权限为 `600`，不会覆盖已有文件，且不应提交到版本控制。

Redis 用户名和密码、Django 密钥、MySQL 配置及邮件配置应通过受保护的环境变量或生成的 `.env.secrets` 提供。

随后分别启动 Redis、Ubuntu 和 Apache 容器：

```bash
cd docker_lib/Redis_image
docker compose --env-file .env.secrets up -d --build

cd ../Ubuntu_image
docker compose --env-file .env.secrets up -d --build

cd ../Apache_image
docker compose up -d --build
```

Ubuntu 镜像使用 Supervisor 在容器中后台运行：

- `data_service.py`
- `event_service.py`
- `time_agent_service.py`

需要查看部署细节时，参考：

- [Ubuntu 镜像说明](docker_lib/Ubuntu_image/README.md)
- [Apache 镜像说明](docker_lib/Apache_image/README.md)
- [Redis 镜像说明](docker_lib/Redis_image/README.md)
- [WebUI 部署指南](webui/DEPLOY.md)

## Web 用户界面

开发模式启动 WebUI：

```powershell
cd webui
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

启动后访问：

- Dashboard：`http://127.0.0.1:8000/`
- Django Admin：`http://127.0.0.1:8000/admin/`
- API 根地址：`http://127.0.0.1:8000/api/v1/`

数据库迁移、管理员账户、环境变量和生产部署方式见
[WebUI 部署指南](webui/DEPLOY.md)。

## 离线策略研究

`strategy/` 是与现有服务隔离的离线研究工具，不读取数据库、网络、事件总线或生产凭据。它支持：

- 单资产日线 OHLCV 输入。
- 由调用方给定时间切分点并避免未来数据泄漏。
- 合成行情和稳健性压力场景。
- 买入持有、移动平均趋势和 RSI 均值回复信号。
- 收盘后生成信号、下一根开盘成交的回测。

输入、假设和输出契约见 [策略研究范围](strategy/SCOPE.md)。

## 开发与文档维护

修改任何代码、测试、构建或部署内容前，先阅读
[AGENTS.md](AGENTS.md)和任务涉及的模块文档。通用约束包括：

- 实现应遵循 `docs/system-framework.md` 与模块设计文档。
- 新需求文档保存在 `docs/QTS-SDD/` 下。
- 测试代码和过程文件统一放在 `tests/`。
- Docker 构建上下文以具体镜像目录为基准。
- 遇到文档与实现冲突时，应先同步澄清文档约束，再修改实现。

测试只有在明确要求时运行；运行时优先选择能够覆盖本次受影响行为的最小测试集。

```powershell
python -m pytest tests
```

此命令仅在明确要求运行测试时使用。

## 项目状态

Hermes 正处于持续演进阶段。仓库中已有模块实现、部署配置、文档和测试，但部分架构文件仍是草案或方案设计。例如
[系统设计草案](docs/System_Design.md)中的 `systemd` 服务化方案应结合现有 Supervisor 与实际入口确认后再实施。

使用前建议先核对：

- 部署目标使用 Docker、Supervisor 还是目标机上的系统服务。
- Redis、MySQL 和 SMTP/IMAP 配置是否完整。
- 当前模块文档与实际入口是否一致。
- 将业务功能接入生产前是否已满足安全和运维要求。
