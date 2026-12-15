from typing import AsyncGenerator
import strawberry

from src.logger import get_logger
from src.context import ContextEnum, get_context_value
from src.errors import InputValidationError

from src.features.catalog.services.catalog_service import CatalogService
from src.features.migration.services import migration_service
from src.features.migration.services.migration_service import MigrationService
from src.features.migration.services.migration_task_service import MigrationTaskService

from src.schema.utils.validate_input import validate_input
from src.schema.types.migration_type import (
    CreateMigrationInput,
    CreateMigrationResult,
    MigrationActionInput,
    MigrationFilePreflight,
    MigrationPreflightInput,
    MigrationPreflightItem,
    MigrationPreflightResult,
    MigrationProgress,
    MigrationProgressStatus,
    MigrationSummary,
    MigrationTask,
    MigrationTaskActionInput,
    MigrationTaskListResult,
    MigrationTaskMutationResult,
    MigrationTaskQueryInput,
    SkippedMigrationSource,
)

from src.platform.jobs.dispatch.task_dispatcher import TaskDispatcher
from src.platform.jobs.progress.progress_bus import ProgressBus
from src.platform.storage.absolute_path import AbsolutePath
from src.platform.storage.resource_handler_service import ResourceHandlerService

logger = get_logger("migration_resolver")


async def resolve_migration_preflight(
    input: MigrationPreflightInput, info: strawberry.Info
) -> MigrationPreflightResult:
    """
    Resolve function to check whether a set of videos — one or many — could be migrated
    into one directory.

    :param input: The source video IDs and the target directory.
    :type input: MigrationPreflightInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Each video's findings, in the order given, plus the space check for all of them.
    :rtype: MigrationPreflightResult
    :raises InputValidationError: If the input fails validation or any video is missing.
    """
    validated = validate_input(input, logger, "MigrationPreflightInput")
    sources = [await resolve_source_path(video_id, info) for video_id in validated.source_video_ids]

    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    result = await migrations.preflight(sources, target_dir_of(validated, info))

    return MigrationPreflightResult(
        valid=result.valid,
        total_size=result.total_size,
        space_available=result.space_available,
        space_sufficient=result.space_sufficient,
        items=[
            MigrationPreflightItem(
                source_video_id=strawberry.ID(video_id),
                result=MigrationFilePreflight.from_service(item),
            )
            for video_id, item in zip(validated.source_video_ids, result.items)
        ],
    )


async def resolve_create_migration(
    input: CreateMigrationInput, info: strawberry.Info
) -> CreateMigrationResult:
    """
    Resolve function to create a migration of one or more videos and hand every task to
    the queue.

    All tasks are sent at once; the worker runs a few at a time and leaves the rest
    queued, so the web process does not need to track the window. A video that cannot be
    migrated is reported in ``skipped`` rather than as an error, even when it is the only one.

    :param input: The source video IDs, the target directory and the conflict strategy.
    :type input: CreateMigrationInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The migration id (null when nothing could be added), its tasks, and the
        videos left out with the reason.
    :rtype: CreateMigrationResult
    :raises InputValidationError: If the input fails validation or any video is missing.
    """
    validated = validate_input(input, logger, "CreateMigrationInput")
    sources = [await resolve_source_path(video_id, info) for video_id in validated.source_video_ids]
    video_id_by_path = {
        source.DB_format_path(): video_id
        for source, video_id in zip(sources, validated.source_video_ids)
    }

    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    creation = await migrations.create(
        sources, target_dir_of(validated, info), validated.conflict_strategy
    )

    dispatcher: TaskDispatcher = get_context_value(info, ContextEnum.MIGRATION_DISPATCHER)
    for task in creation.tasks:
        await dispatcher.submit(str(task.id))

    return CreateMigrationResult(
        migration_id=strawberry.ID(creation.migration_id) if creation.migration_id else None,
        tasks=[MigrationTask.from_model(task) for task in creation.tasks],
        skipped=[
            SkippedMigrationSource(
                source_video_id=strawberry.ID(video_id_by_path[skip.source_path]),
                reason=skip.reason,
            )
            for skip in creation.skipped
        ],
    )


async def resolve_cancel_migration(
    input: MigrationActionInput, info: strawberry.Info
) -> MigrationSummary:
    """
    Resolve function to cancel every unfinished task of a migration.

    :param input: The migration ID.
    :type input: MigrationActionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The migration's counts right after the request. Running tasks still count
        as active here; they stop on the worker shortly after.
    :rtype: MigrationSummary
    :raises InputValidationError: If the input fails validation or the migration does not
        exist.
    """
    validated = validate_input(input, logger, "MigrationActionInput")
    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    await migrations.cancel(validated.migration_id)
    return await summary_of(migrations, validated.migration_id)


async def resolve_retry_migration(
    input: MigrationActionInput, info: strawberry.Info
) -> MigrationSummary:
    """
    Resolve function to retry every failed task of a migration.

    :param input: The migration ID.
    :type input: MigrationActionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The migration's counts with the retried tasks back in the queue.
    :rtype: MigrationSummary
    :raises InputValidationError: If the input fails validation or the migration does not
        exist.
    """
    validated = validate_input(input, logger, "MigrationActionInput")
    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    dispatcher: TaskDispatcher = get_context_value(info, ContextEnum.MIGRATION_DISPATCHER)

    for task_id in await migrations.retry(validated.migration_id):
        await dispatcher.submit(task_id)

    return await summary_of(migrations, validated.migration_id)


