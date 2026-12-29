"""GraphQL-specific fixtures.

This conftest:
- Auto-marks every test under tests/graphql/ with the ``graphql`` marker.
- Provides ``execute_gql`` / ``subscribe_gql`` helpers that drive
  ``schema.execute`` / ``schema.subscribe`` directly (no HTTP layer).
- Provides spec'd Mock objects for every service that touches the filesystem
  (resource handler, ffmpeg, thumbnail, dir_metadata, browse_file,
  batch_operation).  Pure-DB services (TagOperationService, SeriesService)
  are kept real so the tests still exercise the business logic.
"""

from collections.abc import AsyncGenerator
from typing import Any, Callable
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

from src.config import Settings
from src.context import ContextEnum
from src.schema.strawberry_schema import schema as gql_schema
from src.features.browsing.services.batch_operation_service import BatchOperationService
from src.features.browsing.services.browse_file_service import BrowseFileService
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.platform.media.ffmpeg_service import FFmpegService
from src.features.migration.services.migration_service import MigrationService
from src.constants.tasks import MIGRATION_EXECUTOR_KEY
from src.features.migration.services.migration_task_service import MigrationTaskService
from src.platform.jobs.path_locks import PathLockRegistry
from src.platform.jobs.dispatch.task_dispatcher import TaskDispatcher
from src.platform.jobs.progress.progress_bus import ProgressBus
from src.platform.jobs.progress.progress_publisher import ProgressPublisher
from src.platform.storage.base_resource_handler import BaseResourceHandler
from src.platform.storage.resource_handler_service import ResourceHandlerService
from src.features.catalog.services.catalog_service import CatalogService
from src.features.catalog.services.series_service import SeriesService
from src.features.catalog.services.tag_operation_service import TagOperationService
from src.features.playback.services.thumbnail_service import ThumbnailService
from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.request_auth import RequestAuth
from src.features.accounts.services.session_store import SessionStore
from src.features.accounts.models.user_model import Role
from src.features.library.services.library_service import LibraryService
from src.platform.redis.redis_service import RedisService
from starlette.responses import Response


# -----------------------------------------------------------------------
# ----------------------- Auto-apply graphql mark ------------------------
# -----------------------------------------------------------------------

def pytest_collection_modifyitems(config, items):
    for item in items:
        if "tests/graphql" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.graphql)


# -----------------------------------------------------------------------
# ---------------------------- Schema fixture ----------------------------
# -----------------------------------------------------------------------

@pytest.fixture
def schema():
    return gql_schema


# -----------------------------------------------------------------------
# ----------------------- Filesystem-touching mocks ----------------------
# -----------------------------------------------------------------------

@pytest.fixture
def mock_handler() -> MagicMock:
    """A mock BaseResourceHandler with reasonable defaults for path conversion."""

    # Spec'd so every IO method is an AsyncMock, as the real coroutine it stands for.
    handler = MagicMock(spec=BaseResourceHandler, name="ResourceHandler")
    # Identity-ish path conversions are good enough for resolvers that just
    # round-trip the string.  Tests that care about specific values can
    # override these.
    handler.convert_to_DB_format_path.side_effect = lambda p: p
    handler.convert_to_FS_format_path.side_effect = lambda p: p
    handler.get_path_standard_format.side_effect = lambda p: p
    handler.dirname.side_effect = lambda p: p.rsplit("/", 1)[0] if "/" in p else ""
    handler.is_video_file.return_value = True
    handler.get_filename_without_extension.side_effect = (
        lambda name: name.rsplit(".", 1)[0]
    )
    handler.resolve_path.side_effect = lambda category, pseudo_name, sub_path: (
        category if pseudo_name is None else (
            f"{category}/{pseudo_name}" if not sub_path
            else f"{category}/{pseudo_name}{sub_path}"
        )
    )
    handler.list_directory.return_value = []
    return handler


