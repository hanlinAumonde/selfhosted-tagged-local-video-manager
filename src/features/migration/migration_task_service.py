from collections.abc import Iterable
from dataclasses import dataclass
import time

import pymongo
from beanie.operators import In, Set
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from typing import AsyncGenerator

from src.features.migration.migration_state_machine import MigrationStateMachine
from src.platform.jobs.progress import ProgressFrame
from src.platform.jobs.state_machine import TaskStateMachine
from src.features.browsing.dir_metadata_service import DirMetadataService
from src.features.migration.device_slots import DeviceSlots
from src.platform.storage.resource_handler_service import ResourceHandlerService
from src.features.migration.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from src.features.catalog.series_service import SeriesService
from src.features.library.library_service import LibraryService
from src.errors import InputValidationError
from src.logger import get_logger
from src.platform.storage.absolute_path import AbsolutePath
from src.platform.storage.base_resource_handler import BaseResourceHandler

logger = get_logger("migration_task_service")

_ACTIVE_STATUSES = [s.value for s in TaskStatus if s not in TaskStateMachine.TERMINAL_STATUSES]

@dataclass
class MigrationPreflightResult:
    valid: bool
    source_file_size: int
    conflict_exists: bool
    space_available: int | None
    space_sufficient: bool | None
    already_migrating: bool
    same_location: bool
    error_message: str | None = None