async def resolve_cancel_migration_task(
    input: MigrationTaskActionInput, info: strawberry.Info
) -> MigrationTaskMutationResult:
    """
    Resolve function to cancel one task of a migration.

    :param input: Input containing the task ID.
    :type input: MigrationTaskActionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Success flag and the task as it stands right after the request.
    :rtype: MigrationTaskMutationResult
    :raises InputValidationError: If the input fails validation, the task does not exist,
        or it has already settled.
    """
    validated = validate_input(input, logger, "MigrationTaskActionInput")
    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    task = await migrations.cancel_task(validated.task_id)
    return MigrationTaskMutationResult(success=True, task=MigrationTask.from_model(task))


async def resolve_retry_migration_task(
    input: MigrationTaskActionInput, info: strawberry.Info
) -> MigrationTaskMutationResult:
    """
    Resolve function to put one failed task back in the worker queue.

    A mutation rather than a subscription: a reconnecting WebSocket client re-sends the
    subscriptions still in flight, which would retry the task a second time. Progress is
    followed afterwards through ``migrationProgress`` on the task's migration.

    :param input: Input containing the task ID.
    :type input: MigrationTaskActionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Success flag and the reset task, in PENDING status.
    :rtype: MigrationTaskMutationResult
    :raises InputValidationError: If the input fails validation, the task does not exist,
        or it is not in FAILED status.
    """
    validated = validate_input(input, logger, "MigrationTaskActionInput")

    tasks: MigrationTaskService = get_context_value(info, ContextEnum.MIGRATION_TASK_SERVICE)
    dispatcher: TaskDispatcher = get_context_value(info, ContextEnum.MIGRATION_DISPATCHER)

    # The resume point is stored on the task; the worker reads it when it claims the task.
    task = await tasks.prepare_retry(validated.task_id)
    await dispatcher.submit(validated.task_id)

    return MigrationTaskMutationResult(success=True, task=MigrationTask.from_model(task))


async def resolve_get_migration_tasks(
    input: MigrationTaskQueryInput, info: strawberry.Info
) -> MigrationTaskListResult:
    """
    Resolve function to list migration tasks, newest first.

    :param input: Input containing an optional status filter, an optional migration and
        pagination parameters.
    :type input: MigrationTaskQueryInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The matching page of tasks plus the total count for pagination.
    :rtype: MigrationTaskListResult
    :raises InputValidationError: If the input fails validation.
    """
    validated = validate_input(input, logger, "MigrationTaskQueryInput")

    tasks: MigrationTaskService = get_context_value(info, ContextEnum.MIGRATION_TASK_SERVICE)
    task_models, total_count = await tasks.list_tasks(
        status_filter=validated.status_filter,
        page=validated.page,
        page_size=validated.page_size,
        migration_id=validated.migration_id,
    )

    return MigrationTaskListResult(
        tasks=[MigrationTask.from_model(m) for m in task_models],
        total_count=total_count,
        page=validated.page,
        page_size=validated.page_size,
    )


async def resolve_migration_progress(
    input: MigrationActionInput, info: strawberry.Info
) -> AsyncGenerator[MigrationProgress, None]:
    """
    Resolve function to stream a migration's progress over WebSocket.

    A pure observer: opens with the migration's counts, relays every task's frames, and
    completes once the migration has ended and its directories have been refreshed.

    :param input: The migration ID.
    :type input: MigrationActionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :yield: Counts and task frames until the migration ends.
    :rtype: AsyncGenerator[MigrationProgress, None]
    :raises InputValidationError: If the input fails validation.
    """
    validated = validate_input(input, logger, "MigrationActionInput")
    migrations: MigrationService = get_context_value(info, ContextEnum.MIGRATION_SERVICE)
    bus: ProgressBus = get_context_value(info, ContextEnum.PROGRESS_BUS)

    def is_settled(summary: migration_service.MigrationSummary) -> bool:
        return summary.settled

    async for event in bus.observe(validated.migration_id, migrations.summarize, is_settled):
        yield MigrationProgress(
            summary=MigrationSummary.from_service(event.summary) if event.summary else None,
            task=MigrationProgressStatus.from_service(event.frame) if event.frame else None,
        )


async def resolve_source_path(video_id: str, info: strawberry.Info) -> AbsolutePath:
    """
    Look up a video by ID and wrap its stored path as an AbsolutePath.

    The migration API takes a video ID rather than a path, so the caller cannot point a
    migration at an arbitrary location — the source always comes from an existing record.

    :param video_id: The video's ObjectId, as a string.
    :type video_id: str
    :param info: Strawberry GraphQL info object, used to reach the resource handler service.
    :type info: strawberry.Info
    :return: The video's path, bound to the handler for its category.
    :rtype: AbsolutePath
    :raises InputValidationError: If the ID is malformed or matches no video.
    """
    catalog_service: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    video = await catalog_service.get_video(video_id)
    
    handler_service: ResourceHandlerService = get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE)
    handler = handler_service.get_handler(video.category)
    return AbsolutePath.from_existing_path(video.path, category=video.category, handler=handler)


def target_dir_of(validated, info: strawberry.Info) -> AbsolutePath:
    """
    Resolve the target directory a validated migration input names.

    :param validated: Any validated migration input with a ``target_dir_relative_path``.
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: AbsolutePath
    """
    return AbsolutePath.from_relative_path(
        parsedPath=validated.target_dir_relative_path.parsedPath,
        handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
        settings=get_context_value(info, ContextEnum.SETTINGS),
    )


async def summary_of(migrations: MigrationService, migration_id: str) -> MigrationSummary:
    """
    The published summary of a migration.

    :param migrations: The migration service to summarise with.
    :type migrations: MigrationService
    :param migration_id: The migration to summarise.
    :type migration_id: str
    :raises InputValidationError: If no such migration exists.
    :rtype: MigrationSummary
    """
    summary = await migrations.summarize(migration_id)
    if summary is None:
        raise InputValidationError(field="migration_id", issue="migration does not exist")
    return MigrationSummary.from_service(summary)
