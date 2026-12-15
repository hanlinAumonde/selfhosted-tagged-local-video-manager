import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress

from bson import ObjectId
from taskiq import AsyncBroker, TaskiqEvents, TaskiqState

from src.config import Settings, init_settings
from src.db.setup_mongo import setup_mongo
from src.logger import get_logger, setup_logger
from src.constants.tasks import RUN_TASK

from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.catalog.services.series_service import SeriesService
from src.features.library.services.library_service import LibraryService
from src.features.migration.services.device_slots import DeviceSlots
from src.features.migration.services.migration_service import MigrationService
from src.features.migration.services.migration_window import MigrationWindow
from src.features.migration.services.migration_task_service import MigrationTaskService
from src.features.migration.models.migration_task_model import MigrationTaskModel

from src.platform.jobs.dispatch.queue_enum import Queue
from src.platform.jobs.dispatch.task_dispatcher import TaskDispatcher
from src.platform.jobs.progress.progress_publisher import ProgressPublisher
from src.platform.redis.redis_cache import RedisCache
from src.platform.redis.redis_service import RedisService
from src.platform.storage.resource_handler_service import ResourceHandlerService

logger = get_logger("worker")


class MigrationWorker:
    """
    Everything the migration worker process holds: the service that runs migrations, the
    publisher their frames go out through, and the dispatcher that keeps the queue whole.
    """

    def __init__(self, settings: Settings, broker: AsyncBroker, redis: RedisService):
        """
        :param settings: Application settings.
        :type settings: Settings
        :param broker: The migration queue's broker, used to re-send recovered tasks.
        :type broker: AsyncBroker
        :param redis: The worker's Redis connection, for progress frames and for the
            directory metadata it caches; closed by whoever built it.
        :type redis: RedisService
        """
        handler_service = ResourceHandlerService(settings=settings)
        self.copy_slots = DeviceSlots.from_settings(settings)
        self.service = MigrationTaskService(
            resource_handler_service=handler_service,
            dir_metadata_service=DirMetadataService(
                settings=settings,
                resource_handler_service=handler_service,
                cache=RedisCache(redis),
            ),
            series_service=SeriesService(),
            library_service=LibraryService(view_history_limit=settings.library.view_history_limit),
            progress_flush_interval=settings.tasks.progress_flush_interval,
            copy_slots=self.copy_slots,
        )
        self.dispatcher = TaskDispatcher(broker, MigrationTaskModel)
        self.publisher = ProgressPublisher(redis)
        self.migrations = MigrationService(self.service, self.publisher)
        self.window = MigrationWindow(settings.tasks.migration_window)
        self._reconcile_interval = settings.tasks.reconcile_interval
        self._reconciler: asyncio.Task | None = None

    async def run(self, task_id: str) -> None:
        """
        The job behind every message on the migration queue.

        A task only runs while its migration has a free place in the window; otherwise
        the delivery is dropped and the task stays PENDING until a sibling that ends sends
        it again. A migration of one file simply takes the one place it needs.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :rtype: None
        """
        task = await MigrationTaskModel.get(ObjectId(task_id))
        if task is None:
            logger.warning(f"Task {task_id} does not exist; dropping its delivery")
            return

        migration_id = str(task.migration_id)
        if not self.window.admit(migration_id, task_id):
            logger.info(f"Migration {migration_id} is at its window; leaving task {task_id} queued")
            return
        try:
            await self.publisher.relay(self.service.run_task(task_id), migration_id)
        finally:
            self.window.release(migration_id, task_id)
        await self._move_migration_on(migration_id)

    async def _move_migration_on(self, migration_id: str) -> None:
        # A failure here strands nothing: reconciliation re-sends PENDING tasks, and the
        # next task to end settles the migration again.
        try:
            for next_id in await self.migrations.next_to_dispatch(
                migration_id, held=self.window.held(migration_id), limit=self.window.free(migration_id)
            ):
                await self.dispatcher.submit(next_id)
            await self.migrations.settle(migration_id)
        except Exception as e:
            logger.warning(f"Could not move migration {migration_id} on: {e}")

    async def start(self) -> None:
        """
        Re-queue what the previous run of this worker left behind, then keep reconciling.

        :rtype: None
        """
        await self.dispatcher.recover(
            await self.service.plan_recovery()
        )
        self._reconciler = asyncio.create_task(
            self._reconcile_forever(), name="reconcile"
        )

    async def stop(self) -> None:
        """Stop the reconcile loop."""
        if self._reconciler is not None:
            self._reconciler.cancel()
            with suppress(asyncio.CancelledError):
                await self._reconciler
            self._reconciler = None

    async def _reconcile_forever(self) -> None:
        # Covers a Redis restart that loses messages while this worker keeps running; a
        # failed pass is retried on the next tick rather than ending the loop.
        while True:
            await asyncio.sleep(self._reconcile_interval)
            try:
                await self.dispatcher.reconcile(stale_after=self._reconcile_interval)
            except Exception as e:
                logger.warning(f"Reconciliation pass failed: {e}")


def create_broker() -> AsyncBroker:
    """
    Build the migration queue's broker with the worker wired onto it.

    A factory rather than a module-level broker, so importing this module does not load
    the configuration; the taskiq CLI calls it when given ``src.workers.worker_migration:create_broker``.

    :return: The broker the taskiq worker should listen on.
    :rtype: AsyncBroker
    """
    settings = init_settings()
    # Built here rather than at startup so the broker takes its names from it; it opens no
    # connection until first used.
    redis = RedisService(settings.redis)
    broker = TaskDispatcher.build_broker(Queue.MIGRATION, redis)

    async def run_task(task_id: str) -> None:
        await broker.state.migration_worker.run(task_id)

    broker.register_task(run_task, task_name=RUN_TASK)

    @broker.on_event(TaskiqEvents.WORKER_STARTUP)
    async def startup(state: TaskiqState) -> None:
        setup_logger(
            log_dir=settings.logging.log_dir,
            rotation=settings.logging.rotation,
            retention=settings.logging.retention,
        )
        asyncio.get_running_loop().set_default_executor(
            ThreadPoolExecutor(max_workers=settings.io_thread_pool_size, thread_name_prefix="storage-io")
        )
        await setup_mongo(settings.mongo)
        state.migration_worker = MigrationWorker(settings, broker, redis)
        await state.migration_worker.start()
        logger.info("Migration worker started")

    @broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
    async def shutdown(state: TaskiqState) -> None:
        await state.migration_worker.stop()
        await redis.aclose()
        logger.info("Migration worker stopped")

    return broker
