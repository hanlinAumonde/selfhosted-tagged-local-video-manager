from dataclasses import dataclass
from urllib.parse import urlsplit
from enum import Enum
import strawberry
from typing import Annotated

from fastapi import Depends, WebSocketException, status
from starlette.requests import HTTPConnection
from starlette.responses import Response

from src.config import Settings, get_settings
from src.config import Settings
from src.constants.tasks import MIGRATION_EXECUTOR_KEY

from src.features.browsing.services.batch_operation_service import BatchOperationService
from src.features.browsing.services.browse_file_service import BrowseFileService
from src.features.catalog.services.catalog_service import CatalogService
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.migration.services.migration_service import MigrationService
from src.features.migration.services.migration_task_service import MigrationTaskService
from src.features.catalog.services.series_service import SeriesService
from src.features.catalog.services.tag_operation_service import TagOperationService
from src.features.playback.services.thumbnail_service import ThumbnailService
from src.features.playback.services.video_stream_service import VideoStreamService
from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.request_auth import RequestAuth
from src.features.accounts.services.session_store import SessionStore
from src.features.library.services.library_service import LibraryService
from src.features.migration.models.migration_task_model import MigrationTaskModel

from src.platform.jobs.dispatch.task_dispatcher import TaskDispatcher
from src.platform.jobs.dispatch.queue_enum import Queue
from src.platform.jobs.path_locks import PathLockRegistry
from src.platform.jobs.progress.progress_bus import ProgressBus
from src.platform.jobs.progress.progress_publisher import ProgressPublisher
from src.platform.media.ffmpeg_service import FFmpegService
from src.platform.redis.redis_cache import RedisCache
from src.platform.redis.redis_service import RedisService
from src.platform.storage.resource_handler_service import ResourceHandlerService

class ContextEnum(Enum):
    SETTINGS = Settings
    RESOURCE_HANDLER_SERVICE = ResourceHandlerService
    FFMPEG_SERVICE = FFmpegService
    THUMBNAIL_SERVICE = ThumbnailService
    TAG_OPERATION_SERVICE = TagOperationService
    SERIES_SERVICE = SeriesService
    DIR_METADATA_SERVICE = DirMetadataService
    BROWSE_FILE_SERVICE = BrowseFileService
    CATALOG_SERVICE = CatalogService
    LIBRARY_SERVICE = LibraryService
    BATCH_OPERATION_SERVICE = BatchOperationService
    MIGRATION_TASK_SERVICE = MigrationTaskService
    MIGRATION_SERVICE = MigrationService
    MIGRATION_DISPATCHER = TaskDispatcher
    PROGRESS_BUS = ProgressBus
    PROGRESS_PUBLISHER = ProgressPublisher
    ACCOUNT_SERVICE = AccountService
    SESSION_STORE = SessionStore
    REQUEST_AUTH = RequestAuth

_redis_service: RedisService | None = None
_redis_cache: RedisCache | None = None
_resource_handler_service: ResourceHandlerService | None = None
_ffmpeg_service: FFmpegService | None = None
_tag_operation_service: TagOperationService | None = None
_series_service: SeriesService | None = None
_library_service: LibraryService | None = None
_migration_task_service: MigrationTaskService | None = None
_task_infrastructure: "TaskInfrastructure | None" = None
_path_lock_registry: PathLockRegistry | None = None
_thumbnail_service: ThumbnailService | None = None
_account_service: AccountService | None = None
_session_store: SessionStore | None = None

def get_redis_service(settings: Settings = Depends(get_settings)) -> RedisService:
    """
    The process's one Redis connection, built on first use and closed by the app lifespan.

    :param settings: The settings to build the connection from on first use.
    :type settings: Settings
    :rtype: RedisService
    """
    global _redis_service
    if _redis_service is None:
        _redis_service = RedisService(settings.redis)
    return _redis_service


