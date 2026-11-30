<div align="center">

English | [中文](README.cn.md)

**Video App** - A self-hosted video metadata, streaming and browsing platform over local filesystem and S3-compatible storage

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.142-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Strawberry](https://img.shields.io/badge/Strawberry%20GraphQL-0.331-ff6b9d)](https://strawberry.rocks/)
[![Angular](https://img.shields.io/badge/Angular-22-dd0031?logo=angular)](https://angular.dev/)
[![MongoDB](https://img.shields.io/badge/MongoDB-Beanie%20ODM-47A248?logo=mongodb)](https://www.mongodb.com/)
[![Docker](https://img.shields.io/badge/Docker-compose-2496ed?logo=docker)](https://www.docker.com/)

</div>

---

## Introduction

Video App is a full-stack application for managing, browsing and playing your own video library. Point it at existing directories or S3 buckets in the configuration and it scans them, generates thumbnails, and lets you manage metadata — titles, authors, tags, series, favourites — through a web UI.

Storage sits behind a strategy interface, so a local disk and an S3-compatible bucket (MinIO, RustFS, …) are browsed, played and migrated the same way. Long-running work such as file migration runs in a separate worker process, fed through a Redis Stream queue and fully decoupled from client connections: closing the tab or restarting the web backend never interrupts a task, and a task left unfinished by a worker restart resumes from the phase it stopped at.

## Architecture

The backend is organised by business capability, not by technical layer, with a strictly one-way dependency chain:

```
resolvers/ + schema/   GraphQL delivery — validate, delegate, map
        ↓
features/              catalog · browsing · playback · migration
        ↓
platform/              storage · media · redis · jobs (reusable, knows no feature)
```

<!-- TODO: architecture diagram -->

## Tech Stack

### Backend

| Technology | Version | Purpose |
| ---------- | ------- | ------- |
| Python | 3.12+ | Language (managed by [uv](https://docs.astral.sh/uv/)) |
| FastAPI | 0.142.2 | Web framework |
| Strawberry GraphQL | 0.331.6 | GraphQL server (queries, mutations, WebSocket subscriptions, custom scalars) |
| MongoDB + Beanie | 2.2.0 | Database + async ODM |
| PyMongo | 4.18 | Async MongoDB driver |
| Pydantic | 2.13.5 | Input contracts and settings |
| boto3 | 1.43+ | S3-compatible storage |
| loguru | 0.7+ | Structured logging |
| envyaml | 1.10+ | `$VAR\|default` substitution in `config.yaml` |
| pytest | 9.1+ | Testing (unit + GraphQL + integration) |

### Frontend

| Technology | Version | Purpose |
| ---------- | ------- | ------- |
| Angular | 22.1 | UI framework (standalone, signals, zoneless) |
| Signal Forms | 22.1 | The only form implementation; no `ReactiveFormsModule` |
| TypeScript | 6.0 | Language |
| Apollo Angular | 14.2 | GraphQL client (`@apollo/client` 4.3) |
| graphql-ws | 6.0 | WebSocket subscriptions |
| Angular Material | 22.1 | UI component library |
| Tailwind CSS | 4.1 | Styling framework |
| Video.js | 10 (`@videojs/html`) | Video player (custom elements) |
| graphql-codegen | 6.1 | TypeScript types + Apollo services generation |
| Vitest | 4.0 | Unit and component testing (`@vitest/coverage-v8`) |
| Playwright | 1.65 | End-to-end testing against the full stack |

### Deployment

| Technology | Version | Purpose |
| ---------- | ------- | ------- |
| Docker Compose | - | Orchestration (frontend / backend / migration worker / MongoDB / Redis / RustFS) |
| Nginx | alpine | Frontend server + reverse proxy |
| ffmpeg / ffprobe | - | Thumbnails, duration probing, on-the-fly transcoding |
| RustFS / MinIO | - | S3-compatible object storage (optional) |
| Redis | 8 | Cache, task queues (Redis Streams), progress Pub/Sub |
| GitHub Actions | - | CI: tests → e2e → push the tested images to Docker Hub |

## Features

### Catalog & Search

- **Paginated search** across title, author and tags, with category filtering and five sort options (Latest Viewed, Last Updated, Most Viewed, Loved, Longest).
- **Autocomplete** for titles, authors and tags; tag suggestions are ranked by reference count, with prefix matches ahead of substring matches.
- **Metadata editing** — title, author, introduction, tags, favourite, series. Tag reference counts move by the difference between the old and new sets, so a tag that survives an edit is neither double-counted nor dropped.
- **View tracking** — view counts and last-viewed timestamps, merged into the page without a re-query.

### Directory Browsing & Batch Operations

- **Three-level navigation** — root → category → configured mount point → filesystem entries, over local disks and S3 buckets alike.
- **Batched document sync** — entering a directory resolves all its videos in one query and at most one bulk write; `ffprobe` runs only for entries whose duration is missing.
- **In-directory recursive search** by name, author and tags. A MongoDB query narrows the candidates and a storage walk confirms which files still exist, so deleted-but-still-recorded entries never surface as playable.
- **Batch edit and delete** over a selection or a whole directory, with progress streamed over WebSocket. One request carries both `addTags` and `removeTags`, resolved as `(old | add) - remove`.
- **Explicit empty-folder visibility** — folders you created or chose to keep stay listed even when empty; folders you deleted stay hidden regardless of what is still inside them.

### Series Management

- **Ordered series** with autocomplete over existing names (substring match, prefix matches first).
- **Series are documents of their own** — each one is a name plus the ordered list of its members' ids, and a video only points back at its series. Position is the index in that list, so there is no stored number to drift: gaps and duplicate order values cannot occur, and a video leaving a series (edited out, moved elsewhere, or deleted) simply closes up behind it.
- **Reordering a subset is safe** — the batch panel sends a relative sequence and the backend decides the placement, so reordering three videos inside a series of five moves only those three and leaves the rest where they are.
- **Empty series disappear** — when the last member leaves, the series document is removed, so autocomplete never offers a name with nothing behind it.

### Playback & Thumbnails

- **Range-request streaming** in 1 MB chunks for `mp4`/`webm`; other formats are transcoded to fragmented MP4 on the fly.
- **Thumbnails** generated with ffmpeg, optionally persisted to S3. The storage key is derived from the video's ObjectId, so it survives renames and migrations, and keys written by the old naming scheme are detected and regenerated lazily.
- **Series side panel** on the player page, auto-scrolled to the video being played and refreshed in place when any listed entry changes.

### File Migration & Background Tasks

- **Preflight checks** — source exists, free space, name conflicts, active tasks, same-location detection — with `rename` / `overwrite` / `skip` conflict strategies.
- **Three-phase state machine** — copy, repoint the database, clean up the source — with a crash-recovery matrix that resumes from the phase a restart interrupted rather than starting over.
- **No needless copying inside one storage** — a move within one local filesystem is a hard link (or a rename where links are unsupported), and a move within one S3 bucket is copied by the server in parts (UploadPartCopy), so the bytes never pass through the worker. Anything else — across categories, buckets or volumes — is streamed.
- **Tasks outlive connections and restarts** — migrations run in their own worker process (Taskiq over a Redis Stream); the web process only queues them and relays their progress from Redis Pub/Sub. Subscribing never starts a task and unsubscribing never stops one, so refreshing the page, watching from several tabs, or restarting the backend is safe.
- **Copy slots per device** — `tasks.max_concurrent` caps copies in total, `tasks.slots_per_device` caps them per disk or bucket, so two copies never thrash the same spinning disk while copies between idle devices still run.
- **Migration locks propagate** — every query returning a video fills an `isLocked` flag in one batched lookup, and the UI disables every entry point for locked rows. Each mutation re-checks independently, so bypassing the UI is refused too.

### Storage Abstraction

- **Declarative backend selection** — `handler_config` names a `type` per category and a lookup table maps it to a handler class. Adding a backend is two registrations; the dispatcher does not change.
- **Local filesystem and S3** behind one interface, including directory creation and deletion, which S3 has no native concept of.
- **Configuration errors fail at startup** — a misspelled storage type is rejected by a Pydantic discriminated union during `init_settings()`, not on the first user request.

## Quick Start

Requirements:

| Dependency | Version | Required | Notes |
| ---------- | ------- | -------- | ----- |
| Python | 3.12+ | Yes | Backend runtime |
| uv | latest | Yes | Python package manager |
| Node.js | 24+ | Yes | Frontend build |
| MongoDB | 6.0+ | Yes | Database |
| Redis | 7+ | Yes | Cache, task queues, task progress |
| ffmpeg / ffprobe | - | Yes | Thumbnails, duration, transcoding |
| Docker | - | Recommended | One-command deployment (see below) |

> If you prefer not to install MongoDB and Redis locally, start just those two services: `docker-compose up -d mongodb redis`.

### 1. Clone the project

```bash
git clone <repository-url>
cd video-app
```

### 2. Install uv

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 3. Configure the backend

Machine-specific values and secrets live in a single `.env` file, read by both the backend and Docker Compose:

```bash
cp .env.example .env
```

Then fill it in — at least the video directories and the credentials:

```bash
LOCAL_RESOURCE_1=/your/video/path1
LOCAL_RESOURCE_2=/your/video/path2
LOCAL_RESOURCE_3=/your/video/path3
MONGO_USERNAME=...
MONGO_PASSWORD=...
REDIS_URL=redis://localhost:6379/0
```

`config.yaml` references these with [envyaml](https://github.com/thesimj/envyaml) syntax: `$VAR|default` falls back to the default, a bare `$VAR` is required and the backend refuses to start without it. A variable set in the real environment beats `.env`. `.env` is git-ignored; `.env.example` documents every variable.

Make sure MongoDB and Redis are running — either a local installation or the container from `docker-compose.yml`. A user with CRUD, collection and index permissions on `video_tag_db` is optional if auth is disabled.

See [Configuration Reference](#configuration-reference) for every option, including S3 storage and thumbnail persistence.

### 4. Start the application

**Backend:**

```bash
uv sync
# Once, on a new database: create the first admin (asks for the password twice).
uv run -m src.scripts.accounts ensure-admin
uv run main.py
```

Every page and API requires a login. The application never creates an account itself: without `ensure-admin` it starts normally, but nobody can log in.

The backend runs at `http://localhost:12000`. It needs Redis (`REDIS_URL`): the cache, the task queues and task progress all live there.

**Migration worker** (a second terminal; migrations stay queued until it runs):

```bash
uv run taskiq worker src.workers.worker_migration:create_broker --workers 1 --ack-type when_received --max-async-tasks 16
```

Run exactly one worker process (`--workers 1`): on startup it treats every unfinished migration as its own orphan and resumes it.

**Frontend:**

Point `front-end/video-app-front/src/environments/environment.development.ts` at the backend:

```typescript
export const environment = {
    production: false,
    backend_api: "http://localhost:12000",
    // ... keep the rest as-is
}
```

```bash
cd front-end/video-app-front
npm install

# Only needed when the backend GraphQL schema changed
npm run codegen

npm start
```

The frontend runs at `http://localhost:4200`.

## Testing & CI

| Layer | Tool | Where | Run |
| ----- | ---- | ----- | --- |
| Backend unit / GraphQL / integration | pytest (+ testcontainers for MongoDB and Redis) | `tests/` | `uv run -m pytest` |
| Frontend unit & component | Vitest via `@angular/build:unit-test` (jsdom) | `*.spec.ts` next to each file | `npm test` / `npm run test:ci` (with coverage) |
| End-to-end | Playwright against the full Docker Compose stack | `e2e/` | see below |

Integration tests are organised by feature, one user journey per file (`tests/integration/browsing/`, `catalog/`, `migration/`, `journeys/`). Frontend specs assert GraphQL traffic with `ApolloTestingController` and the codegen-generated documents, on a client configured with the app's own default options.

**End-to-end.** The journeys run against the real stack — frontend, backend, migration worker, MongoDB, Redis and RustFS — started from the root `docker-compose.yml` plus an override file. A one-off seed service generates the test videos with ffmpeg and creates the bucket, and every journey only touches its own seeded directory, so they share one stack.

```bash
cd e2e
npm ci
npx playwright install chromium
npm run stack:up      # build the images and start the stack (port 8080)
npm test
npm run stack:down    # also drops the volumes, so the next run starts clean
```

**CI** (`.github/workflows/ci.yml`) runs on pushes and pull requests to `main` and `develop`: backend and frontend tests in parallel, then the e2e job builds both images once (layer-cached), runs the journeys against them, and — on a push to `main` only — pushes **those same tested images** to Docker Hub as `latest` and `sha-<short sha>`. Dependencies install from the committed lock files (`uv.lock`, `package-lock.json`) everywhere, so tests, e2e and the published images use the same versions.

## Docker Deployment

Docker Compose orchestrates the Angular frontend (Nginx), the FastAPI backend, the migration worker, MongoDB, Redis, and RustFS as S3-compatible storage. The backend and the worker share one image and one configuration block (a YAML anchor), so a mount is declared once. Data is persisted through bind mounts, so `docker-compose down` does not lose it.

### 1. Prerequisites

- [Docker](https://www.docker.com/products/docker-desktop/) and Docker Compose
- The host directories holding the videos you want to serve

### 2. Map your video directories

Create `.env` from `.env.example` as in local development. Compose reads the same file: `LOCAL_RESOURCE_n` become the backend's volume mounts (`/app/resources/Local-resource/Resource-n`), the credentials configure MongoDB, RustFS and the backend, and `REDIS_MAXMEMORY` caps the Redis container.

Addresses that only exist inside the compose network (`MONGO_HOST=mongodb`, `REDIS_URL=redis://redis:6379/0`, `S3_RESOURCE_1_ENDPOINT_URL=http://rustfs:9000`) and `ROOT_PATH=/app/resources` are set in `docker-compose.yml` and override `.env`, so `.env` keeps the host-side values for local development.

> Adding a mount means one line in `.env`, one in `config.yaml`'s `resource_paths`, and one volume in `docker-compose.yml`.
>
> `mongo-init.js` creates the app user from `MONGO_DATABASE` / `MONGO_USERNAME` / `MONGO_PASSWORD` only when MongoDB initialises an **empty** data directory; changing them later means updating the user in MongoDB yourself.

### 3. Start

Set `ADMIN_PASSWORD` (8-128 characters; optionally `ADMIN_USERNAME`, default `AppAdmin`) in `.env` before the first start. The one-shot `init-admin` service creates that admin on an empty database before the backend starts; on later starts it finds the admin and exits without reading the password, so `ADMIN_PASSWORD` can then be removed from `.env`.

```bash
docker-compose up -d
```

### 4. Service access

| Service | Address | Default user | Default password | Notes |
| ------- | ------- | ------------ | ---------------- | ----- |
| **Frontend** | [http://localhost](http://localhost) | - | - | Web UI |
| **Backend API** | [http://localhost:12000](http://localhost:12000) | - | - | GraphQL + REST |
| **MongoDB** | `localhost:27017` | - | - | Database (`video_tag_db`) |
| **RustFS console** | [http://localhost:10086](http://localhost:10086) | `rustfsadmin` | `rustfsadmin` | Object storage management |
| **RustFS API** | `localhost:9000` | `rustfsadmin` | `rustfsadmin` | S3-compatible endpoint |

### 5. Common operations

```bash
# Service status
docker-compose ps

# Backend logs
docker-compose logs -f backend

# Migration worker logs
docker-compose logs -f worker-migration

# Rebuild and redeploy after pulling new code
docker-compose up -d --build

# Live-reload during development
docker-compose watch

# Stop and remove services (bind-mounted data is kept)
docker-compose down

# Forgot a password: set a new one (asked twice) and end all of that user's sessions
docker-compose exec backend python -m src.scripts.accounts reset-password --username AppAdmin

# Add an account (role user or admin)
docker-compose exec backend python -m src.scripts.accounts create-user --username alice --role user

# Prune intermediate build layers
docker image prune -f
```

## Screenshots

<!-- TODO: screenshots -->

## Project Structure

```
video-app/
├── main.py                          # Backend entry (localhost:12000)
├── config.yaml                      # Configuration (envyaml syntax, values from .env)
├── .env.example                     # Every environment variable, documented; copy to .env
├── Dockerfile                       # Backend image
├── docker-compose.yml               # frontend + backend + worker-migration + MongoDB + Redis + RustFS
├── pyproject.toml · uv.lock         # Dependencies and the lock file every install uses
├── .github/workflows/ci.yml         # CI: backend + frontend tests → e2e → push images
│
├── src/
│   ├── app.py                       # App factory: logging, Mongo, task queues + progress bus, CORS, routers
│   ├── workers/                     # ── Task-queue processes (the only modules that import taskiq) ──
│   │   ├── dispatch.py              # One Redis Stream broker per queue, submit, reconcile, recover
│   │   └── worker_migration.py      # Migration worker's assembly root (taskiq entry: create_broker)
│   ├── config.py                    # Settings (Pydantic + envyaml), handler config union
│   ├── constants/                   # Named constants not worth a setting, one file per concern (http · media · storage · tasks · redis · schema · log)
│   ├── context.py                   # DI container: 15 services + the process's RedisService / RedisCache + path-lock registry
│   ├── errors.py                    # Custom exceptions; REST routes raise them and app.py maps each to a status code
│   ├── logger.py                    # loguru configuration
│   │
│   ├── db/
│   │   └── setup_mongo.py           # Mongo client + Beanie init (registers the 6 documents)
│   │
│   ├── platform/                    # ── Reusable core; imports no feature ──
│   │   ├── redis/                   # redis_service (the one connection + key names) · redis_cache
│   │   ├── media/
│   │   │   └── ffmpeg_service.py    # Thumbnails, duration, transcoding (semaphore-gated)
│   │   ├── storage/                 # Strategy pattern over storage backends
│   │   │   ├── base_resource_handler.py   # Abstract handler + HandlerBuildSpec
│   │   │   ├── base_file_entry.py         # File entry abstraction + FileStat
│   │   │   ├── absolute_path.py           # DB path ↔ FS path conversion
│   │   │   ├── resource_handler_service.py# storage_type → handler class lookup
│   │   │   ├── local_fs/                  # os.scandir + aiofiles
│   │   │   └── s3/                        # boto3, presigned URLs, prefix listing
│   │   └── jobs/                    # Generic background-task template
│   │       ├── task_model.py        # TaskStatus + BaseTaskModel (progress via accessors)
│   │       ├── progress.py          # ProgressFrame — unit-agnostic current/total
│   │       ├── state_machine.py     # TaskStateMachine[TTask] — 3 phases, crash recovery
│   │       ├── progress_bus.py      # Redis Pub/Sub: worker publishes, web fans out to observers
│   │       └── path_locks.py        # PathLockRegistry — "is this path busy?"
│   │
│   ├── features/                    # ── Business capabilities ──
│   │   ├── catalog/                 # Video metadata
│   │   │   ├── video_model.py · video_tag_model.py · series_model.py  # Documents
│   │   │   ├── catalog_service.py         # Search, suggest, update, record view, delete
│   │   │   ├── series_service.py          # Sole writer of series membership and order
│   │   │   └── tag_operation_service.py   # Tag reference counts
│   │   ├── browsing/                # Directory browsing and batch operations
│   │   │   ├── dir_metadata_model.py · dir_metadata_service.py
│   │   │   ├── directory_deletion.py      # DirectoryDeletionStrategy
│   │   │   ├── browse_file_service.py     # 3-level navigation, in-directory search
│   │   │   └── batch_operation_service.py # Batch update/delete, streaming progress
│   │   ├── playback/                # Streaming and thumbnails (REST)
│   │   │   └── video_stream_service.py · thumbnail_service.py · video_router.py
│   │   └── migration/               # File migration
│   │       ├── migration_task_model.py    # Extends BaseTaskModel
│   │       ├── migration_batch_model.py · migration_batch.py  # Batches: preflight, window, summary
│   │       ├── device_slots.py            # Copy slots per device
│   │       └── migration_service.py       # TaskStateMachine subclass
│   │
│   ├── resolvers/                   # ── GraphQL delivery: validate → delegate → map ──
│   │   ├── query_resolver.py · mutation_resolver.py
│   │   └── subscription_resolver.py · migration_resolver.py
│   │
│   └── schema/                      # ── GraphQL types and schema assembly ──
│       ├── strawberry_schema.py     # Schema + BigInt scalar + error logging
│       ├── query_schema.py · mutation_schema.py · subscription_schema.py
│       └── types/
│           ├── video_type.py · search_type.py · fileBrowse_type.py
│           ├── migration_type.py · scalars.py
│           └── pydantic_types/      # GraphQL input contracts
│
├── tests/                           # 920 cases (pytest --strict-markers), 94% coverage
│   ├── conftest.py                  # test_settings, MongoDB / Redis containers, document factories
│   ├── unit/                        # Mirrors src/
│   │   ├── test_architecture.py     # Dependency-direction guards (AST scan)
│   │   ├── test_context_wiring.py · test_worker.py
│   │   ├── platform/                # redis · jobs · media · storage
│   │   ├── features/                # catalog · browsing · playback · migration
│   │   └── schema/                  # Pydantic input contracts
│   ├── graphql/                     # Resolver tests (queries, mutations, subscriptions)
│   └── integration/                 # Full-stack journeys, one per file, grouped by feature
│                                    #   (browsing · catalog · migration · journeys)
│
├── e2e/                             # Playwright journeys against the full compose stack
│   ├── docker-compose.e2e.yml · e2e.env · seed.py   # Stack override, throwaway env, test data
│   └── journeys/                    # smoke · metadata-search · migration · batch-operations · multi-tab
│
└── front-end/video-app-front/
    ├── codegen.ts                   # GraphQL codegen config
    ├── Dockerfile · nginx.conf      # Two-stage build → Nginx + reverse proxy
    ├── src/test-setup.ts · src/testing/ # jsdom stubs; shared fixtures and Apollo testing helper
    └── src/app/                     # every *.ts has its *.spec.ts next to it
        ├── app.ts · app.routes.ts · app.config.ts   # Root, routes, Apollo (HTTP + WS links)
        ├── core/graphql/
        │   ├── apollo-default-options.ts # Default fetch/error policies, shared with the specs
        │   ├── documents/           # queries · mutations · subscription · migration
        │   └── generated/graphql.ts # Auto-generated — never edit by hand
        ├── pages/
        │   ├── homepage/            # Loved / Latest / Last updated / Most viewed + tag cloud
        │   ├── search/              # Filters, sorting, pagination
        │   ├── video-player/        # Player on top, details + series below
        │   ├── file-browser/        # Directory navigation, selection, batch operations
        │   └── management/          # Migration task list
        ├── services/
        │   ├── GQL-service/         # Centralised GraphQL access, ResultState<T>
        │   ├── Http-client-service/ · Page-state-service/ · path-history-service/
        │   ├── migration-tracker-service/ # Tab-scoped owner of progress subscriptions
        │   ├── theme-service/ · toast-service/
        │   ├── validation-service/  # validation.service.ts + validation.rules.ts
        │   └── video-update-event-service/ # Cross-tab event bus (BroadcastChannel)
        └── shared/
            ├── components/
            │   ├── video-card/ · pagination/ · header/ · sidebar/ · toast-displayer/
            │   ├── video-player-host/     # The only file importing @videojs/html
            │   ├── video-edit-panel/ · batch-operation-panel/ · delete-check-panel/
            │   ├── new-folder-panel/ · search-panel/ · migration-panel/
            │   ├── file-browse-table/ · file-browse-grid/ # Table and thumbnail-grid views
            │   ├── file-node-menu/ · file-thumbnail/      # Shared by both views
            │   ├── bottom-toolbar/ · migration-task-list/
            │   ├── series-panel/ · series-reorder-list/ · series-name-input/
            │   └── tag-chip-input/        # FormValueControl<string[]>
            ├── interceptor/ · models/
            └── environments/
```

> **Adding a background task type**: subclass `BaseTaskModel` (declaring its own `Settings.name`) and `TaskStateMachine[YourModel]`, implement the three phases, then give it a queue in `dispatch.Queue` and a worker assembly root like `src/workers/worker_migration.py`. The template and the dispatcher need no changes — tests drive a non-migration task type through both to prove it.

> **Adding a storage backend**: declare `storage_type` on the handler, implement `from_config(spec)`, add it to `_HANDLER_TYPES`, and add a category config model to the `HandlerConfig` union. `_create_handler` does not change, and two guard tests pin the two registrations to each other.

## Configuration Reference

`config.yaml` uses [envyaml](https://github.com/thesimj/envyaml) syntax: `$VAR|default` falls back to the default, a bare `$VAR` is required. Values come from the environment or `.env` (environment wins); see `.env.example` for the full list.

```yaml
# Container mount base path (set via env var in Docker, empty for local dev)
ROOT_PATH: $ROOT_PATH|

# Video resource path mapping (category -> pseudo_name -> host path)
resource_paths:
  Local-resource:                             # Local filesystem category
    Resource-1: $LOCAL_RESOURCE_1             # host paths live in .env
    Resource-2: $LOCAL_RESOURCE_2
  # S3-resource:                              # S3-compatible category
  #   Resource-1: /                           # host path is unused for S3

# Storage backend per category. A category with no entry is served by the local
# filesystem. `type` is the lookup key; a misspelling fails at startup.
# handler_config:
#   S3-resource:
#     type: s3
#     mounts:
#       Resource-1:
#         endpoint_url: $S3_RESOURCE_1_ENDPOINT_URL|http://localhost:9000
#         access_key: $S3_RESOURCE_1_ACCESS_KEY      # required, from .env
#         secret_key: $S3_RESOURCE_1_SECRET_KEY
#         bucket: $S3_RESOURCE_1_BUCKET|video-app
#         region: $S3_RESOURCE_1_REGION|us-east-1

# Thumbnail persistence (optional, needs S3-compatible storage).
# Without it, thumbnails are generated on the fly and not persisted.
# thumbnail_config:
#   storage_category: S3-resource
#   storage_pseudo_name: Resource-1
#   storage_retry_cooldown: 30.0     # Seconds the storage is skipped after a failed read/write

redis:                           # Cache, task queues and progress, for every process
  url: $REDIS_URL|redis://localhost:6379/0
  socket_timeout: 1.0            # An unreachable Redis degrades to cache misses
  key_prefix: video-app

cache_config:
  ttl:                           # Seconds per purpose; each caller passes its own
    dir_metadata: 300

# Effective value is max(ffmpeg_semaphore_limit, cpu_count // 2)
ffmpeg_semaphore_limit: 4
io_thread_pool_size: 32          # Threads for blocking storage IO (local disk, S3 requests)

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

# Must stay in sync with the frontend's environment.ts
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
  max_concurrent: 4              # Migrations copying at once, across every device.
  slots_per_device:              # Copies at once on ONE device, by storage type. Several
    local_fs: 1                  # copies on one spinning disk are slower in total than one.
    s3: 2
  devices: {}                    # "<category>/<pseudo_name>": device name. Mounts on the same
                                 # physical disk must share a name, or they are throttled as
                                 # separate disks.
  device_limits: {}              # Device name: copies at once, overriding slots_per_device —
                                 # e.g. "ssd-1: 4" for a solid-state disk declared in devices.
  progress_flush_interval: 1.0   # Seconds between progress writes to MongoDB; also bounds how
                                 # long a cancel takes to reach a running task.
  observe_watchdog_interval: 10.0  # Seconds without a frame before a subscription checks the
                                 # DB (a crashed worker sends no final frame).
  reconcile_interval: 300.0      # Seconds between re-sends of PENDING tasks whose message may
                                 # have been lost with Redis.
  batch_window: 2                # Children of one batch running at once, so one batch cannot
                                 # take every slot.
  latest_frame_ttl: 60           # Seconds a task's latest progress frame is kept for late observers.

logging:
  log_dir: logs
  rotation: "10 MB"
  retention: "30 days"

mongo:
  host: $MONGO_HOST|localhost
  port: $MONGO_PORT|27017
  database: $MONGO_DATABASE|video_tag_db
  username: $MONGO_USERNAME      # required, from .env
  password: $MONGO_PASSWORD
```

### Frontend environment

| File | `backend_api` | Meaning |
| ---- | ------------- | ------- |
| `environment.development.ts` | `"http://localhost:12000"` | Points at the local backend |
| `environment.ts` | `""` | Relative paths, proxied by Nginx |