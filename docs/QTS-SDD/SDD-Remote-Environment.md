# Hermes 远程开发与部署环境报告

## 概述

本文记录 2026-11-29 核对到的 Hermes 远程 Linux 部署环境，供后续其他 Agent 在开发、排查、部署和测试时参考。本文只描述运行环境、目录、容器、网络和进程管理约定，不包含生产凭据、私钥或完整环境变量。

## 一、主机与登录环境

| 项目 | 信息 |
|---|---|
| 主机地址 | `192.168.3.165` |
| 主机名 | `fred-desktop` |
| 操作系统 | Ubuntu 24.04.5 LTS |
| 内核 | Linux `6.8.0-149-generic` |
| CPU 架构 | `x86-64` |
| SSH 用户 | `fred` |
| SSH 端口 | `22` |
| 当前登录目录 | `/mnt/Milano/www` |
| 主机网络共享目录 | `/mnt/Milano` |

远程代码和数据主要位于 `/mnt/Milano`。操作应优先使用只读查询；修改、部署或重启前必须明确目标容器、影响范围和回退方式。

## 二、架构拓扑

```mermaid
flowchart LR
    Browser[浏览器/客户端] -->|HTTP :80| Apache[apache_django_server]
    Apache -->|Django MySQL| MySQL
    Ubuntu[ubuntu_server_1] -->|Redis :6379| Redis
    Ubuntu -->|MySQL :3306| MySQL
    Test[ubuntu_server_test] -->|测试数据库| MySQL
    FTP[FTP :21] -->|上传目录| WebSync[WebUI 同步目录]
    WebSync --> WebMount[/mnt/Milano/www]
    WebMount --> Apache

    subgraph DockerNetwork[Docker bridge mysql_network 172.18.0.0/16]
        Apache
        MySQL
        Redis
        Ubuntu
        Test
    end
```

所有容器共享外部 Docker bridge 网络 `mysql_network`。

| 容器 | 镜像 | 固定 IP | 宿主机端口 | 重启策略 |
|---|---|---:|---|---|
| `mysql_server` | `mysql_image:v1.0` | `172.18.0.2` | `3306:3306` | `unless-stopped` |
| `apache_django_server` | `apache_django:v1.1` | `172.18.0.3` | `80:80` | `unless-stopped` |
| `ubuntu_server_1` | `ubuntu_image` | `172.18.0.5` | 无额外端口映射 | `no` |
| `ubuntu_server_test` | `ubuntu_image` | `172.18.0.6` | 无额外端口映射 | `no` |
| `redis_server` | `redis_image` | `172.18.0.7` | `6379:6379` | `no` |

网关为 `172.18.0.1`。主容器、测试容器和应用容器应通过容固定 IP 或容器名访问，不应依赖宿主机地址绕过 Docker 网络。

## 三、目录与卷

| 用途 | 宿主机目录或卷 | 容器目录 | 绑定模式 |
|---|---|---|---|
| 主应用源码 | `/mnt/Milano/src_space` | `/opt/application/src` | 读写 |
| 测试源码 | Docker volume `ubuntu_image_test_test_space`，宿主机 `/mnt/Milano/test` | `/opt/application/src` | 读写 |
| Django WebUI | Docker volume `web_data`，宿主机 `/mnt/Milano/www` | `/var/www/html` | 读写 |
| MySQL 数据 | Docker volume `mysql_data`，宿主机 `/mnt/Milano/mysql_data` | `/var/lib/mysql` | 读写 |
| Redis 数据 | Docker volume `redis_space`，宿主机 `/mnt/Milano/redis_data` | `/opt/redis` | 读写 |
| FTP 上传目录 | `/mnt/Milano/ftp/upload` | 宿主机共享目录 | FTP 文件源 |

主应用容器和测试容器使用独立源码目录，不能互相替代：

- 正式运行必须使用 `/mnt/Milano/src_space`。
- 测试或验证必须使用 `/mnt/Milano/test` 或已停止的 `ubuntu_server_test`。
- 当前测试容器处于 `exited` 状态，不应作为正式运行环境。

## 四、Ubuntu 主应用容器

容器名为 `ubuntu_server_1`，基础镜像为 Ubuntu 24.04，容器内同时提供系统 Python 和独立虚拟环境：

- 系统 Python：`python3`
- 虚拟环境：`/opt/application/venv`
- 应用目录：`/opt/application`
- 源码目录：`/opt/application/src`
- 镜像入口：`/usr/local/bin/ubuntu-entrypoint.sh`
- 容器默认 Supervisor 管理三个常驻服务。

Supervisor 配置位于 `/mnt/Milano/src_space/supervisor_config`，运行时对应：

