from dataclasses import dataclass

from beanie import PydanticObjectId
from beanie.operators import NotIn
from bson import ObjectId
from bson.errors import InvalidId

from src.errors import InputValidationError
from src.features.migration.migration_task_service import MigrationPreflightResult, MigrationTaskService
from src.features.migration.migration_task_model import MigrationTaskModel
from src.logger import get_logger
from src.platform.jobs.progress_bus import ProgressPublisher
from src.platform.jobs.state_machine import TaskStateMachine
from src.platform.jobs.task_model import TaskStatus
from src.platform.storage.absolute_path import AbsolutePath

logger = get_logger("migration_service")

_TERMINAL = [s.value for s in TaskStateMachine.TERMINAL_STATUSES]

@dataclass
class MigrationPreflightReport:
    valid: bool
    #: One per source, in the order given.
    items: list[MigrationPreflightResult]
    #: Bytes the migration would add to the target; files that will not move are left out.
    total_size: int
    space_available: int | None
    space_sufficient: bool | None


@dataclass(frozen=True)
class SkippedSource:
    source_path: str
    reason: str


@dataclass
class MigrationCreation:
    #: The id the tasks share; None when no file could be added.
    migration_id: str | None
    tasks: list[MigrationTaskModel]
    skipped: list[SkippedSource]


@dataclass(frozen=True)
class MigrationSummary:
    migration_id: str
    total: int
    active: int
    completed: int
    failed: int
    cancelled: int

    @property
    def settled(self) -> bool:
        """Whether no task of the migration is still waiting or running."""
        return self.active == 0


class MigrationWindow:
    """
    Which tasks of each migration this worker holds — waiting for a copy slot or running.

    In memory because exactly one worker process drains the migration queue: what it holds
    is all that is held anywhere.
    """

    def __init__(self, size: int):
        self._size = size
        self._held: dict[str, set[str]] = {}

    def admit(self, migration_id: str, task_id: str) -> bool:
        """
        Take a place for a task, if the migration has one free.

        :param migration_id: The task's migration.
        :type migration_id: str
        :param task_id: The task being delivered.
        :type task_id: str
        :return: True if the caller now holds the place and must ``release`` it. False if
            the migration is full, or this task is already held — a redelivery, which must
            neither run twice nor free the place its first delivery holds.
        :rtype: bool
        """
        held = self._held.setdefault(migration_id, set())
        if task_id in held or len(held) >= self._size:
            return False
        held.add(task_id)
        return True

    def release(self, migration_id: str, task_id: str) -> None:
        """
        Give back the place a task took with ``admit``. Releasing a task that holds no
        place is a no-op.

        :param migration_id: The task's migration.
        :type migration_id: str
        :param task_id: The task that finished or gave up its place.
        :type task_id: str
        """
        held = self._held.get(migration_id)
        if held is None:
            return
        held.discard(task_id)
        if not held:
            del self._held[migration_id]

    def held(self, migration_id: str) -> set[str]:
        """
        The tasks of a migration holding a place right now.

        :param migration_id: The migration to look at.
        :type migration_id: str
        :return: A copy, so the caller may keep it across later admits and releases.
        :rtype: set[str]
        """
        return set(self._held.get(migration_id, ()))

    def free(self, migration_id: str) -> int:
        """
        How many more tasks of a migration could be admitted now.

        :param migration_id: The migration to look at.
        :type migration_id: str
        :rtype: int
        """
        return self._size - len(self._held.get(migration_id, ()))


def _object_id(migration_id: str) -> ObjectId | None:
    try:
        return ObjectId(migration_id)
    except (InvalidId, TypeError):
        return None