def get_redis_cache(redis: RedisService = Depends(get_redis_service)) -> RedisCache:
    """
    The process-wide cache, on the process's Redis connection.

    :param redis: The connection the cache uses.
    :type redis: RedisService
    :rtype: RedisCache
    """
    global _redis_cache
    if _redis_cache is None:
        _redis_cache = RedisCache(redis)
    return _redis_cache

def get_account_service(settings: Settings = Depends(get_settings)) -> AccountService:
    """
    The process's account service. One per process: it keeps a dummy hash computed once,
    so an unknown username costs a verification and not a hash plus a verification.

    :param settings: The settings to build it from on first use.
    :type settings: Settings
    :rtype: AccountService
    """
    global _account_service
    if _account_service is None:
        _account_service = AccountService(validation=settings.validation)
    return _account_service


def get_session_store(
    settings: Settings = Depends(get_settings),
    redis: RedisService = Depends(get_redis_service),
) -> SessionStore:
    """
    The process's session store, on the process's Redis connection.

    :param settings: Its ``auth`` section configures cookie and expiry.
    :type settings: Settings
    :param redis: The connection sessions are kept on.
    :type redis: RedisService
    :rtype: SessionStore
    """
    global _session_store
    if _session_store is None:
        _session_store = SessionStore(redis, settings.auth)
    return _session_store


def get_request_auth(
    connection: HTTPConnection,
    response: Response = None,  # type: ignore[assignment]  # absent on a WebSocket
    sessions: SessionStore = Depends(get_session_store),
    settings: Settings = Depends(get_settings),
) -> RequestAuth:
    """
    Who an HTTP request or WebSocket connection is from, read from its session cookie.

    :param connection: The request or WebSocket.
    :type connection: HTTPConnection
    :param response: The response its Set-Cookie headers are added to.
    :type response: Response
    :param sessions: Where sessions live.
    :type sessions: SessionStore
    :param settings: Its ``auth`` section names the cookie.
    :type settings: Settings
    :rtype: RequestAuth
    """
    return RequestAuth.from_connection(connection, response, sessions, settings.auth)
RequestAuthDep = Annotated[RequestAuth, Depends(get_request_auth)]


def websocket_origin_allowed(origin: str | None, host: str) -> bool:
    """
    Whether a WebSocket handshake comes from a page of this site.

    WebSocket handshakes are exempt from CORS, so without this any site could open a
    subscription with the user's cookie. Only host names are compared: nginx forwards
    ``$host`` without the port, while the browser's Origin keeps it.

    :param origin: The handshake's Origin header; absent from non-browser clients, which
        carry no ambient cookie to hijack.
    :type origin: str | None
    :param host: The handshake's Host header.
    :type host: str
    :rtype: bool
    """
    if origin is None:
        return True
    origin_host = urlsplit(origin).hostname
    return origin_host is not None and origin_host == urlsplit(f"//{host}").hostname


def get_resource_handler_service(settings: Settings = Depends(get_settings)) -> ResourceHandlerService | None:
    global _resource_handler_service
    if _resource_handler_service is None:
        _resource_handler_service = ResourceHandlerService(settings=settings)
    return _resource_handler_service
ResourceHandlerServiceDep = Annotated[ResourceHandlerService, Depends(get_resource_handler_service)]

def get_ffmpeg_service(settings: Settings = Depends(get_settings)) -> FFmpegService | None:
    global _ffmpeg_service
    if _ffmpeg_service is None:
        _ffmpeg_service = FFmpegService(semaphore_limit=settings.ffmpeg_semaphore_limit)
    return _ffmpeg_service
FFmpegServiceDep = Annotated[FFmpegService, Depends(get_ffmpeg_service)]

def get_tag_operation_service(settings: Settings = Depends(get_settings)) -> TagOperationService | None:
    global _tag_operation_service
    if _tag_operation_service is None:
        _tag_operation_service = TagOperationService(settings=settings)
    return _tag_operation_service