| 程序名 | 启动入口 | 目录 | 日志 |
|---|---|---|---|
| `event_service` | `/opt/application/venv/bin/python3 /opt/application/src/event_service.py` | `/opt/application/src` | `/var/log/supervisor/event_service.*.log` |
| `data_service` | `/opt/application/venv/bin/python3 /opt/application/src/data_service.py` | `/opt/application/src` | `/var/log/supervisor/data_service.*.log` |
| `time_agent_service` | `/opt/application/venv/bin/python3 /opt/application/src/time_agent_service.py` | `/opt/application/src` | `/var/log/supervisor/time_agent_service.*.log` |

核对时三个程序均处于 `RUNNING` 状态。容器重启策略为 `no`，应用异常退出由 Supervisor 根据配置重启；容器意外退出不会由 Compose 自动重启。

## 五、测试容器

容器名为 `ubuntu_server_test`，使用与主容器相同的 `ubuntu_image`。其源码挂载为 `/mnt/Milano/test`，固定 IP 为 `172.18.0.6`。

核对时容器状态为 `exited`；启动命令为 `tail -f /dev/null`，表示它是用于手动进入和执行测试的临时容器，不是常驻业务容器。测试前应确认：

1. 测试容器和主容器使用不同源码目录。
2. 测试容器使用独立测试数据库或明确隔离的数据表。
3. 测试可能会连接 MySQL、Redis 和外部网络，需确认测试代码不会改动正式数据。
4. 测试完成后停止容器，不得与主容器同时管理同一源码或同一资源。

## 六、Redis 事件基础设施

Redis 容器名为 `redis_server`，固定 IP 为 `172.18.0.7`，宿主机端口为 `6379`。

应用通过运行环境中的以下变量访问 Redis：

```dotenv
REDIS_URL=redis://172.18.0.7:6379/0
REDIS_USERNAME=<运行时 ACL 用户名>
REDIS_PASSWORD=<运行时密钥，不写入文档>
```

连接变量和 ACL 配置应保持一致。`REDIS_PASSWORD` 和其他密钥不得写入源码、Compose、镜像、Supervisor 配置或本文档。

Redis 用于 Hermes 的事件传输，相关实现包括：

- 事件 Stream 和消费者组。
- `Pub/Sub` 事件通道。
- 队列和历史记录。
- 死信和清理机制。
- Redis ACL 认证。

Redis 服务启用认证，未认证或缺少 ACL 权限的客户端会收到认证或权限错误，不得通过关闭认证作为排障手段。详细约束见 [Redis 认证配置定义](./SDD-Redis-Authentication.md)。

## 七、MySQL 数据库

MySQL 容器名为 `mysql_server`，固定 IP 为 `172.18.0.2`，宿主机端口为 `3306`。

核对到的数据库如下：

| 数据库 | 用途 |
|---|---|
| `stock_data` | 股票与行情业务数据 |
| `test` | 测试或验证数据 |
| `website` | WebUI 与网站业务数据 |
| `mysql` | MySQL 系统数据库 |
| `information_schema` | MySQL 元数据 |
| `performance_schema` | MySQL 性能数据 |
| `sys` | 系统诊断视图 |

现有部署使用按数据库或容器角色划分的账号，数据库中常见账号包括：

- `root`：本地管理。
- `stock`：正式或测试数据服务账号，分别访问对应数据库。
- `www`：WebUI 的数据库访问账号。

其他 Agent 不应读取、粘贴或提交生产密码。修改数据库数据或测试数据前，应先确认当前数据库、账号、数据量和是否允许执行写操作。

## 八、Apache 与 Django WebUI

WebUI 容器名为 `apache_django_server`，固定 IP 为 `172.18.0.3`，宿主机和容器分别映射 `80:80`。

### 挂载与目录

| 用途 | 容器目录 |
|---|---|
| Django 项目根目录 | `/var/www/html` |
| WSGI 文件 | `/var/www/html/application/wsgi.py` |
| Django 设置模块 | `application.settings` |
| 静态文件 | `/var/www/html/staticfiles` |
| 媒体文件 | `/var/www/html/media` |

Apache `mod_wsgi` 虚拟主机：

- `ServerName`：`localhost`
- 动态入口：`WSGIScriptAlias / /var/www/html/application/wsgi.py`
- `python-path`：`/var/www/html`
- `python-home`：`/opt/venv`
- `/static` 映射到 `/var/www/html/staticfiles`
- `/media` 映射到 `/var/www/html/media`

部署来源和目标：

- FTP 上传源码目录：`/mnt/Milano/ftp/upload/webui/`
- WebUI 容器挂载目录：`/mnt/Milano/www`
- 宿主机同步脚本：`/mnt/Milano/www/deploy_sync_webui.sh`

