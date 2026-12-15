"""Repointing a video record at its new home must not undo what other requests wrote to it
meanwhile: the view and love counters move under the web process while the worker commits.
"""

from beanie import PydanticObjectId
import pytest

from src.features.catalog.models.video_model import VideoModel
from src.features.library.services.library_service import LibraryService
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus

pytestmark = pytest.mark.unit

SOURCE_DB = "Test-category/Test-resource/movie_a.mp4"
TARGET_DB = "Target-category/Target-resource/movie_a.mp4"


async def _run(machine, task: MigrationTaskModel) -> None:
    async for _ in machine.run_task(str(task.id)):
        pass
    assert (await MigrationTaskModel.get(task.id)).status == TaskStatus.COMPLETED


def _add_a_view_right_after_the_record_is_read(monkeypatch, source_db: str) -> None:
    """Let another request count a view between the commit reading the record and writing it."""
    find_one = VideoModel.find_one

    def find_one_then_count_a_view(*args, **kwargs):
        query = find_one(*args, **kwargs)
        if args != ({"path": source_db},):
            return query

        async def read_then_count():
            video = await query
            await find_one({"_id": video.id}).update({"$inc": {"viewCount": 1}})
            return video

        return read_then_count()

    # staticmethod: Beanie also reaches find_one through instances, which must not bind self.
    monkeypatch.setattr(VideoModel, "find_one", staticmethod(find_one_then_count_a_view))


class TestCommitKeepsConcurrentWrites:
    # Scenario: a view counted while the commit is repointing the record survives the commit
    #   Given video "movie_a" with viewCount 5 at the source path
    #   And a migration task of movie_a between two categories
    #   And another request adds one view right after the commit has read the record
    #   When the worker runs the task to the end
    #   Then the record is at the target path in the target category
    #   And its viewCount is 6
    async def test_a_view_counted_during_the_commit_survives_it(
        self, two_cat_machine, video_factory, task_factory, monkeypatch,
    ):
        video = await video_factory(name="movie_a", path=SOURCE_DB, viewCount=5)
        task = await task_factory(source_path=SOURCE_DB, target_path=TARGET_DB)
        _add_a_view_right_after_the_record_is_read(monkeypatch, SOURCE_DB)

        await _run(two_cat_machine, task)

        stored = await VideoModel.get(video.id)
        assert (stored.path, stored.category) == (TARGET_DB, "Target-category")
        assert stored.viewCount == 6

    # Scenario: a love counted while an overwrite removes the replaced record survives the commit
    #   Given video "incoming" with lovedCount 2 at the source path
    #   And video "existing" at the target path
    #   And an overwrite migration task of "incoming" onto "existing"
    #   And a user loves "incoming" while the commit is removing "existing"
    #   When the worker runs the task to the end
    #   Then the record of "incoming" is at the target path
    #   And its lovedCount is 3
    #   And the user's library lists "incoming" as loved
    async def test_a_love_counted_during_an_overwrite_survives_it(
        self, two_cat_machine, video_factory, task_factory, target_dir, monkeypatch,
    ):
        incoming = await video_factory(name="incoming", path=SOURCE_DB, lovedCount=2)
        await video_factory(name="existing", path=TARGET_DB, category="Target-category")
        (target_dir / "movie_a.mp4").write_bytes(b"existing video")
        task = await task_factory(
            source_path=SOURCE_DB, target_path=TARGET_DB, conflict_strategy="overwrite",
        )
        user_id = str(PydanticObjectId())
        library = LibraryService(view_history_limit=1000)
        forget = two_cat_machine.libraryService.forget

        async def forget_while_a_user_loves_incoming(video_ids):
            await library.set_loved(user_id, str(incoming.id), True)
            await forget(video_ids)

        monkeypatch.setattr(two_cat_machine.libraryService, "forget", forget_while_a_user_loves_incoming)

        await _run(two_cat_machine, task)

        stored = await VideoModel.get(incoming.id)
        assert stored.path == TARGET_DB
        assert stored.lovedCount == 3
        assert await library.loved_among(user_id, [str(incoming.id)]) == {str(incoming.id)}