def get_series_service() -> SeriesService | None:
    global _series_service
    if _series_service is None:
        _series_service = SeriesService()
    return _series_service

def get_library_service(settings: Settings = Depends(get_settings)) -> LibraryService:
    global _library_service
    if _library_service is None:
        _library_service = LibraryService(view_history_limit=settings.library.view_history_limit)
    return _library_service

def get_dir_metadata_service(
    settings: Settings = Depends(get_settings),
    resource_handler_service = Depends(get_resource_handler_service),
    cache = Depends(get_redis_cache)
) -> DirMetadataService | None:
    return DirMetadataService(
        settings=settings,
        resource_handler_service=resource_handler_service,
        cache=cache,
    )

def get_thumbnail_service(
    resource_handler_service = Depends(get_resource_handler_service),
    ffmpeg = Depends(get_ffmpeg_service),
    settings: Settings = Depends(get_settings),
) -> ThumbnailService | None:
    # One per process: its storage breaker has to remember an outage across requests.
    global _thumbnail_service
    if _thumbnail_service is None:
        _thumbnail_service = ThumbnailService(
            settings=settings,
            resource_handler_service=resource_handler_service,
            ffmpeg_service=ffmpeg,
        )
    return _thumbnail_service
ThumbnailServiceDep = Annotated[ThumbnailService, Depends(get_thumbnail_service)]

def get_path_lock_registry(
    resource_handler_service = Depends(get_resource_handler_service),
    dir_metadata_service = Depends(get_dir_metadata_service),
    settings: Settings = Depends(get_settings),
) -> PathLockRegistry | None:
    """
    The registry that tells readers whether a file is spoken for by unfinished work.

    Wiring it up is this module's job precisely because it is the only place allowed to
    know both sides: the features that hold paths, and the features that display them.
    Registration happens here rather than at startup so the registry is never handed out
    half-built — an empty one would silently report every file as free.
    """
    global _path_lock_registry
    if _path_lock_registry is None:
        registry = PathLockRegistry()
        registry.register(
            MIGRATION_EXECUTOR_KEY,
            get_migration_task_service(
                resource_handler_service, dir_metadata_service, settings,
                get_series_service(), get_library_service(settings),
            ),
        )
        _path_lock_registry = registry
    return _path_lock_registry

def get_browse_file_service(
    settings: Settings = Depends(get_settings),
    dir_metadata_service = Depends(get_dir_metadata_service),
    resource_handler_service = Depends(get_resource_handler_service),
    ffmpeg_service = Depends(get_ffmpeg_service),
    path_locks = Depends(get_path_lock_registry)
) -> BrowseFileService | None:
    return BrowseFileService(
        settings=settings,
        dir_metadata_service=dir_metadata_service,
        resource_handler_service=resource_handler_service,
        ffmpegService=ffmpeg_service,
        path_locks=path_locks
    )
# BrowseFileServiceDep = Annotated[BrowseFileService, Depends(get_browse_file_service)]

def get_batch_operation_service(
    dir_metadata_service = Depends(get_dir_metadata_service),
    tag_operation_service = Depends(get_tag_operation_service),
    thumbnail_service = Depends(get_thumbnail_service),
    resource_handler_service = Depends(get_resource_handler_service),
    ffmpeg_service = Depends(get_ffmpeg_service),
    series_service = Depends(get_series_service),
    library_service = Depends(get_library_service),
) -> BatchOperationService | None:
    return BatchOperationService(
        dir_metadata_service=dir_metadata_service,
        tag_operation_service=tag_operation_service,
        thumbnail_service=thumbnail_service,
        resource_handler_service=resource_handler_service,
        ffmpeg_service=ffmpeg_service,
        series_service=series_service,
        library_service=library_service,
    )