class MigrationTaskService:

    @dataclass(frozen=True)
    class _Destination:
        """Where a source file would land in a target directory, before any conflict handling."""

        file_size: int
        file_name: str
        target_fs_path: str
        target_db_path: str

    def __init__(
        self,
        resource_handler_service: ResourceHandlerService,
        dir_metadata_service: DirMetadataService,
        series_service: SeriesService,
        library_service: LibraryService,
        progress_flush_interval: float,
        copy_slots: DeviceSlots | None = None,
    ):
        self.resourceHandlerService = resource_handler_service
        self.dirMetadataService = dir_metadata_service
        self._stateMachine = MigrationStateMachine(
            progress_flush_interval=progress_flush_interval, 
            resource_handler_service=resource_handler_service, 
            series_service=series_service,
            library_service=library_service,
            copy_slots=copy_slots
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def preflight(
        self,
        source_path: AbsolutePath,
        target_dir_path: AbsolutePath,
    ) -> MigrationPreflightResult:
        """
        Check whether a file could be migrated, without changing anything.

        Runs five checks — source exists, target space, name conflict, an already-active
        task, and source-equals-target. A missing source short-circuits the rest, since
        every remaining check would be meaningless.

        :param source_path: The video file to move.
        :type source_path: AbsolutePath
        :param target_dir_path: The directory to move it into.
        :type target_dir_path: AbsolutePath
        :return: The findings, with ``valid`` summarising whether creation may proceed.
        :rtype: MigrationPreflightResult
        """
        destination = await self._locate(source_path, target_dir_path)
        if destination is None:
            return MigrationPreflightResult(
                valid=False,
                source_file_size=0,
                conflict_exists=False,
                space_available=None,
                space_sufficient=None,
                already_migrating=False,
                same_location=False,
                error_message="source file does not exist",
            )

        target_handler = target_dir_path.handler
        source_db = source_path.DB_format_path()
        same_location = source_db == destination.target_db_path
        conflict_exists = (
            not same_location and await target_handler.stat(destination.target_fs_path) is not None
        )
        already_migrating = await self._is_actively_migrating(source_db)
        space_available = await target_handler.get_available_space(target_dir_path.FS_format_path())
        space_sufficient = None if space_available is None else space_available >= destination.file_size

        errors = [
            message
            for failed, message in (
                (same_location, "source path and target path are the same"),
                (already_migrating, "the file already has an active migration task"),
                (space_sufficient is False, "insufficient space available at the target location"),
            )
            if failed
        ]
        return MigrationPreflightResult(
            valid=not errors,
            source_file_size=destination.file_size,
            conflict_exists=conflict_exists,
            space_available=space_available,
            space_sufficient=space_sufficient,
            already_migrating=already_migrating,
            same_location=same_location,
            error_message=";".join(errors) or None,
        )

    async def create_task(
        self,
        source_path: AbsolutePath,
        target_dir_path: AbsolutePath,
        conflict_strategy: str | None,
        migration_id: ObjectId,
    ) -> MigrationTaskModel:
        """
        Persist a PENDING migration task, resolving any name conflict up front.

        Only creates the record — dispatch it to the migration queue to actually run it. The
        conflict strategy is applied here rather than at execution time so the final
        target path is fixed and visible before any bytes move.

        Duplicate prevention is enforced by a partial unique index covering only
        non-terminal statuses, so a file may be migrated again once an earlier task has
        settled.

        :param source_path: The video file to move.
        :type source_path: AbsolutePath
        :param target_dir_path: The directory to move it into.
        :type target_dir_path: AbsolutePath
        :param conflict_strategy: ``"overwrite"``, ``"rename"``, ``"skip"``, or None when
            the caller believes there is no conflict. Only consulted if the target name is
            actually taken.
        :type conflict_strategy: str | None
        :param migration_id: The migration this task is one file of.
        :type migration_id: ObjectId
        :return: The inserted task, in PENDING status.
        :rtype: MigrationTaskModel
        :raises InputValidationError: If the source is gone, the strategy is ``"skip"`` or
            missing while a conflict exists, or the file already has an active task.
        """
        destination = await self._locate(source_path, target_dir_path)
        if destination is None:
            raise InputValidationError(field="source_path", issue="source file does not exist")

        target_handler = target_dir_path.handler
        renamed_target_path: str | None = None
        if await target_handler.stat(destination.target_fs_path) is not None:
            if conflict_strategy == "rename":
                renamed_fs_path = await self._generate_unique_name(
                    target_handler, target_dir_path.FS_format_path(), destination.file_name
                )
                renamed_target_path = target_handler.convert_to_DB_format_path(renamed_fs_path)
            elif conflict_strategy == "skip":
                raise InputValidationError(field="conflict_strategy", issue="user chose to skip, task not created")
            elif conflict_strategy != "overwrite":
                raise InputValidationError(field="conflict_strategy", issue="target exists with same name but no conflict strategy specified")

        now = time.time()
        task = MigrationTaskModel(
            source_path=source_path.DB_format_path(),
            source_category=source_path.category,
            target_path=renamed_target_path or destination.target_db_path,
            target_category=target_dir_path.category,
            file_name=source_path.handler.get_filename_without_extension(destination.file_name),
            file_size=destination.file_size,
            status=TaskStatus.PENDING,
            conflict_strategy=conflict_strategy,
            renamed_target_path=renamed_target_path,
            migration_id=migration_id,
            created_at=now,
            updated_at=now,
        )

        try:
            await task.insert()
        except DuplicateKeyError:
            raise InputValidationError(
                field="source_path",
                issue="the file already has an active migration task, cannot create duplicate",
            )

        logger.info(f"Migration task created: {task.id} | {task.source_path} -> {task.target_path}")
        return task

    async def cancel_task(self, task_id: str) -> MigrationTaskModel:
        """
        Ask a task to stop.

        Runs in the web process, which shares no memory with the worker, so both outcomes
        are a single conditional write to the task document:

        * PENDING and due to start with the copy — settled as CANCELLED on the spot. The
          worker's claim then misses, so the task never starts, even if its message is
          already on the queue.
        * PENDING but resuming past the copy — refused like any later phase. Recovery or
          a retry requeued it with the first phase done, and nothing here could undo that.
        * PROCESSING — ``cancel_requested`` is raised. The worker reads it back on its next
          progress flush and unwinds the copy, cleaning up as it goes.

        The two writes are tried in that order, so a task the worker claims in between
        still ends up flagged.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :return: The task document. For a PROCESSING task the status still reads
            PROCESSING — cancellation completes asynchronously.
        :rtype: MigrationTaskModel
        :raises InputValidationError: If the task does not exist, or is past the copy.
        """
        oid = ObjectId(task_id)
        now = time.time()

        settled = await MigrationTaskModel.find_one(
            MigrationTaskModel.id == oid,
            MigrationTaskModel.status == TaskStatus.PENDING,
            In(MigrationTaskModel.resume_from, [None, TaskStatus.PROCESSING]),
        ).update(Set({
            MigrationTaskModel.status: TaskStatus.CANCELLED,
            MigrationTaskModel.updated_at: now,
            MigrationTaskModel.completed_at: now,
        }))
        if not settled.matched_count:
            flagged = await MigrationTaskModel.find_one(
                MigrationTaskModel.id == oid, MigrationTaskModel.status == TaskStatus.PROCESSING
            ).update(Set({MigrationTaskModel.cancel_requested: True}))
            if not flagged.matched_count:
                task = await MigrationTaskModel.get(oid)
                if task is None:
                    raise InputValidationError(field="task_id", issue="task does not exist")
                phase = task.resume_from if task.status == TaskStatus.PENDING else task.status
                raise InputValidationError(field="task_id", issue=f"current status does not allow cancellation: {phase}")

        return await MigrationTaskModel.get(oid)

    async def prepare_retry(self, task_id: str) -> MigrationTaskModel:
        """
        Prepare a task to be retried, or raise if it is not eligible.
        
        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :return: The task document, now in PENDING status and ready to be re-queued.
        :rtype: MigrationTaskModel
        :raises InputValidationError: If the task does not exist, or is not in a terminal status that allows retrying.
        """
        return await self._stateMachine.prepare_retry(task_id)

    async def plan_recovery(self) -> list[str]:
        """
        List the IDs of every task that needs to be re-queued after a worker restart.

        :return: The task IDs to re-queue.
        :rtype: list[str]
        """
        return await self._stateMachine.plan_recovery()

    async def build_snapshot(self, task_id: str) -> ProgressFrame | None:
        """
        The task's current state as a progress frame, or None if it does not exist.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :rtype: ProgressFrame | None
        """
        return await self._stateMachine.build_snapshot(task_id)

    async def run_task(self, task_id: str) -> AsyncGenerator[ProgressFrame, None]:
        """
        Run a migration task to completion, or until it is cancelled.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :rtype: AsyncGenerator[ProgressFrame, None]
        """
        async for frame in self._stateMachine.run_task(task_id):
            yield frame

    async def list_tasks(
        self,
        status_filter: list[str] | None,
        page: int,
        page_size: int,
        migration_id: str | None = None,
    ) -> tuple[list[MigrationTaskModel], int]:
        """
        Fetch a page of migration tasks, newest first.

        :param status_filter: Statuses to include, or None for all of them.
        :type status_filter: list[str] | None
        :param page: 1-based page number.
        :type page: int
        :param page_size: Rows per page.
        :type page_size: int
        :param migration_id: Only the tasks of this migration, or None for every task.
        :type migration_id: str | None
        :return: The page of tasks, and how many match the filter in total.
        :rtype: tuple[list[MigrationTaskModel], int]
        """
        query_filter: dict = {}
        if status_filter:
            query_filter["status"] = {"$in": status_filter}
        if migration_id:
            query_filter["migration_id"] = ObjectId(migration_id)

        total_count = await MigrationTaskModel.find(query_filter).count()
        tasks = (
            await MigrationTaskModel.find(query_filter)
                .sort([("created_at", pymongo.DESCENDING)])
                .skip((page - 1) * page_size)
                .limit(page_size)
                .to_list()
        )
        return tasks, total_count

    async def locked_paths(self, db_paths: Iterable[str]) -> set[str]:
        """
        Report which of the given paths this feature is holding.

        Implements ``PathLockProvider``, which is how readers such as the catalogue and the
        directory browser learn that a file is spoken for without importing this feature.

        :param db_paths: Paths in DB format. Empty or falsy entries are ignored.
        :type db_paths: Iterable[str]
        :return: The subset of the input held by a task that has not settled.
        :rtype: set[str]
        """
        wanted = {path for path in db_paths if path}
        if not wanted:
            return set()

        path_list = list(wanted)
        tasks = await MigrationTaskModel.find(
            {
                "status": {"$in": _ACTIVE_STATUSES},
                "$or": [
                    {"source_path": {"$in": path_list}},
                    {"target_path": {"$in": path_list}},
                    {"renamed_target_path": {"$in": path_list}},
                ],
            }
        ).to_list()

        # A matched task may reference paths outside the requested set, so intersect rather
        # than taking every path it mentions.
        return {
            path
            for task in tasks
            for path in (task.source_path, task.target_path, task.renamed_target_path)
            if path in wanted
        }

    async def is_file_locked(self, db_path: str) -> bool:
        """
        Check whether a path is tied up by a migration that has not settled.

        Matches the path as source, target or renamed target: a file on its way out and a
        file about to be overwritten both need protecting. Mutation resolvers call this to
        reject edits and deletes on files that are mid-migration.

        :param db_path: Path in DB format.
        :type db_path: str
        :return: True if any non-terminal task references this path.
        :rtype: bool
        """
        return db_path in await self.locked_paths([db_path])

    async def refresh_directory_metadata(self, tasks: Iterable[MigrationTaskModel]) -> None:
        """
        Recompute the aggregates of every directory these migrations moved a file out of
        or into, each directory once.

        Best effort: a failure is logged per directory, since the files have already moved.

        :param tasks: Migrations that have put their file at the target.
        :type tasks: Iterable[MigrationTaskModel]
        :rtype: None
        """
        directories: dict[tuple[str, str], None] = {}
        for task in tasks:
            directories[(task.source_category, task.source_path.rsplit("/", 1)[0])] = None
            directories[(task.target_category, task.final_target_path.rsplit("/", 1)[0])] = None

        for category, dir_db in directories:
            try:
                handler = self.resourceHandlerService.get_handler(category)
                directory = AbsolutePath.from_existing_path(dir_db, category, handler)
                await self.dirMetadataService.update_directory_metadata_forward(directory)
            except Exception as e:
                logger.warning(f"Directory metadata update failed for {dir_db}: {e}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _locate(
        self, source_path: AbsolutePath, target_dir_path: AbsolutePath
    ) -> _Destination | None:
        """Where the source would land under its own name; None if the source is gone."""
        source_fs_path = source_path.FS_format_path()
        source_info = await source_path.handler.stat(source_fs_path)
        if source_info is None:
            return None

        target_handler = target_dir_path.handler
        file_name = source_fs_path.rsplit("/", 1)[-1]
        target_fs_path = target_handler.join_path(target_dir_path.FS_format_path(), file_name)
        return self._Destination(
            file_size=int(source_info.size),
            file_name=file_name,
            target_fs_path=target_fs_path,
            target_db_path=target_handler.convert_to_DB_format_path(target_fs_path),
        )

    async def _is_actively_migrating(self, db_path: str) -> bool:
        # Narrower than ``is_file_locked``, which also covers targets: this one answers
        # "is this file already on its way out?".
        query = {"status": {"$in": _ACTIVE_STATUSES}, "source_path": db_path}
        return await MigrationTaskModel.find(query).count() > 0

    @staticmethod
    async def _generate_unique_name(handler: BaseResourceHandler, dir_fs: str, filename: str) -> str:
        """The first free ``name(n).ext`` in a directory, as a full FS-format path."""
        name_no_ext = handler.get_filename_without_extension(filename)
        ext = handler.get_file_extension(filename)
        suffix = f".{ext}" if ext else ""
        counter = 1
        while True:
            candidate = handler.join_path(dir_fs, f"{name_no_ext}({counter}){suffix}")
            if await handler.stat(candidate) is None:
                return candidate
            counter += 1