@pytest.fixture
def mock_resource_handler_service(mock_handler, test_settings: Settings) -> MagicMock:
    svc = MagicMock(spec=ResourceHandlerService, name="ResourceHandlerService")
    svc.get_handler.return_value = mock_handler
    svc.get_all_categories.return_value = test_settings.get_valid_categories()
    svc.get_pseudo_names.side_effect = lambda cat: list(
        test_settings.resource_paths.get(cat, {}).keys()
    )
    return svc


@pytest.fixture
def mock_ffmpeg_service() -> MagicMock:
    svc = MagicMock(spec=FFmpegService, name="FFmpegService")
    svc.get_video_duration = AsyncMock(return_value=120.0)
    return svc


@pytest.fixture
def mock_thumbnail_service() -> MagicMock:
    return MagicMock(spec=ThumbnailService, name="ThumbnailService")


@pytest.fixture
def mock_dir_metadata_service() -> MagicMock:
    svc = MagicMock(spec=DirMetadataService, name="DirMetadataService")
    svc.calculate_directory_metadata = AsyncMock(return_value=(0.0, 0.0))
    svc.update_directory_metadata_forward = AsyncMock(return_value=None)
    svc.batch_update_metadata_forward = AsyncMock(return_value=None)
    svc.get_metadata = AsyncMock(return_value=None)
    svc.set_metadata = AsyncMock(return_value=None)
    svc.bulk_set_metadata = AsyncMock(return_value=None)
    return svc


@pytest.fixture
def mock_browse_file_service() -> MagicMock:
    svc = MagicMock(spec=BrowseFileService, name="BrowseFileService")
    svc.get_node_list_in_directory = AsyncMock(return_value=[])
    svc.get_all_video_entries_in_directory = AsyncMock(return_value=[])
    svc.search_videos_in_directory = AsyncMock(return_value=[])
    svc.list_subdirectories = AsyncMock(return_value=[])
    svc.create_directory = AsyncMock(return_value="Test-category/Test-resource/new_folder")
    return svc


@pytest.fixture
def mock_batch_operation_service() -> MagicMock:
    """A MagicMock(spec=...) of BatchOperationService.

    By default, ``batch_update`` / ``batch_delete`` return empty async
    generators.  Tests can swap in their own generators to drive specific
    progress flows.  ``constructBatchOperationStatus`` is left as the real
    implementation since it's pure construction.
    """
    real = BatchOperationService.__new__(BatchOperationService)

    svc = MagicMock(spec=BatchOperationService, name="BatchOperationService")

    async def _empty(*_a, **_kw):
        if False:
            yield
    svc.batch_update.side_effect = _empty
    svc.batch_delete.side_effect = _empty
    svc.constructBatchOperationStatus = real.constructBatchOperationStatus
    return svc


@pytest.fixture
def mock_migration_task_service() -> MagicMock:
    svc = MagicMock(spec=MigrationTaskService, name="MigrationTaskService")
    # list_tasks is a plain query over the tasks collection and holds no service state,
    # so the real implementation is bound on: these tests assert against real documents.
    svc.list_tasks = MigrationTaskService.list_tasks.__get__(svc, MigrationTaskService)
    svc.is_file_locked = AsyncMock(return_value=False)
    svc.build_snapshot = AsyncMock(return_value=None)
    return svc


@pytest.fixture
def mock_migration_service() -> MagicMock:
    return MagicMock(spec=MigrationService, name="MigrationService")


@pytest.fixture
def mock_migration_dispatcher() -> MagicMock:
    """Accepts submissions; the queue and the worker behind it are out of scope here."""
    dispatcher = MagicMock(spec=TaskDispatcher, name="TaskDispatcher")
    dispatcher.submit = AsyncMock(return_value=None)
    return dispatcher


@pytest.fixture
def mock_progress_publisher() -> MagicMock:
    publisher = MagicMock(spec=ProgressPublisher, name="ProgressPublisher")
    publisher.publish = AsyncMock(return_value=None)
    return publisher