def get_catalog_service(
    settings: Settings = Depends(get_settings),
    tag_operation_service = Depends(get_tag_operation_service),
    dir_metadata_service = Depends(get_dir_metadata_service),
    resource_handler_service = Depends(get_resource_handler_service),
    ffmpeg_service = Depends(get_ffmpeg_service),
    path_locks = Depends(get_path_lock_registry),
    series_service = Depends(get_series_service),
    library_service = Depends(get_library_service),
) -> CatalogService | None:
    return CatalogService(
        settings=settings,
        tag_operation_service=tag_operation_service,
        dir_metadata_service=dir_metadata_service,
        resource_handler_service=resource_handler_service,
        ffmpeg_service=ffmpeg_service,
        path_locks=path_locks,
        series_service=series_service,
        library_service=library_service,
    )

def get_migration_task_service(
    resource_handler_service=Depends(get_resource_handler_service),
    dir_metadata_service=Depends(get_dir_metadata_service),
    settings: Settings = Depends(get_settings),
    series_service=Depends(get_series_service),
    library_service=Depends(get_library_service),
) -> MigrationTaskService | None:
    global _migration_task_service
    if _migration_task_service is None:
        _migration_task_service = MigrationTaskService(
            resource_handler_service=resource_handler_service,
            dir_metadata_service=dir_metadata_service,
            series_service=series_service,
            library_service=library_service,
            progress_flush_interval=settings.tasks.progress_flush_interval,
        )
    return _migration_task_service

@dataclass
class TaskInfrastructure:
    """
    What the web process needs to hand work to the workers and watch it progress.

    The web process runs no tasks. It puts task ids on the workers' queues and relays the
    progress frames the workers publish to the clients watching. It publishes a frame of
    its own only when it settles a task itself — a cancel of a task no worker has started.
    """

    migration_dispatcher: TaskDispatcher
    progress_bus: ProgressBus
    progress_publisher: ProgressPublisher

    async def shutdown(self) -> None:
        """Stop relaying progress, then close the queue. The Redis connection the bus and
        the publisher share belongs to the process and is closed by the app lifespan."""
        await self.progress_bus.stop()
        await self.migration_dispatcher.close()


async def init_task_infrastructure() -> TaskInfrastructure:
    """
    Connect the web process to the task queues and the progress channels. Called from the
    app lifespan, where Depends() is unavailable.
    """
    global _task_infrastructure
    settings = get_settings()
    redis = get_redis_service(settings)

    dispatcher = await TaskDispatcher.open_dispatcher(Queue.MIGRATION, redis, MigrationTaskModel)
    bus = ProgressBus(redis, watchdog_interval=settings.tasks.observe_watchdog_interval)
    await bus.start()

    _task_infrastructure = TaskInfrastructure(
        migration_dispatcher=dispatcher,
        progress_bus=bus,
        progress_publisher=ProgressPublisher(redis),
    )
    return _task_infrastructure


def _require_task_infrastructure() -> TaskInfrastructure:
    if _task_infrastructure is None:
        raise RuntimeError("Task infrastructure is not running; init_task_infrastructure() was not called")
    return _task_infrastructure


def get_migration_dispatcher() -> TaskDispatcher:
    return _require_task_infrastructure().migration_dispatcher


def get_progress_bus() -> ProgressBus:
    return _require_task_infrastructure().progress_bus


def get_progress_publisher() -> ProgressPublisher:
    return _require_task_infrastructure().progress_publisher


def get_migration_service(
    migration_task_service=Depends(get_migration_task_service),
    progress_publisher=Depends(get_progress_publisher),
) -> MigrationService:
    return MigrationService(migration_task_service, progress_publisher)

def get_video_stream_service(
    resource_handler_service = Depends(get_resource_handler_service),
    ffmpeg_service = Depends(get_ffmpeg_service)
) -> VideoStreamService | None:
    return VideoStreamService(
        resourceHandlerService=resource_handler_service,
        ffmpegService=ffmpeg_service
    )
