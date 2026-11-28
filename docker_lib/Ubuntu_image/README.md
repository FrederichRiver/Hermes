# Ubuntu 开发容器与多虚拟环境构建

本项目提供了一个基于 Ubuntu 24.04 (LTS) 的开发容器。考虑到您可能需要针对不同的应用（基础应用、AI 应用等）使用不同版本的 Python 和库，此架构采用了 **Conda** 环境隔离方案。

## 基础设施配置
- 基础系统：`ubuntu:24.04`
- 环境管理：`Miniconda3` (安装于 `/opt/conda`)。

## 虚拟环境说明
镜像构建过程中预设了两个基于 Conda 的隔离环境：

### 1. 基础应用环境 (`base_app`)
- **Python 版本**：`3.12`
- **目的**：用于常规应用开发或脚本运行。
- **使用方式**：进入容器后执行 `conda activate base_app`

### 2. AI 应用环境 (`ai_app`)
GT 720 (Kepler 架构，Compute Capability 3.5) 的限制比较苛刻。较新的 PyTorch (2.x) 和较高版本的 CUDA 已经移除了对 CC 3.5 的支持。
为了兼容这块显卡，环境做出了妥协：
- **Python 版本**：`3.9` (因为高版本 PyTorch 不兼容老卡，老版本 PyTorch 不兼容新版 Python)。
- **CUDA 版本**：`cudatoolkit 10.2`
- **PyTorch 版本**：`1.12.1`（此为最后一个预编译支持 CUDA 10.2 和老架构的 PyTorch 官方版本）。
- **使用方式**：进入容器后执行 `conda activate ai_app`

> **注意：** 要在容器里利用 GT 720 进行 CUDA 计算，您的宿主机必须已经安装了 NVIDIA 显卡驱动以及 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)，且在 Windows (WSL2) / Linux 的底层环境中显卡能够正常被识别。

## 环境隔离与配置解耦
遵循配置解耦的原则，本项目将环境变量（如时区设置 `TZ=Asia/Shanghai` 或未来的 API Keys 等）从 `Dockerfile` 中剥离。
非敏感的基础设置保留在本目录 `.env`；应用运行配置由下文的脚本生成到独立 `.env.secrets` 文件中。

## 启动指南

### 为 Hermes 容器配置环境变量

在 Linux Docker 主机上从仓库根目录运行：

```bash
bash scripts/create_docker_env.sh
```

脚本会在 Ubuntu、Redis 和 Apache Compose 目录分别创建权限为 `600` 的 `.env.secrets`。Redis 密码和 Django `SECRET_KEY` 在未通过同名 shell 环境变量提供时会自动生成；如需配置 MySQL 或邮件凭据，可在运行脚本前导出对应环境变量。已有 `.env.secrets` 不会被覆盖。请勿将生成文件提交到版本控制。

如需指定服务器名、Redis 地址/凭据或 MySQL 地址/端口，请在运行脚本前导出对应环境变量；Redis 用户名和密码会写入 Ubuntu 与 Redis 两个受保护的 `.env.secrets`，确保两端一致。

然后分别启动或重建服务，使新变量进入容器：

```bash
cd docker_lib/Redis_image
docker compose --env-file .env.secrets up -d --build

cd ../Ubuntu_image
docker compose --env-file .env.secrets up -d --build

cd ../Apache_image
docker compose up -d --build
```

Ubuntu 和 Redis Compose 使用显式 `--env-file` 读取 Redis 凭据用于变量插值；Apache Compose 直接从其 `.env.secrets` 读取 WebUI 配置。邮件配置默认留空；启用邮件功能前需提供相应的 SMTP/IMAP 值。应用和 WebUI 的 MySQL 凭据必须与数据库服务端配置匹配。

### Supervisor 服务管理

Ubuntu 镜像安装 Supervisor，并在容器入口中以后台模式启动。它从镜像内的配置启动 `data_service`、`event_service` 和 `time_agent_service`；服务配置位于 `supervisor_config/`，Dockerfile 会将其复制到 Supervisor 的配置目录。

Supervisor 将 `SERVER_NAME`、`REDIS_URL`、`REDIS_USERNAME`、`REDIS_PASSWORD`、`MYSQL_HOST` 和 `MYSQL_PORT` 从 Compose 运行环境传递给各服务。请通过 `.env.secrets` 或其他受保护的运行时环境设置这些值；Redis 用户名和密码必须与 Redis 容器使用的凭据一致，不能写入镜像或 Supervisor 配置文件。

镜像使用构建主机 `docker_lib/Ubuntu_image/requirements.txt` 中的依赖清单，通过虚拟环境中的 pip 安装 Python 依赖。该文件不纳入版本控制，构建前需确保它已放在 Ubuntu 镜像目录。Compose 构建上下文和 Dockerfile 路径都相对于 Ubuntu 镜像目录；Dockerfile 中的 `COPY` 源和目标均使用相对路径，移动该目录时不依赖仓库根目录位置。

```bash
# 构建并后台启动开发容器
docker-compose up -d --build

# 进入容器的 bash
docker exec -it ubuntu_dev_env bash

# 在容器内切换所需的环境
# 比如激活 AI 环境：
conda activate ai_app
# 您可以验证此环境的 python 与 pytorch
python -c "import torch; print(torch.cuda.is_available())"
```

## 数据隔离约定
同样遵循解耦原则，所有的应用源码及项目资料可以直接放入本目录的 `workspace/` 中，它将直接映射为容器内的 `/workspace` 数据卷。