@pytest.fixture
def mock_progress_bus() -> MagicMock:
    """By default observes nothing, as for a task whose stream has already ended."""
    bus = MagicMock(spec=ProgressBus, name="ProgressBus")

    async def _empty(*_a, **_kw):
        if False:
            yield
    bus.observe.side_effect = _empty
    return bus


# -----------------------------------------------------------------------
# ----------------------- Real (DB-backed) services ----------------------
# -----------------------------------------------------------------------

@pytest.fixture
def real_tag_operation_service(test_settings: Settings) -> TagOperationService:
    return TagOperationService(settings=test_settings)


@pytest.fixture
def real_series_service() -> SeriesService:
    return SeriesService()


@pytest.fixture
def real_library_service(test_settings: Settings) -> LibraryService:
    return LibraryService(view_history_limit=test_settings.library.view_history_limit)


@pytest.fixture
def real_path_lock_registry(
    mock_dir_metadata_service: MagicMock,
    mock_resource_handler_service: MagicMock,
) -> PathLockRegistry:
    """The registry as the composition root builds it: migration registered as a provider,
    so lock state still comes from real task documents."""
    registry = PathLockRegistry()
    registry.register(
        MIGRATION_EXECUTOR_KEY,
        MigrationTaskService(
            resource_handler_service=mock_resource_handler_service,
            dir_metadata_service=mock_dir_metadata_service,
            series_service=SeriesService(),
            library_service=LibraryService(view_history_limit=1000),
            progress_flush_interval=1.0,
        ),
    )
    return registry


@pytest.fixture
def real_catalog_service(
    test_settings: Settings,
    real_tag_operation_service: TagOperationService,
    mock_dir_metadata_service: MagicMock,
    mock_resource_handler_service: MagicMock,
    mock_ffmpeg_service: MagicMock,
    real_path_lock_registry: PathLockRegistry,
    real_library_service: LibraryService,
) -> CatalogService:
    return CatalogService(
        settings=test_settings,
        tag_operation_service=real_tag_operation_service,
        dir_metadata_service=mock_dir_metadata_service,
        resource_handler_service=mock_resource_handler_service,
        ffmpeg_service=mock_ffmpeg_service,
        path_locks=real_path_lock_registry,
        series_service=SeriesService(),
        library_service=real_library_service,
    )


# -----------------------------------------------------------------------
# ------------------------------ Identity -------------------------------
# -----------------------------------------------------------------------

#: The user id behind the default admin session; no user document backs it, because
#: authorising a request reads only the session.
DEFAULT_ADMIN_ID = "a0a0a0a0a0a0a0a0a0a0a0a0"


@pytest.fixture
def account_service(init_db, test_settings: Settings) -> AccountService:
    return AccountService(validation=test_settings.validation)


@pytest.fixture
def session_store(redis_service: RedisService, test_settings: Settings) -> SessionStore:
    return SessionStore(redis_service, test_settings.auth)


@pytest.fixture
def http_response() -> Response:
    """The sub-response strawberry merges into the HTTP reply: where Set-Cookie lands."""
    return Response()


@pytest.fixture
def request_auth_for(session_store: SessionStore, test_settings: Settings, http_response: Response) -> Callable:
    """Build the RequestAuth of a request: anonymous, or carrying a session's token.

    Usage::

        graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)
        graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)
    """
    def _for(token: str | None) -> RequestAuth:
        return RequestAuth(session_store, test_settings.auth, token, http_response, reuse_answer=True)
    return _for


@pytest_asyncio.fixture
async def admin_auth(session_store: SessionStore, request_auth_for: Callable) -> RequestAuth:
    token = await session_store.create(DEFAULT_ADMIN_ID, Role.ADMIN, remember=False)
    return request_auth_for(token)


# -----------------------------------------------------------------------
# --------------------------- Context fixture ---------------------------
# -----------------------------------------------------------------------

