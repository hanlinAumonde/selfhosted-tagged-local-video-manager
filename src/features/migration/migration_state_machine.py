import asyncio
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass

import time
from typing import AsyncGenerator

from bson import ObjectId

from src.errors import _MigrationCancelled, InputValidationError
from src.features.catalog.series_service import SeriesService
from src.features.catalog.video_model import VideoModel
from src.features.library.library_service import LibraryService
from src.features.migration.device_slots import DeviceSlots
from src.features.migration.migration_task_model import MigrationTaskModel
from src.logger import get_logger
from src.platform.jobs.progress import ProgressFrame
from src.platform.jobs.state_machine import TaskStateMachine
from src.platform.jobs.task_model import TaskStatus
from src.platform.storage.base_resource_handler import BaseResourceHandler
from src.platform.storage.resource_handler_service import ResourceHandlerService

logger = get_logger("migration_state_machine")

@dataclass(frozen=True)
class _Route:
    """The storages and FS-format paths one task's phases work on."""

    source: BaseResourceHandler
    target: BaseResourceHandler
    source_fs_path: str
    target_fs_path: str
    #: Where phase 1 writes: the target itself, or a staging file for an overwrite that
    #: the storage cannot do atomically.
    write_fs: str
    #: An overwrite whose finished write already is the replacement, so there is no
    #: partial copy of ours to discard.
    replaces_in_place: bool

    @property
    def same_storage(self) -> bool:
        # A path means nothing to another storage, so storage-side shortcuts (link, rename,
        # server-side copy) only apply within one handler: linking to an S3 key would
        # create a stray local file named after it.
        return self.source is self.target

    @property
    def may_skip_copy(self) -> bool:
        """Whether a link or a rename is worth attempting."""
        return self.same_storage and self.source.moves_without_copying