class MigrationService:
    """
    Creates, inspects and steers migrations; each task is run by ``MigrationTaskService``.

    A migration is only an id its tasks share. Nothing else about it is stored: it exists
    while a task carries its id, which is always, since tasks are never deleted and a
    migration with no task is never handed out.
    """

    def __init__(self, migration_task_service: MigrationTaskService, publisher: ProgressPublisher):
        """
        :param migration_task_service: Runs, cancels and retries each task.
        :type migration_task_service: MigrationTaskService
        :param publisher: Where a migration's end, and the frames of tasks settled outside
            any worker, are announced.
        :type publisher: ProgressPublisher
        """
        self._tasks = migration_task_service
        self._publisher = publisher

    async def preflight(
        self, sources: list[AbsolutePath], target_dir: AbsolutePath
    ) -> MigrationPreflightReport:
        """
        Check every file as a single migration would, then check that they fit together.

        :param sources: The video files to move.
        :type sources: list[AbsolutePath]
        :param target_dir: The directory to move them into.
        :type target_dir: AbsolutePath
        :return: Each file's findings plus the migration-wide space check. ``valid`` only
            when every file is valid and the target is not known to be too small.
        :rtype: MigrationPreflightReport
        """
        items = [await self._tasks.preflight(source, target_dir) for source in sources]
        total_size = sum(
            item.source_file_size
            for item in items
            if not item.same_location and not item.already_migrating
        )
        space_available = await target_dir.handler.get_available_space(target_dir.FS_format_path())
        space_sufficient = None if space_available is None else space_available >= total_size
        return MigrationPreflightReport(
            valid=all(item.valid for item in items) and space_sufficient is not False,
            items=items,
            total_size=total_size,
            space_available=space_available,
            space_sufficient=space_sufficient,
        )

    async def create(
        self,
        sources: list[AbsolutePath],
        target_dir: AbsolutePath,
        conflict_strategy: str | None,
    ) -> MigrationCreation:
        """
        Store one PENDING task per file that can be migrated, all under a new migration id.

        A file that cannot — already migrating, gone, or in conflict under ``"skip"`` —
        is reported and left out rather than failing the others. Nothing is dispatched.

        :param sources: The video files to move.
        :type sources: list[AbsolutePath]
        :param target_dir: The directory to move them into.
        :type target_dir: AbsolutePath
        :param conflict_strategy: Applied to every file whose name is taken at the target.
        :type conflict_strategy: str | None
        :return: The migration id, its tasks, and the files left out with the reason.
        :rtype: MigrationCreation
        """
        migration_id = PydanticObjectId()
        tasks: list[MigrationTaskModel] = []
        skipped: list[SkippedSource] = []
        for source in sources:
            try:
                tasks.append(await self._tasks.create_task(
                    source, target_dir, conflict_strategy, migration_id=migration_id
                ))
            except InputValidationError as e:
                skipped.append(SkippedSource(source_path=source.DB_format_path(), reason=e.issue))

        if not tasks:
            return MigrationCreation(migration_id=None, tasks=[], skipped=skipped)
        logger.info(f"Migration created: {migration_id} | {len(tasks)} file(s), {len(skipped)} skipped")
        return MigrationCreation(migration_id=str(migration_id), tasks=tasks, skipped=skipped)

    async def summarize(self, migration_id: str) -> MigrationSummary | None:
        """
        Count a migration's tasks by outcome.

        :param migration_id: String form of the migration's ObjectId.
        :type migration_id: str
        :return: The counts, or None if no task carries this id.
        :rtype: MigrationSummary | None
        """
        oid = _object_id(migration_id)
        if oid is None:
            return None
        rows = await MigrationTaskModel.find(MigrationTaskModel.migration_id == oid).aggregate(
            [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
        ).to_list()
        by_status = {row["_id"]: row["count"] for row in rows}
        total = sum(by_status.values())
        if total == 0:
            return None
        completed = by_status.get(TaskStatus.COMPLETED.value, 0)
        failed = by_status.get(TaskStatus.FAILED.value, 0)
        cancelled = by_status.get(TaskStatus.CANCELLED.value, 0)
        return MigrationSummary(
            migration_id=migration_id,
            total=total,
            active=total - completed - failed - cancelled,
            completed=completed,
            failed=failed,
            cancelled=cancelled,
        )

    async def cancel(self, migration_id: str) -> list[str]:
        """
        Cancel every unfinished task the way a single cancel would.

        A task past its copy can no longer be cancelled and is left to finish; that does
        not stop the others. Tasks settled here never reach a worker, so their final
        frames are published here, and the migration is settled in case nothing is left
        running to do it.

        :param migration_id: String form of the migration's ObjectId.
        :type migration_id: str
        :return: Ids of the tasks settled as CANCELLED right here. Running tasks are only
            flagged.
        :rtype: list[str]
        :raises InputValidationError: If there is no such migration.
        """
        oid = await self._require(migration_id)
        unfinished = await MigrationTaskModel.find(
            MigrationTaskModel.migration_id == oid, NotIn(MigrationTaskModel.status, _TERMINAL)
        ).to_list()

        settled: list[str] = []
        for pending in unfinished:
            try:
                task = await self._tasks.cancel_task(str(pending.id))
            except InputValidationError as e:
                logger.info(f"Migration {migration_id}: task {pending.id} left to finish: {e.issue}")
                continue
            if task.status == TaskStatus.CANCELLED:
                settled.append(str(task.id))
                await self._announce_task(str(task.id), migration_id)
        if settled:
            await self.settle(migration_id)
        return settled

    async def cancel_task(self, task_id: str) -> MigrationTaskModel:
        """
        Cancel one task of a migration.

        A queued task is settled here and never reaches a worker, so its final frame is
        published here, and its migration settled: it may have been the last task left.
        A running task is only flagged; its worker announces how it ends.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :return: The task as it stands right after the request.
        :rtype: MigrationTaskModel
        :raises InputValidationError: If the task does not exist or can no longer be
            cancelled.
        """
        task = await self._tasks.cancel_task(task_id)
        if task.status == TaskStatus.CANCELLED:
            migration_id = str(task.migration_id)
            await self._announce_task(task_id, migration_id)
            await self.settle(migration_id)
        return task

    async def _announce_task(self, task_id: str, migration_id: str) -> None:
        frame = await self._tasks.build_snapshot(task_id)
        if frame is not None:
            await self._publisher.publish(frame, migration_id)

    async def retry(self, migration_id: str) -> list[str]:
        """
        Requeue every FAILED task, each from where it failed.

        :param migration_id: String form of the migration's ObjectId.
        :type migration_id: str
        :return: Ids of the requeued tasks, for the caller to dispatch.
        :rtype: list[str]
        :raises InputValidationError: If there is no such migration.
        """
        oid = await self._require(migration_id)
        failed = await MigrationTaskModel.find(
            MigrationTaskModel.migration_id == oid, MigrationTaskModel.status == TaskStatus.FAILED
        ).to_list()
        for task in failed:
            await self._tasks.prepare_retry(str(task.id))
        return [str(task.id) for task in failed]

    async def next_to_dispatch(self, migration_id: str, held: set[str], limit: int) -> list[str]:
        """
        The oldest PENDING tasks not already held, to fill the migration's free places.

        :param migration_id: String form of the migration's ObjectId.
        :type migration_id: str
        :param held: Ids of the tasks the worker holds.
        :type held: set[str]
        :param limit: How many places are free.
        :type limit: int
        :return: Up to ``limit`` task ids, oldest first.
        :rtype: list[str]
        """
        if limit <= 0:
            return []
        oid = _object_id(migration_id)
        tasks = await MigrationTaskModel.find(
            MigrationTaskModel.migration_id == oid,
            MigrationTaskModel.status == TaskStatus.PENDING,
            NotIn(MigrationTaskModel.id, [PydanticObjectId(i) for i in held]),
        ).sort("_id").limit(limit).to_list()
        return [str(task.id) for task in tasks]

    async def settle(self, migration_id: str) -> None:
        """
        Once no task is active, refresh each directory the migration moved files between,
        then announce the migration's end.

        Tasks leave the refresh to their migration so N files out of one directory
        recompute it once rather than N times. The end is announced only after it, so an
        observer that reloads a directory on the end sees it fresh. Running it again after
        it has run only repeats a refresh and an announcement observers have already
        acted on.

        :param migration_id: String form of the migration's ObjectId.
        :type migration_id: str
        :rtype: None
        """
        summary = await self.summarize(migration_id)
        if summary is None or not summary.settled:
            return
        moved = await MigrationTaskModel.find(
            MigrationTaskModel.migration_id == ObjectId(migration_id),
            MigrationTaskModel.status == TaskStatus.COMPLETED,
        ).to_list()
        await self._tasks.refresh_directory_metadata(moved)
        await self._publisher.publish_group_end(migration_id)

    @staticmethod
    async def _require(migration_id: str) -> ObjectId:
        oid = _object_id(migration_id)
        if oid is None or await MigrationTaskModel.find_one(MigrationTaskModel.migration_id == oid) is None:
            raise InputValidationError(field="migration_id", issue="migration does not exist")
        return oid