@pytest.fixture
def graphql_context(
    test_settings: Settings,
    real_tag_operation_service: TagOperationService,
    real_series_service: SeriesService,
    real_catalog_service: CatalogService,
    real_library_service: LibraryService,
    mock_resource_handler_service: MagicMock,
    mock_ffmpeg_service: MagicMock,
    mock_thumbnail_service: MagicMock,
    mock_dir_metadata_service: MagicMock,
    mock_browse_file_service: MagicMock,
    mock_batch_operation_service: MagicMock,
    mock_migration_task_service: MagicMock,
    mock_migration_service: MagicMock,
    mock_migration_dispatcher: MagicMock,
    mock_progress_bus: MagicMock,
    mock_progress_publisher: MagicMock,
    account_service: AccountService,
    session_store: SessionStore,
    admin_auth: RequestAuth,
    http_response: Response,
) -> dict[ContextEnum, Any]:
    """Context dict matching ``src.context.get_context``'s return shape. Requests are an
    admin's unless a test swaps ``ContextEnum.REQUEST_AUTH``."""
    context = {
        ContextEnum.SETTINGS: test_settings,
        ContextEnum.RESOURCE_HANDLER_SERVICE: mock_resource_handler_service,
        ContextEnum.FFMPEG_SERVICE: mock_ffmpeg_service,
        ContextEnum.THUMBNAIL_SERVICE: mock_thumbnail_service,
        ContextEnum.TAG_OPERATION_SERVICE: real_tag_operation_service,
        ContextEnum.SERIES_SERVICE: real_series_service,
        ContextEnum.DIR_METADATA_SERVICE: mock_dir_metadata_service,
        ContextEnum.BROWSE_FILE_SERVICE: mock_browse_file_service,
        ContextEnum.BATCH_OPERATION_SERVICE: mock_batch_operation_service,
        ContextEnum.CATALOG_SERVICE: real_catalog_service,
        ContextEnum.LIBRARY_SERVICE: real_library_service,
        ContextEnum.MIGRATION_TASK_SERVICE: mock_migration_task_service,
        ContextEnum.MIGRATION_SERVICE: mock_migration_service,
        ContextEnum.MIGRATION_DISPATCHER: mock_migration_dispatcher,
        ContextEnum.PROGRESS_BUS: mock_progress_bus,
        ContextEnum.PROGRESS_PUBLISHER: mock_progress_publisher,
        ContextEnum.ACCOUNT_SERVICE: account_service,
        ContextEnum.SESSION_STORE: session_store,
        ContextEnum.REQUEST_AUTH: admin_auth,
        "response": http_response,
    }
    missing = set(ContextEnum) - context.keys()
    assert not missing, f"graphql_context is missing {sorted(k.name for k in missing)}"
    return context


# -----------------------------------------------------------------------
# --------------------------- Execute helpers ---------------------------
# -----------------------------------------------------------------------

@pytest_asyncio.fixture
def execute_gql(graphql_context, schema) -> Callable:
    """Run a GraphQL document via ``schema.execute`` against the test context.

    Usage::

        result = await execute_gql(QUERY, {"input": {...}})
        assert result.errors is None
        assert result.data["getVideoById"]["id"] == "..."
    """

    async def _execute(query: str, variables: dict | None = None):
        return await schema.execute(
            query,
            variable_values=variables,
            context_value=graphql_context,
        )

    return _execute


@pytest_asyncio.fixture
def subscribe_gql(graphql_context, schema) -> Callable:
    """Run a GraphQL subscription and collect every yielded payload.

    Returns a list of ExecutionResult-like objects (one per event).
    """

    async def _subscribe(query: str, variables: dict | None = None) -> list:
        events: list = []
        result = await schema.subscribe(
            query,
            variable_values=variables,
            context_value=graphql_context,
        )
        # On validation errors, schema.subscribe returns a single
        # ExecutionResult, not an async iterator.
        if isinstance(result, AsyncGenerator) or hasattr(result, "__aiter__"):
            async for event in result:
                events.append(event)
        else:
            events.append(result)
        return events

    return _subscribe