class MigrationStateMachine(TaskStateMachine[MigrationTaskModel]):

    # ------------------------------------------------------------------
    # Overrides
    # ------------------------------------------------------------------
    task_model = MigrationTaskModel

    def _processing_slot(self, task: MigrationTaskModel) -> AbstractAsyncContextManager:
        """Copy slots on the source's and the target's device, held while the file copies."""
        if self._may_skip_slots(task):
            return nullcontext()
        return self._copy_slots(task)

    async def _compensate_before_resume(
            self, task: MigrationTaskModel, start_from: TaskStatus
        ) -> None:
            """
            Remove the half-written target file left by a copy that died mid-flight.
    
            Only the copy phase leaves anything behind: the DB update and the source deletion
            are both idempotent and safe to replay as-is. Resetting the byte counter keeps the
            task list from showing progress the restarted copy has not made yet.
            """
            if start_from != TaskStatus.PROCESSING:
                return
            await self._discard_partial_copy(self._route(task))
            task.set_progress(0)

    # ------------------------------------------------------------------

    def __init__(
            self,
            resource_handler_service: ResourceHandlerService,
            series_service: SeriesService,
            library_service: LibraryService,
            progress_flush_interval: float,
            copy_slots: DeviceSlots | None = None,
    ):
        """
        :param copy_slots: Limits concurrent copies in total and per device. Only the
            worker that runs migrations needs it; the web process, which only creates,
            lists and cancels them, leaves it out.
        :type copy_slots: DeviceSlots | None
        """
        super().__init__(progress_flush_interval=progress_flush_interval)
        self.resourceHandlerService = resource_handler_service
        self.seriesService = series_service
        self.libraryService = library_service
        self.copy_slots = copy_slots

    async def prepare_retry(self, task_id: str) -> MigrationTaskModel:
        """
        Validate a retry request and reset the task so it can be queued again.

        Clears the previous failure and stores the task back as PENDING with the phase to
        resume at in ``resume_from``, derived from the recorded ``failed_step``. Nothing is
        executed here — the caller dispatches the task, and the worker reads the resume
        point off the document when it claims it.

        When the resume point is PROCESSING, any partial file from the failed attempt is
        removed and the byte counter zeroed first, so the copy restarts clean.

        :param task_id: String form of the task's ObjectId.
        :type task_id: str
        :return: The reset task: PENDING, with the phase it will resume at in
            ``resume_from``. That phase falls back to PROCESSING if ``failed_step`` is
            absent or unparsable.
        :rtype: MigrationTaskModel
        :raises InputValidationError: If the task does not exist or is not FAILED.
        """
        task = await MigrationTaskModel.get(ObjectId(task_id))
        if task is None:
            raise InputValidationError(field="task_id", issue="task does not exist")
        if task.status != TaskStatus.FAILED:
            raise InputValidationError(field="task_id", issue=f"only failed tasks can be retried, current status: {task.status}")

        start_from = TaskStatus.PROCESSING
        if task.failed_step:
            try:
                start_from = TaskStatus(task.failed_step)
            except ValueError:
                logger.warning(f"Task {task_id} has unparsable failed_step '{task.failed_step}', restarting from copy")

        # Same rewind a crash recovery does, so a retry and a restart leave the task in
        # exactly the same state before it is queued again.
        before = self._dump(task)
        await self._compensate_before_resume(task, start_from)

        await task.set({
            **self._changed_fields(before, task),
            MigrationTaskModel.status: TaskStatus.PENDING,
            MigrationTaskModel.resume_from: start_from,
            MigrationTaskModel.cancel_requested: False,
            MigrationTaskModel.error_message: None,
            MigrationTaskModel.failed_step: None,
            MigrationTaskModel.completed_at: None,
            MigrationTaskModel.updated_at: time.time(),
        })
        return task

    # ------------------------------------------------------------------
    # Phase: PROCESSING
    # ------------------------------------------------------------------
    
    async def _execute_processing(
        self, task: MigrationTaskModel
    ) -> AsyncGenerator[ProgressFrame, None]:
        """
        Phase 1 — put the file at the target by hard link or copy, or settle on renaming it.

        The source keeps its name through this phase on every path, which is what makes
        everything written here safe to discard. A filesystem without hard links renames
        in phase 2 instead, once a cancel can no longer land.

        On success the task moves to COMMITTING. On cancellation or failure the partial
        copy is removed, since this phase always restarts from the beginning. A copy
        failure is re-raised after that, so the state machine records it as FAILED.
        """
        route = self._route(task)

        await self._update_task_status(task, TaskStatus.PROCESSING)
        yield self._make_progress(task, message="Starting copy")

        linked = route.may_skip_copy and await route.source.link_file(route.source_fs_path, route.write_fs)
        renames = (
            route.may_skip_copy
            and not linked
            and await route.source.can_rename(route.source_fs_path, route.target_fs_path)
        )
        if not linked and not renames:
            slots = self._copy_slots(task) if self._may_skip_slots(task) else nullcontext()
            async with slots:
                async for frame in self._stream_copy(task, route):
                    yield frame
            if task.status == TaskStatus.CANCELLED:
                return

        if not await self._finish_processing(
            task, bytes_transferred=task.file_size, move_by_rename=renames
        ):
            if not route.replaces_in_place:
                yield await self._settle_cancelled(task, route, task.file_size)
                return
            # The replaced object went when the upload completed; a cancel can no longer
            # restore it, and stopping now would leave its record pointing at another file.
            await self._update_task_status(
                task, TaskStatus.COMMITTING, bytes_transferred=task.file_size
            )

        yield self._make_progress(task, current=task.file_size, message="Copy completed")

    async def _settle_cancelled(
        self, task: MigrationTaskModel, route: _Route, current: int
    ) -> ProgressFrame:
        await self._discard_partial_copy(route)
        await self._update_task_status(task, TaskStatus.CANCELLED)
        return self._make_progress(task, current=current, message="cancelled")

    async def _stream_copy(
        self, task: MigrationTaskModel, route: _Route
    ) -> AsyncGenerator[ProgressFrame, None]:
        """
        Copy the file to ``route.write_fs``, reporting progress every flush interval.

        ``write_file_streaming`` consumes its whole iterator inside a single await, which
        would keep this generator's frame suspended for the entire copy and make it unable
        to yield anything. Running the copy as its own Task is what allows progress to be
        reported while the transfer is in flight; ``counting_reader`` sits in between,
        tallying bytes and checking for cancellation on every chunk.

        Leaves the task CANCELLED if a cancel stopped the copy; any other failure is
        re-raised after the partial copy is cleaned up.
        """
        bytes_copied = 0

        async def counting_reader():
            nonlocal bytes_copied
            async for chunk in route.source.read_file_streaming(route.source_fs_path):
                if task.cancel_requested:
                    raise _MigrationCancelled()
                bytes_copied += len(chunk)
                yield chunk

        def report_copied(copied: int) -> None:
            """Does for a server-side copy what ``counting_reader`` does for a streamed one."""
            nonlocal bytes_copied
            if task.cancel_requested:
                raise _MigrationCancelled()
            bytes_copied = copied

        async def copy() -> None:
            if route.same_storage and await route.source.copy_server_side(
                route.source_fs_path, route.write_fs, report_copied
            ):
                return
            await route.target.write_file_streaming(route.write_fs, counting_reader())

        copy_task = asyncio.create_task(copy())

        try:
            while not copy_task.done():
                await asyncio.sleep(self._progress_flush_interval)
                await self._maybe_flush_progress(task, bytes_copied)
                yield self._make_progress(task, current=bytes_copied)
        finally:
            # Never leave the copy running unattended: if this generator is closed or the
            # worker is cancelled, the copy must go down with it.
            if not copy_task.done():
                copy_task.cancel()

        try:
            await copy_task
        except _MigrationCancelled:
            yield await self._settle_cancelled(task, route, bytes_copied)
        except Exception:
            await self._discard_partial_copy(route)
            raise

    # ------------------------------------------------------------------
    # Phase: COMMITTING
    # ------------------------------------------------------------------

    async def _execute_commit(self, task: MigrationTaskModel) -> None:
        """
        Phase 2 — finish the move phase 1 left over, then repoint the video record.

        Written to be idempotent, because recovery and retry can both replay this phase
        after it already succeeded. If no record matches the source path, that is only
        accepted as "already done" when a record really does exist at the target;
        otherwise the record is genuinely missing and the task must fail.

        Under the ``"overwrite"`` strategy the record occupying the target path is deleted
        first — unless it is the very record being moved, which is what a replay looks like.
        """
        await self._update_task_status(task, TaskStatus.COMMITTING)
        await self._put_file_at_target(self._route(task), task.move_by_rename)

        target_path = task.final_target_path
        video = await VideoModel.find_one({"path": task.source_path})

        if video is None:
            # An interrupted or retried run may already have moved the record. Only treat
            # that as success if the target record really is there.
            if await VideoModel.find_one({"path": target_path}) is None:
                raise Exception(f"Source video record not found: {task.source_path}")
            logger.info(f"Task {task.id}: video record already at target, skipping DB update")
            await self._update_task_status(task, TaskStatus.CLEANING_UP)
            return

        if task.conflict_strategy == "overwrite":
            conflicting = await VideoModel.find_one({"path": target_path})
            if conflicting is not None and conflicting.id != video.id:
                await conflicting.delete()
                await self.seriesService.detach([str(conflicting.id)])
                await self.libraryService.forget([str(conflicting.id)])

        # $set of the two fields only: viewCount and lovedCount move under the web process
        # while this copy is held, and a save() would put back the values it was read with.
        await video.set({VideoModel.path: target_path, VideoModel.category: task.target_category})

        await self._update_task_status(task, TaskStatus.CLEANING_UP)

    @staticmethod
    async def _put_file_at_target(route: _Route, move_by_rename: bool) -> None:
        """
        Do the move the first phase left for this one: a rename, or publishing a staged copy.

        Belongs here and not at the end of phase 1: a cancel can only land on a PROCESSING
        task, so from here on the source's old place and the replaced file are no longer
        needed. A file already gone from where it would move from was moved by an earlier
        run of this phase.
        """
        if move_by_rename:
            if await route.source.stat(route.source_fs_path) is not None:
                await route.source.replace_file(route.source_fs_path, route.target_fs_path)
            elif await route.target.stat(route.target_fs_path) is None:
                raise Exception(f"File to migrate not found: {route.source_fs_path}")
            return

        if route.write_fs != route.target_fs_path and await route.target.stat(route.write_fs) is not None:
            await route.target.replace_file(route.write_fs, route.target_fs_path)

    # ------------------------------------------------------------------
    # Phase: CLEANING_UP
    # ------------------------------------------------------------------

    async def _execute_cleanup(self, task: MigrationTaskModel) -> str | None:
        """
        Phase 3 — delete the original and refresh both directories' metadata.

        Everything here is best effort. By this point the file has been copied and the
        database already points at the new location, so the migration has succeeded; a
        leftover source file or a stale directory aggregate is worth a warning, not a
        failure. The task therefore always ends COMPLETED, and only a failed source
        deletion is returned as a warning for the user.
        """
        route = self._route(task)
        await self._update_task_status(task, TaskStatus.CLEANING_UP)

        warning = None
        # Decided by the flag, not by the source's absence: after a rename, a file at the
        # old path is a new one that someone else put there.
        if not task.move_by_rename:
            try:
                await route.source.delete_file(route.source_fs_path)
            except Exception as e:
                warning = f"Source file deletion failed: {e}"
                logger.warning(f"Task {task.id}: {warning}")

        # Directories are refreshed by the migration once its last task ends, so N files
        # out of one directory recompute it once rather than N times.
        await self._update_task_status(task, TaskStatus.COMPLETED)
        return warning

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _route(self, task: MigrationTaskModel) -> _Route:
        source = self.resourceHandlerService.get_handler(task.source_category)
        target = self.resourceHandlerService.get_handler(task.target_category)
        target_fs_path = target.convert_to_FS_format_path(task.final_target_path)

        overwrite = task.conflict_strategy == "overwrite"
        if overwrite and not target.writes_atomically:
            # What sits at the target belongs to another video until the migration can no
            # longer stop, so the copy is staged beside it. The name leaves out the file's
            # own so it cannot exceed the filesystem's limit, and ``.part`` keeps it out of
            # directory listings.
            write_fs = target.join_path(target.dirname(target_fs_path), f".migrating-{task.id}.part")
        else:
            write_fs = target_fs_path

        return _Route(
            source=source,
            target=target,
            source_fs_path=source.convert_to_FS_format_path(task.source_path),
            target_fs_path=target_fs_path,
            write_fs=write_fs,
            replaces_in_place=overwrite and target.writes_atomically,
        )

    def _copy_slots(self, task: MigrationTaskModel) -> AbstractAsyncContextManager:
        """Context manager that holds the copy slots for the source and target devices."""
        if self.copy_slots is None:
            return nullcontext()
        return self.copy_slots.hold(
            self.copy_slots.devices_of(task.source_path, task.final_target_path)
        )

    def _may_skip_slots(self, task: MigrationTaskModel) -> bool:
        """Whether a link or a rename can skip taking copy slots."""
        if self.copy_slots is None or not self._route(task).may_skip_copy:
            return False
        source_device, target_device = self.copy_slots.devices_of(
            task.source_path, task.final_target_path
        )
        return source_device.name == target_device.name

    async def _discard_partial_copy(self, route: _Route) -> None:
                """Remove what the first phase wrote, and nothing else."""
                if not route.replaces_in_place:
                    await self._cleanup_target(route.target, route.write_fs)

    @staticmethod
    async def _cleanup_target(handler: BaseResourceHandler, target_fs_path: str) -> None:
        """
        Delete a partially written target file, best effort.

        Never raises: this runs on paths that are already handling a cancellation, a
        failure or a crash recovery, where a cleanup problem must not mask the original
        cause.
        """
        try:
            if await handler.stat(target_fs_path) is not None:
                await handler.delete_file(target_fs_path)
        except Exception as e:
            logger.warning(f"Failed to cleanup target file {target_fs_path}: {e}")