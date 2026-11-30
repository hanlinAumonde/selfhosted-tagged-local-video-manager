<div align="center">

[English](README.md) | 中文

**Video App** - 面向本地文件系统与 S3 兼容存储的自托管视频元数据管理、流媒体播放与浏览平台

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.142-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Strawberry](https://img.shields.io/badge/Strawberry%20GraphQL-0.331-ff6b9d)](https://strawberry.rocks/)
[![Angular](https://img.shields.io/badge/Angular-22-dd0031?logo=angular)](https://angular.dev/)
[![MongoDB](https://img.shields.io/badge/MongoDB-Beanie%20ODM-47A248?logo=mongodb)](https://www.mongodb.com/)
[![Docker](https://img.shields.io/badge/Docker-compose-2496ed?logo=docker)](https://www.docker.com/)

</div>

---

## 项目介绍

Video App 是一个用于管理、浏览和播放自有视频库的全栈应用。在配置中把已有的目录或 S3 bucket 映射进来，它会自动扫描、生成缩略图，并通过 Web 界面管理视频元数据——标题、作者、标签、系列、收藏。

存储位于策略接口之后，所以本地磁盘和 S3 兼容存储（MinIO、RustFS 等）在浏览、播放、迁移上的行为完全一致。文件迁移这类长耗时工作跑在独立的 worker 进程里，经由 Redis Stream 队列投递，与客户端连接彻底解耦：关掉标签页、重启 web 后端都不会中断任务，worker 重启时未完成的任务会从中断的那个阶段继续，而不是从头再来。

## 系统架构

后端按**业务能力**垂直切分，而非按技术分层，依赖严格单向：

```
resolvers/ + schema/   GraphQL 交付层 —— 校验、委托、映射
        ↓
features/              catalog · browsing · playback · migration
        ↓
platform/              storage · media · redis · jobs（可复用内核，不认识任何 feature）
```

<!-- TODO: 架构图 -->

## 技术栈

### 后端技术

| 技术 | 版本 | 说明 |
| ---- | ---- | ---- |
| Python | 3.12+ | 开发语言（由 [uv](https://docs.astral.sh/uv/) 管理） |
| FastAPI | 0.142.2 | Web 框架 |
| Strawberry GraphQL | 0.331.6 | GraphQL 服务端（查询、变更、WebSocket 订阅、自定义标量） |
| MongoDB + Beanie | 2.2.0 | 数据库 + 异步 ODM |
| PyMongo | 4.18 | 异步 MongoDB 驱动 |
| Pydantic | 2.13.5 | 输入契约与配置 |
| boto3 | 1.43+ | S3 兼容存储 |
| loguru | 0.7+ | 结构化日志 |
| envyaml | 1.10+ | `config.yaml` 的 `$VAR\|default` 语法支持 |
| pytest | 9.1+ | 测试（单元 + GraphQL + 集成） |

### 前端技术

| 技术 | 版本 | 说明 |
| ---- | ---- | ---- |
| Angular | 22.1 | UI 框架（Standalone、Signals、zoneless） |
| Signal Forms | 22.1 | 全部表单的唯一实现，无 `ReactiveFormsModule` |
| TypeScript | 6.0 | 开发语言 |
| Apollo Angular | 14.2 | GraphQL 客户端（`@apollo/client` 4.3） |
| graphql-ws | 6.0 | WebSocket 订阅 |
| Angular Material | 22.1 | UI 组件库 |
| Tailwind CSS | 4.1 | 样式框架 |
| Video.js | 10（`@videojs/html`） | 视频播放器（custom elements） |
| graphql-codegen | 6.1 | TypeScript 类型 + Apollo Service 自动生成 |
| Vitest | 4.0 | 单元与组件测试（`@vitest/coverage-v8`） |
| Playwright | 1.65 | 整栈端到端测试 |

### 部署技术

| 技术 | 版本 | 说明 |
| ---- | ---- | ---- |
| Docker Compose | - | 容器编排（前端 / 后端 / 迁移 worker / MongoDB / Redis / RustFS） |
| Nginx | alpine | 前端服务器 + 反向代理 |
| ffmpeg / ffprobe | - | 缩略图、时长探测、实时转码 |
| RustFS / MinIO | - | S3 兼容对象存储（可选） |
| Redis | 8 | 缓存、任务队列（Redis Streams）、进度 Pub/Sub |
| GitHub Actions | - | CI：测试 → e2e → 推送测过的镜像到 Docker Hub |

## 功能特性

### 视频目录与搜索

- **分页搜索**：按标题、作者、标签过滤，支持分类筛选和五种排序（最近观看、最近更新、最多观看、收藏、最长）。
- **自动补全**：标题、作者、标签三个字段均支持；标签建议按引用计数排序，前缀匹配优先于包含匹配。
- **元数据编辑**：标题、作者、简介、标签、收藏、系列。标签引用计数按新旧集合的**差值**增减，所以一次编辑里存活下来的标签既不会被重复计数，也不会被误减。
- **观看统计**：观看次数与最后观看时间，成功后局部合并进当前页面，不重新查询整条记录。

### 目录浏览与批量操作

- **三级导航**：根目录 → 分类 → 配置的挂载点 → 文件系统条目，本地磁盘和 S3 bucket 一视同仁。
- **批量文档解析**：进入一个目录时，所有视频一次查询解析完，最多一次 bulk write；只有缺失时长的条目才会跑 `ffprobe`。
- **目录内递归搜索**：按名称、作者、标签查找。MongoDB 查询负责**收窄**候选集，遍历存储负责**确认**文件还在，所以「库里有记录、磁盘上已删除」的条目不会被当成可播放的东西端出来。
- **批量编辑与删除**：可按选中项或整个目录执行，进度经 WebSocket 实时推送。一次请求同时携带 `addTags` 和 `removeTags`，按 `(old | add) - remove` 一次解析。
- **空文件夹的可见性是显式的**：你新建的、或删除视频时选择保留的文件夹，空着也照常列出；你删掉的文件夹，无论里面还剩什么都不再出现。

### 系列管理

- **有序系列**：系列名自动补全（子串匹配，前缀优先）。
- **系列是独立的文档**：每个系列是一个名字加上成员 id 的有序列表，视频只保存指向所属系列的引用。位置就是列表下标，没有需要维护的编号，所以不会出现空号或重复号；视频离开系列（被移出、移到别的系列、或被删除）时，后面的成员自动前移。
- **重排子集是安全的**：批量面板发的是**相对顺序**，落位由后端决定，所以在一个 5 集的系列里重排其中 3 个，只会移动这 3 个，其余成员留在原位。
- **空系列自动消失**：最后一个成员离开时系列文档随之删除，自动补全不会给出一个没有任何视频的名字。

### 播放与缩略图

- **Range 流式播放**：`mp4`/`webm` 按 1MB 分块直接流式传输；其他格式实时转码为 fragmented MP4。
- **缩略图**：由 ffmpeg 生成，可选持久化到 S3。存储 key 由视频的 ObjectId 推导，所以重命名和迁移后依然有效；旧命名方案写入的 key 会被识别并惰性重新生成。
- **播放页系列侧栏**：自动滚动定位到当前播放的视频，列表中任一条目变化时原地刷新。

### 文件迁移与后台任务

- **迁移预检**：源文件存在性、剩余空间、命名冲突、活跃任务、同位置检测，冲突时提供 `rename` / `overwrite` / `skip` 三种策略。
- **三阶段状态机**：复制 → 改数据库记录 → 清理源文件，配一张崩溃恢复矩阵，进程重启后从中断的那个阶段继续，而不是一律从头开始。
- **同一存储内不做多余的复制**：同一本地文件系统内的移动是一次硬链接（不支持硬链接时改用 rename），同一 S3 bucket 内的移动由服务端分片拷贝（UploadPartCopy），字节不经过 worker。其余情况（跨分类、跨 bucket、跨卷）走流式复制。
- **任务活得比连接和重启长**：迁移跑在自己的 worker 进程里（Taskiq + Redis Stream），web 进程只负责投递，并通过 Redis Pub/Sub 转发进度。订阅不启动任务、退订不终止任务，所以刷新页面、多标签页同时观察、重启后端都安全。
- **按设备限流**：`tasks.max_concurrent` 限制总复制数，`tasks.slots_per_device` 限制每块盘或每个 bucket 上的复制数，两路复制不会在同一块机械硬盘上来回寻道，不同设备之间的复制照常并行。
- **迁移锁会传播**：每个返回视频的查询都会用一次批量查找填充 `isLocked`，前端据此禁用所有入口。后端各 mutation 另有独立校验，绕过 UI 直接发请求同样会被拒绝。

### 存储抽象

- **声明式选择后端**：`handler_config` 为每个分类声明一个 `type`，由一张查表映射到 handler 类。新增一种后端只需两处登记，分发器一行不改。
- **本地文件系统与 S3 共用一套接口**，包括 S3 本身没有的目录创建与删除概念。
- **配置错误在启动时就失败**：拼错的存储类型会被 Pydantic discriminated union 在 `init_settings()` 阶段挡下，而不是变成某个用户第一次访问该分类时的报错。

## 快速开始

环境要求：

| 依赖 | 版本 | 必需 | 说明 |
| ---- | ---- | ---- | ---- |
| Python | 3.12+ | 是 | 后端运行时 |
| uv | 最新 | 是 | Python 包管理器 |
| Node.js | 24+ | 是 | 前端构建 |
| MongoDB | 6.0+ | 是 | 数据库 |
| Redis | 7+ | 是 | 缓存、任务队列、任务进度 |
| ffmpeg / ffprobe | - | 是 | 缩略图、时长、转码 |
| Docker | - | 推荐 | 一键部署（见下文） |

> 不想本地装 MongoDB 和 Redis 的话，可以只启动这两个服务：`docker-compose up -d mongodb redis`。

### 1. 克隆项目

```bash
git clone <repository-url>
cd video-app
```

### 2. 安装 uv

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 3. 配置后端

和机器相关的值与密钥统一放在一个 `.env` 文件里，后端和 Docker Compose 读的是同一份：

```bash
cp .env.example .env
```

然后填写，至少要填视频目录和各项凭据：

```bash
LOCAL_RESOURCE_1=/your/video/path1
LOCAL_RESOURCE_2=/your/video/path2
LOCAL_RESOURCE_3=/your/video/path3
MONGO_USERNAME=...
MONGO_PASSWORD=...
REDIS_URL=redis://localhost:6379/0
```

`config.yaml` 用 [envyaml](https://github.com/thesimj/envyaml) 语法引用这些变量：`$VAR|default` 缺省时回落到默认值，裸的 `$VAR` 是必填项，缺了后端拒绝启动。真实环境变量优先于 `.env`。`.env` 已被 git 忽略，`.env.example` 列出并说明了全部变量。

确保 MongoDB 和 Redis 正在运行——本地安装或 `docker-compose.yml` 里的容器都可以。若开启鉴权，需要一个在 `video_tag_db` 上有 CRUD、集合和索引权限的用户；不开启则无需。

完整选项（含 S3 存储与缩略图持久化）见 [配置参考](#配置参考)。

### 4. 启动应用

**后端：**

```bash
uv sync
# 新数据库只需执行一次：创建第一个管理员（交互输入两次密码）
uv run -m src.scripts.accounts ensure-admin
uv run main.py
```

所有页面和接口都需要登录。应用本身不会创建任何账户：没有执行 `ensure-admin` 时应用照常启动，但没有人能登录。

后端服务启动于 `http://localhost:12000`。需要 Redis（`REDIS_URL`）：缓存、任务队列和任务进度都在里面。

**迁移 worker**（另开一个终端；不启动它，迁移会一直排队）：

```bash
uv run taskiq worker src.workers.worker_migration:create_broker --workers 1 --ack-type when_received --max-async-tasks 16
```

只能跑一个 worker 进程（`--workers 1`）：它启动时会把所有未完成的迁移当作自己留下的孤儿来恢复。

**前端：**

先把 `front-end/video-app-front/src/environments/environment.development.ts` 指向后端：

```typescript
export const environment = {
    production: false,
    backend_api: "http://localhost:12000",
    // ... 其余保持默认
}
```

```bash
cd front-end/video-app-front
npm install

# 仅在后端 GraphQL schema 变更后需要
npm run codegen

npm start
```

前端服务启动于 `http://localhost:4200`。

## 测试与 CI

| 层 | 工具 | 位置 | 运行 |
| -- | ---- | ---- | ---- |
| 后端单元 / GraphQL / 集成 | pytest（MongoDB 与 Redis 由 testcontainers 启动） | `tests/` | `uv run -m pytest` |
| 前端单元与组件 | Vitest（`@angular/build:unit-test`，jsdom） | 与被测文件同目录的 `*.spec.ts` | `npm test` / `npm run test:ci`（含覆盖率） |
| 端到端 | Playwright，跑在完整的 Docker Compose 栈上 | `e2e/` | 见下 |

集成测试按 feature 分目录、一个文件一条用户旅程（`tests/integration/browsing/`、`catalog/`、`migration/`、`journeys/`）。前端测试用 `ApolloTestingController` 配合 codegen 生成的 Document 断言 GraphQL 请求，测试客户端套用与应用相同的默认选项。

**端到端测试。** 旅程跑在真实的整栈上——前端、后端、迁移 worker、MongoDB、Redis、RustFS——由根目录 `docker-compose.yml` 加一个覆盖文件启动。一次性的 seed 服务用 ffmpeg 生成测试视频并创建 bucket；每条旅程只碰属于自己的预置目录，因此共用一个栈互不干扰。

```bash
cd e2e
npm ci
npx playwright install chromium
npm run stack:up      # 构建镜像并起栈（端口 8080）
npm test
npm run stack:down    # 连同 volume 一起删除，下次从干净状态开始
```

**CI**（`.github/workflows/ci.yml`）在 push 和 PR 到 `main`、`develop` 时运行：前后端单测并行，然后 e2e job 只构建一次两个镜像（带层缓存）、用它们跑旅程，**仅在 push 到 `main` 时**把**这批测过的镜像**以 `latest` 和 `sha-<短 sha>` 推到 Docker Hub。各处都从已提交的锁文件（`uv.lock`、`package-lock.json`）安装依赖，单测、e2e 与发布的镜像用的是同一组版本。

## Docker 快速部署

Docker Compose 编排了 Angular 前端（Nginx）、FastAPI 后端、迁移 worker、MongoDB、Redis，以及作为 S3 兼容存储的 RustFS。后端和 worker 共用一个镜像和一段配置（YAML 锚点），挂载点只需声明一次。数据通过 bind mount 持久化，`docker-compose down` 不会丢失。

### 1. 前置准备

- 安装 [Docker](https://www.docker.com/products/docker-desktop/) 和 Docker Compose
- 准备好要提供服务的宿主机视频目录

### 2. 映射视频目录

和本地开发一样，从 `.env.example` 生成 `.env`。Compose 读的是同一份文件：`LOCAL_RESOURCE_n` 成为 backend 的卷挂载（`/app/resources/Local-resource/Resource-n`），凭据同时配置 MongoDB、RustFS 和后端，`REDIS_MAXMEMORY` 设定 Redis 容器的内存上限。

只在 compose 网络里才成立的地址（`MONGO_HOST=mongodb`、`REDIS_URL=redis://redis:6379/0`、`S3_RESOURCE_1_ENDPOINT_URL=http://rustfs:9000`）以及 `ROOT_PATH=/app/resources` 写在 `docker-compose.yml` 里，会覆盖 `.env` 中的值，所以 `.env` 保留的是本地开发用的宿主机侧取值。

> 新增一个挂载点需要改三处：`.env` 加一行，`config.yaml` 的 `resource_paths` 加一行，`docker-compose.yml` 加一个卷。
>
> `mongo-init.js` 只在 MongoDB 初始化一个**空的**数据目录时，用 `MONGO_DATABASE` / `MONGO_USERNAME` / `MONGO_PASSWORD` 创建应用用户。之后再改这几个值，需要自己去 MongoDB 里更新用户。

### 3. 启动

首次启动前在 `.env` 中设置 `ADMIN_PASSWORD`（8–128 个字符；可选 `ADMIN_USERNAME`，缺省为 `AppAdmin`）。一次性服务 `init-admin` 会在 backend 启动前，在空库上创建这个管理员；之后每次启动它发现已有管理员就直接退出，不再读取密码，所以首次启动成功后可以把 `ADMIN_PASSWORD` 从 `.env` 删掉。

```bash
docker-compose up -d
```

### 4. 服务访问

| 服务 | 地址 | 默认账号 | 默认密码 | 说明 |
| ---- | ---- | -------- | -------- | ---- |
| **前端应用** | [http://localhost](http://localhost) | - | - | 用户访问入口 |
| **后端 API** | [http://localhost:12000](http://localhost:12000) | - | - | GraphQL + REST |
| **MongoDB** | `localhost:27017` | - | - | 数据库（`video_tag_db`） |
| **RustFS 控制台** | [http://localhost:10086](http://localhost:10086) | `rustfsadmin` | `rustfsadmin` | 对象存储管理 |
| **RustFS API** | `localhost:9000` | `rustfsadmin` | `rustfsadmin` | S3 兼容接口 |

### 5. 常用运维命令

```bash
# 查看服务状态
docker-compose ps

# 查看后端日志
docker-compose logs -f backend

# 迁移 worker 日志
docker-compose logs -f worker-migration

# 拉取新代码后重新构建部署
docker-compose up -d --build

# 开发时的热重载
docker-compose watch

# 停止并移除服务（bind mount 的数据保留）
docker-compose down

# 忘记密码：设置新密码（交互输入两次），并结束该用户的全部会话
docker-compose exec backend python -m src.scripts.accounts reset-password --username AppAdmin

# 新增账户（角色 user 或 admin）
docker-compose exec backend python -m src.scripts.accounts create-user --username alice --role user

# 清理构建产生的中间层镜像
docker image prune -f
```

## 效果展示

<!-- TODO: 效果截图 -->

## 项目结构

```
video-app/
├── main.py                          # 后端入口（localhost:12000）
├── config.yaml                      # 全局配置（envyaml 语法，取值来自 .env）
├── .env.example                     # 全部环境变量及说明，复制为 .env 使用
├── Dockerfile                       # 后端镜像构建
├── docker-compose.yml               # 前端 + 后端 + 迁移 worker + MongoDB + Redis + RustFS
├── pyproject.toml · uv.lock         # 项目依赖与所有安装都使用的锁文件
├── .github/workflows/ci.yml         # CI：前后端测试 → e2e → 推送镜像
│
├── src/
│   ├── app.py                       # 应用工厂：日志、Mongo、任务队列 + 进度总线、CORS、路由
│   ├── workers/                     # ── 任务队列进程（只有这里 import taskiq）──
│   │   ├── dispatch.py              # 每条队列一个 Redis Stream broker；投递、对账、恢复
│   │   └── worker_migration.py      # 迁移 worker 的组装根（taskiq 入口：create_broker）
│   ├── config.py                    # Settings（Pydantic + envyaml）、handler 配置 union
│   ├── constants/                   # 不必进配置的命名常量，按用途分文件（http · media · storage · tasks · redis · schema · log）
│   ├── context.py                   # 依赖注入容器：15 个服务 + 进程唯一的 RedisService / RedisCache + 路径锁注册表
│   ├── errors.py                    # 自定义异常；REST 路由直接抛出，由 app.py 统一映射成状态码
│   ├── logger.py                    # loguru 日志配置
│   │
│   ├── db/
│   │   └── setup_mongo.py           # Mongo 连接 + Beanie 初始化（注册 6 个文档）
│   │
│   ├── platform/                    # ── 可复用内核，不认识任何 feature ──
│   │   ├── redis/                   # redis_service（唯一的连接 + key 命名）· redis_cache
│   │   ├── media/
│   │   │   └── ffmpeg_service.py    # 缩略图、时长、转码（信号量限并发）
│   │   ├── storage/                 # 存储后端的策略模式
│   │   │   ├── base_resource_handler.py   # 抽象 handler + HandlerBuildSpec
│   │   │   ├── base_file_entry.py         # 文件条目抽象 + FileStat
│   │   │   ├── absolute_path.py           # 逻辑路径 ↔ 物理路径转换
│   │   │   ├── resource_handler_service.py# storage_type → handler 类的查表分发
│   │   │   ├── local_fs/                  # os.scandir + aiofiles
│   │   │   └── s3/                        # boto3、预签名 URL、前缀列举
│   │   └── jobs/                    # 通用后台任务模板
│   │       ├── task_model.py        # TaskStatus + BaseTaskModel（进度走访问器）
│   │       ├── progress.py          # ProgressFrame —— 单位无关的 current/total
│   │       ├── state_machine.py     # TaskStateMachine[TTask] —— 三阶段、崩溃恢复
│   │       ├── progress_bus.py      # Redis Pub/Sub：worker 发布，web 扇出给观察者
│   │       └── path_locks.py        # PathLockRegistry —— 「这个路径被占着吗」
│   │
│   ├── features/                    # ── 按业务能力切分 ──
│   │   ├── catalog/                 # 视频元数据
│   │   │   ├── video_model.py · video_tag_model.py · series_model.py  # 文档模型
│   │   │   ├── catalog_service.py         # 搜索、建议、更新、观看记录、删除
│   │   │   ├── series_service.py          # 系列成员关系与顺序的唯一写入方
│   │   │   └── tag_operation_service.py   # 标签引用计数
│   │   ├── browsing/                # 目录浏览与批量操作
│   │   │   ├── dir_metadata_model.py · dir_metadata_service.py
│   │   │   ├── directory_deletion.py      # DirectoryDeletionStrategy
│   │   │   ├── browse_file_service.py     # 三级浏览、目录内搜索
│   │   │   └── batch_operation_service.py # 批量更新/删除、流式进度
│   │   ├── playback/                # 播放与缩略图（REST）
│   │   │   └── video_stream_service.py · thumbnail_service.py · video_router.py
│   │   └── migration/               # 文件迁移
│   │       ├── migration_task_model.py    # 继承 BaseTaskModel
│   │       ├── migration_batch_model.py · migration_batch.py  # 批次：预检、窗口、汇总
│   │       ├── device_slots.py            # 按设备分配复制名额
│   │       └── migration_service.py       # TaskStateMachine 子类
│   │
│   ├── resolvers/                   # ── GraphQL 交付层：校验 → 委托 → 映射 ──
│   │   ├── query_resolver.py · mutation_resolver.py
│   │   └── subscription_resolver.py · migration_resolver.py
│   │
│   └── schema/                      # ── GraphQL 类型与 schema 装配 ──
│       ├── strawberry_schema.py     # Schema + BigInt 标量 + 错误日志
│       ├── query_schema.py · mutation_schema.py · subscription_schema.py
│       └── types/
│           ├── video_type.py · search_type.py · fileBrowse_type.py
│           ├── migration_type.py · scalars.py
│           └── pydantic_types/      # GraphQL 输入契约
│
├── tests/                           # 920 个用例（pytest --strict-markers），覆盖率 94%
│   ├── conftest.py                  # test_settings、MongoDB / Redis 容器、文档 factory
│   ├── unit/                        # 目录结构镜像 src/
│   │   ├── test_architecture.py     # 依赖方向守卫（AST 扫描）
│   │   ├── test_context_wiring.py · test_worker.py
│   │   ├── platform/                # redis · jobs · media · storage
│   │   ├── features/                # catalog · browsing · playback · migration
│   │   └── schema/                  # Pydantic 输入契约
│   ├── graphql/                     # 解析器测试（查询、变更、订阅）
│   └── integration/                 # 全栈集成测试：按 feature 分目录，一个文件一条用户旅程
│                                    #   （browsing · catalog · migration · journeys）
│
├── e2e/                             # Playwright 旅程，跑在完整的 compose 栈上
│   ├── docker-compose.e2e.yml · e2e.env · seed.py   # 栈覆盖文件、一次性环境变量、测试数据
│   └── journeys/                    # smoke · metadata-search · migration · batch-operations · multi-tab
│
└── front-end/video-app-front/
    ├── codegen.ts                   # GraphQL Codegen 配置
    ├── Dockerfile · nginx.conf      # 两阶段构建 → Nginx + 反向代理
    ├── src/test-setup.ts · src/testing/ # jsdom 补丁；共用测试数据与 Apollo 测试辅助
    └── src/app/                     # 每个 *.ts 旁边都有对应的 *.spec.ts
        ├── app.ts · app.routes.ts · app.config.ts   # 根组件、路由、Apollo（HTTP + WS 分链路）
        ├── core/graphql/
        │   ├── apollo-default-options.ts # 默认 fetch / error 策略，应用与测试共用
        │   ├── documents/           # queries · mutations · subscription · migration
        │   └── generated/graphql.ts # 自动生成 —— 不要手改
        ├── pages/
        │   ├── homepage/            # 收藏 / 最近观看 / 最近更新 / 最多观看 + 标签云
        │   ├── search/              # 过滤、排序、分页
        │   ├── video-player/        # 播放器在上，信息与系列在下
        │   ├── file-browser/        # 目录导航、选择、批量操作
        │   └── management/          # 迁移任务列表
        ├── services/
        │   ├── GQL-service/         # 中心化 GraphQL 访问，ResultState<T>
        │   ├── Http-client-service/ · Page-state-service/ · path-history-service/
        │   ├── migration-tracker-service/ # 标签页级的进度订阅持有者
        │   ├── theme-service/ · toast-service/
        │   ├── validation-service/  # validation.service.ts + validation.rules.ts
        │   └── video-update-event-service/ # 跨标签页事件总线（BroadcastChannel）
        └── shared/
            ├── components/
            │   ├── video-card/ · pagination/ · header/ · sidebar/ · toast-displayer/
            │   ├── video-player-host/     # 全项目唯一 import @videojs/html 的文件
            │   ├── video-edit-panel/ · batch-operation-panel/ · delete-check-panel/
            │   ├── new-folder-panel/ · search-panel/ · migration-panel/
            │   ├── file-browse-table/ · file-browse-grid/ # 表格与缩略图网格两种视图
            │   ├── file-node-menu/ · file-thumbnail/      # 两种视图共用
            │   ├── bottom-toolbar/ · migration-task-list/
            │   ├── series-panel/ · series-reorder-list/ · series-name-input/
            │   └── tag-chip-input/        # FormValueControl<string[]>
            ├── interceptor/ · models/
            └── environments/
```

> **新增一种后台任务类型**：继承 `BaseTaskModel`（在子类上声明自己的 `Settings.name`）和 `TaskStateMachine[YourModel]`，实现三个阶段，再在 `dispatch.Queue` 里给它一条队列，并仿照 `src/workers/worker_migration.py` 写一个 worker 组装根。模板和 dispatcher 一行不用改——测试真的用第二种非迁移任务类型跑通了两者。

> **新增一种存储后端**：在 handler 上声明 `storage_type`、实现 `from_config(spec)`、加进 `_HANDLER_TYPES`，再往 `HandlerConfig` union 里加一个分类配置模型。`_create_handler` 不变，两条守卫测试把这两处登记互相钉死。

## 配置参考

`config.yaml` 使用 [envyaml](https://github.com/thesimj/envyaml) 语法：`$VAR|default` 缺省时回落到默认值，裸的 `$VAR` 为必填。取值来自环境变量或 `.env`（环境变量优先），完整列表见 `.env.example`。

```yaml
# 容器挂载基础路径（Docker 通过环境变量注入，本地开发留空）
ROOT_PATH: $ROOT_PATH|

# 视频资源路径映射（分类 -> pseudo_name -> 宿主机路径）
resource_paths:
  Local-resource:                             # 本地文件系统分类
    Resource-1: $LOCAL_RESOURCE_1             # 宿主机路径写在 .env 里
    Resource-2: $LOCAL_RESOURCE_2
  # S3-resource:                              # S3 兼容存储分类
  #   Resource-1: /                           # S3 用不到宿主机路径

# 每个分类的存储后端。没有条目的分类由本地文件系统服务。
# `type` 是查表的键，拼错会在启动阶段就失败。
# handler_config:
#   S3-resource:
#     type: s3
#     mounts:
#       Resource-1:
#         endpoint_url: $S3_RESOURCE_1_ENDPOINT_URL|http://localhost:9000
#         access_key: $S3_RESOURCE_1_ACCESS_KEY      # 必填，来自 .env
#         secret_key: $S3_RESOURCE_1_SECRET_KEY
#         bucket: $S3_RESOURCE_1_BUCKET|video-app
#         region: $S3_RESOURCE_1_REGION|us-east-1

# 缩略图持久化存储（可选，需要 S3 兼容存储）。
# 不配置则由 ffmpeg 实时生成，不持久化。
# thumbnail_config:
#   storage_category: S3-resource
#   storage_pseudo_name: Resource-1
#   storage_retry_cooldown: 30.0     # 读写失败后跳过该存储的秒数

redis:                           # 所有进程共用：缓存、任务队列、任务进度
  url: $REDIS_URL|redis://localhost:6379/0
  socket_timeout: 1.0            # Redis 不可达时降级为未命中
  key_prefix: video-app

cache_config:
  ttl:                           # 按用途分别设置的秒数，由各调用方写入时传入
    dir_metadata: 300

# 实际生效值为 max(ffmpeg_semaphore_limit, cpu_count // 2)
ffmpeg_semaphore_limit: 4
io_thread_pool_size: 32          # 阻塞式存储 IO（本地磁盘、S3 请求）的线程数

suggestion_limit:
  name: 10
  author: 10
  tag: 20

video_extensions:
  - .mp4
  - .avi
  - .mkv
  - .mov
  - .wmv
  - .flv
  - .webm
  - .m4v
  - .mpg
  - .mpeg
  - .ts

# 必须与前端 environment.ts 保持同步
validation:
  name_max_length: 200
  author_max_length: 50
  introduction_max_length: 2000
  tag_max_length: 30
  max_tags_count: 50
  page_number_min: 1
  page_number_max: 10000
  series_name_max_length: 100
  migration_batch_max_size: 500
  migration_page_size_max: 100

tasks:
  max_concurrent: 4              # 所有设备合计同时复制的迁移数。
  slots_per_device:              # 单个设备上同时复制的数量，按存储类型。同一块机械硬盘上
    local_fs: 1                  # 并发复制，总吞吐反而不如一路。
    s3: 2
  devices: {}                    # "<category>/<pseudo_name>": 设备名。同一块物理盘上的挂载点
                                 # 必须声明相同的名字，否则会被当成两块盘分别限流。
  device_limits: {}              # 设备名: 同时复制数，优先于 slots_per_device。例如在 devices 里
                                 # 把固态盘声明为 ssd-1，再写 "ssd-1: 4"。
  progress_flush_interval: 1.0   # 进度落库的间隔（秒），也是取消请求到达运行中任务的最长延迟。
  observe_watchdog_interval: 10.0  # 订阅多少秒没收到帧就去查一次 DB（worker 崩溃时不会发结束帧）。
  reconcile_interval: 300.0      # 重新投递「消息可能随 Redis 丢失」的 PENDING 任务的间隔（秒）。
  batch_window: 2                # 同一批次同时运行的子任务数，避免一个批次占满所有名额。
  latest_frame_ttl: 60           # 任务最新进度帧的保留秒数，供晚到的观察者读取。

logging:
  log_dir: logs
  rotation: "10 MB"
  retention: "30 days"

mongo:
  host: $MONGO_HOST|localhost
  port: $MONGO_PORT|27017
  database: $MONGO_DATABASE|video_tag_db
  username: $MONGO_USERNAME      # 必填，来自 .env
  password: $MONGO_PASSWORD
```

### 前端环境配置

| 文件 | `backend_api` | 含义 |
| ---- | ------------- | ---- |
| `environment.development.ts` | `"http://localhost:12000"` | 指向本地后端 |
| `environment.ts` | `""` | 相对路径，由 Nginx 代理 |