同步脚本使用 `cp -au` 增量复制，并不删除目标目录中的其他文件，随后将 `/mnt/Milano/www` 的所有权设置为 `www-data:www-data`。部署后应检查文件、静态资源、Django 日志及 Apache HTTP 状态。

详细契约见 [Hermes WebUI 设计与数据变量字典](./SDD-WebUI.md)。

## 九、部署与同步约定

本机代码部署到远程主容器时，应遵守本机与远程源码目录的对应关系：

| 本机区域 | 远程主容器区域 |
|---|---|
| 仓库 `src/` | `/mnt/Milano/src_space` 后再挂载到 `/opt/application/src` |
| 仓库 `webui/` | `/mnt/Milano/ftp/upload/webui/` 或直接同步到 `/mnt/Milano/www` |

Docker Compose 和镜像目录位于宿主机：

- `/home/fred/Downloads/Docker_image/Ubuntu_image`
- `/home/fred/Downloads/Docker_image/Ubuntu_image_test`
- `/home/fred/Downloads/Docker_image/Redis_image`
- `/home/fred/Downloads/Docker_image/MySQL_image`
- `/home/fred/Downloads/Docker_image/Apache_image`

部署时应通过对应镜像目录构建或启动，而不是在任意目录使用绝对路径复制源码。

## 十、只读排查流程

其他 Agent 可按以下顺序排查，不执行可能改变运行状态的命令：

```bash
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}'
docker inspect <container-name>
docker network inspect mysql_network
docker exec ubuntu_server_1 supervisorctl status
docker exec redis_server redis-cli PING
docker exec mysql_server mysql -NBe 'SHOW DATABASES'
docker exec apache_django_server apache2ctl -S
```

Redis 的状态查询会要求认证；不要在文档、终端回传或日志中包含真实密码。查看日志时应使用对应容器和程序：

```bash
docker logs --tail 200 apache_django_server
docker exec ubuntu_server_1 tail -n 200 /var/log/supervisor/event_service.err.log
docker exec ubuntu_server_1 tail -n 200 /var/log/supervisor/data_service.err.log
docker exec ubuntu_server_1 tail -n 200 /var/log/supervisor/time_agent_service.err.log
```

## 十一、修改前的安全规则

1. 先确认目标容器、目标挂载目录、目标数据和当前分支状态。
2. 生产数据修改、容器重建、卷删除、数据库 DDL 和批量操作属于破坏性或高风险操作，执行前必须说明影响并获得确认。
3. 不重启或替换未被明确要求重启的容器。
4. 不删除卷、不清空 Redis、不删除数据库或表、不修改正式数据作为测试。
5. 不向日志、文档、提交记录或聊天中写入密码、密钥、Token 和私钥。
6. 不把远程绝对部署路径硬编码回本机仓库的构建上下文。
7. 正式环境和测试环境必须使用独立的源码、数据库和执行结果，除非任务明确要求并验证隔离措施。
8. 操作完成后核对容器状态、Supervisor 状态、HTTP 响应、关键日志和数据库/Redis 连接。

## 十二、已知差异与待确认事项

- 主机上实际源码路径和本机仓库结构可能在部署时略有差异。
- 部署目录可能通过 FTP 上传、手动复制或卷绑定更新，不能只依据本地代码推断远程文件已经同步。
- 测试容器当前未运行，且挂载的是独立测试卷。
- 系统架构文档中的 Web 数据卷旧路径可能与实际 `/mnt/Milano/www` 路径不同；以运行时容器挂载为准。
- Ubuntu 镜像 Dockerfile 当前展示的默认命令为 `tail -f /dev/null`，具体容器入口和 Supervisor 启动能力由运行时入口脚本与挂载配置共同决定。
- Redis 和 Django 环境变量的完整值由受保护的 `.env` 或运行时配置提供，不属于本文档。

## 十三、参考文档

- 系统架构：[ `docs/system-framework.md` ](../system-framework.md)
- Redis 认证：[ `docs/QTS-SDD/SDD-Redis-Authentication.md` ](./SDD-Redis-Authentication.md)
- WebUI：[ `docs/QTS-SDD/SDD-WebUI.md` ](./SDD-WebUI.md)
- DataAgent 服务：[ `docs/QTS-SDD/SDD-Data-Agent-Service.md` ](./SDD-Data-Agent-Service.md)
- Event 服务：[ `docs/QTS-SDD/SDD-Event-Service.md` ](./SDD-Event-Service.md)
- TimeAgent 服务：[ `docs/QTS-SDD/SDD-Time-Agent-Service.md` ](./SDD-Time-Agent-Service.md)
- Docker 与部署规范：[ `.github/instructions/docker.instructions.md` ](../../.github/instructions/docker.instructions.md)