VideoStreamServiceDep = Annotated[VideoStreamService, Depends(get_video_stream_service)]

async def get_context(
    connection: HTTPConnection,
    settings: Settings = Depends(get_settings),
    resource_handler_service: ResourceHandlerService = Depends(get_resource_handler_service),
    ffmpeg_service: FFmpegService = Depends(get_ffmpeg_service),
    thumbnail_service: ThumbnailService = Depends(get_thumbnail_service),
    tag_operation_service: TagOperationService = Depends(get_tag_operation_service),
    series_service: SeriesService = Depends(get_series_service),
    dir_metadata_service: DirMetadataService = Depends(get_dir_metadata_service),
    browse_file_service: BrowseFileService = Depends(get_browse_file_service),
    batch_operation_service: BatchOperationService = Depends(get_batch_operation_service),
    catalog_service: CatalogService = Depends(get_catalog_service),
    library_service: LibraryService = Depends(get_library_service),
    migration_task_service: MigrationTaskService = Depends(get_migration_task_service),
    migration_service: MigrationService = Depends(get_migration_service),
    migration_dispatcher: TaskDispatcher = Depends(get_migration_dispatcher),
    progress_bus: ProgressBus = Depends(get_progress_bus),
    progress_publisher: ProgressPublisher = Depends(get_progress_publisher),
    account_service: AccountService = Depends(get_account_service),
    session_store: SessionStore = Depends(get_session_store),
    request_auth: RequestAuth = Depends(get_request_auth),
):
    """
    Build the GraphQL context of one request: every service, keyed by ContextEnum.

    Each parameter but ``connection`` is one service, injected by FastAPI through its
    ``get_*`` provider; the providers decide which services are per process and which per
    request. ``connection`` is the HTTP request or WebSocket itself, whose Origin is checked.

    :return: ContextEnum key to service.
    :rtype: dict[ContextEnum, Any]
    :raises WebSocketException: A WebSocket handshake from a page of another site.
    """
    if connection.scope["type"] == "websocket" and not websocket_origin_allowed(
        connection.headers.get("origin"), connection.headers.get("host", "")
    ):
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION)
    return {
        ContextEnum.SETTINGS: settings,
        ContextEnum.RESOURCE_HANDLER_SERVICE: resource_handler_service,
        ContextEnum.FFMPEG_SERVICE: ffmpeg_service,
        ContextEnum.THUMBNAIL_SERVICE: thumbnail_service,
        ContextEnum.TAG_OPERATION_SERVICE: tag_operation_service,
        ContextEnum.SERIES_SERVICE: series_service,
        ContextEnum.DIR_METADATA_SERVICE: dir_metadata_service,
        ContextEnum.BROWSE_FILE_SERVICE: browse_file_service,
        ContextEnum.BATCH_OPERATION_SERVICE: batch_operation_service,
        ContextEnum.CATALOG_SERVICE: catalog_service,
        ContextEnum.LIBRARY_SERVICE: library_service,
        ContextEnum.MIGRATION_TASK_SERVICE: migration_task_service,
        ContextEnum.MIGRATION_SERVICE: migration_service,
        ContextEnum.MIGRATION_DISPATCHER: migration_dispatcher,
        ContextEnum.PROGRESS_BUS: progress_bus,
        ContextEnum.PROGRESS_PUBLISHER: progress_publisher,
        ContextEnum.ACCOUNT_SERVICE: account_service,
        ContextEnum.SESSION_STORE: session_store,
        ContextEnum.REQUEST_AUTH: request_auth,
    }

def get_context_value(info: strawberry.Info, key: ContextEnum):
    """
    Look up one service in a resolver's context.

    :param info: The resolver's strawberry info, carrying the context ``get_context`` built.
    :type info: strawberry.Info
    :param key: Which service to return.
    :type key: ContextEnum
    :return: The service registered under ``key``.
    """
    return info.context[key]