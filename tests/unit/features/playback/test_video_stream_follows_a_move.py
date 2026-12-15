"""A stream that is already being sent when its video is migrated: the file it was reading
goes away mid-response, and the record says where the same bytes now live.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import Request

from src.features.catalog.models.video_model import VideoModel
from src.features.playback.services import video_stream_service
from src.features.playback.services.video_stream_service import VideoStreamService

pytestmark = pytest.mark.unit

SOURCE_DB = "Test-category/Test-resource/movie_a.mp4"
TARGET_DB = "Target-category/Target-resource/movie_a.mp4"
# Every byte different, so a body stitched from the wrong offset cannot pass for the file.
CONTENT = bytes(range(100))


def _request(range_header: str | None = None) -> Request:
    headers = [(b"range", range_header.encode())] if range_header else []
    return Request({"type": "http", "headers": headers})


@pytest.fixture
def stream_svc(two_cat_handler_service, monkeypatch) -> VideoStreamService:
    monkeypatch.setattr(video_stream_service, "STREAM_CHUNK_SIZE", 10)
    return VideoStreamService(two_cat_handler_service, MagicMock(name="FFmpegService"))


@pytest.fixture
async def movie_a(local_resource_dir: Path, video_factory) -> VideoModel:
    (local_resource_dir / "movie_a.mp4").write_bytes(CONTENT)
    return await video_factory(name="movie_a", path=SOURCE_DB)


async def _move_to_target(video: VideoModel, local_resource_dir: Path, target_dir: Path) -> None:
    """What a finished migration leaves: the file at the target, the record pointing there."""
    (target_dir / "movie_a.mp4").write_bytes(CONTENT)
    await video.set({VideoModel.path: TARGET_DB, VideoModel.category: "Target-category"})
    (local_resource_dir / "movie_a.mp4").unlink()


async def _rest_of(body) -> bytes:
    return b"".join([chunk async for chunk in body])


class TestStreamFollowsAMovedFile:
    # Scenario: a response whose file moves to another category mid-stream sends the whole file
    #   Given a 100-byte mp4 video "movie_a" in Test-category, streamed in 10-byte chunks
    #   And its whole-file response has sent the first chunk
    #   When the file is moved to Target-category and its record repointed there
    #   And the response is read to the end
    #   Then the body is the 100 bytes of movie_a, in order
    async def test_a_file_moved_mid_stream_is_read_on_from_its_new_home(
        self, stream_svc, movie_a, local_resource_dir, target_dir,
    ):
        response = await stream_svc.video_stream_resolver(str(movie_a.id), _request())
        body = response.body_iterator
        first = await anext(body)

        await _move_to_target(movie_a, local_resource_dir, target_dir)

        assert first + await _rest_of(body) == CONTENT

    # Scenario: a range response that loses its file mid-stream resumes at the right offset
    #   Given a 100-byte mp4 video "movie_a" streamed in 10-byte chunks
    #   And the response for "Range: bytes=20-59" has sent its first chunk
    #   When the file is moved and its record repointed
    #   And the response is read to the end
    #   Then the body is bytes 20 to 59 of movie_a
    async def test_a_range_response_resumes_at_its_offset_after_a_move(
        self, stream_svc, movie_a, local_resource_dir, target_dir,
    ):
        response = await stream_svc.video_stream_resolver(str(movie_a.id), _request("bytes=20-59"))
        body = response.body_iterator
        first = await anext(body)

        await _move_to_target(movie_a, local_resource_dir, target_dir)

        assert first + await _rest_of(body) == bytes(range(20, 60))

    # Scenario: a read failure on a record that has not moved is not hidden
    #   Given a 100-byte mp4 video "movie_a" streamed in 10-byte chunks
    #   And its response has sent the first chunk
    #   When the file is deleted while the record still points at it
    #   Then reading on raises the storage's error
    async def test_a_failed_read_of_an_unmoved_file_raises(
        self, stream_svc, movie_a, local_resource_dir,
    ):
        response = await stream_svc.video_stream_resolver(str(movie_a.id), _request())
        body = response.body_iterator
        await anext(body)

        (local_resource_dir / "movie_a.mp4").unlink()

        with pytest.raises(FileNotFoundError):
            await anext(body)

    # Scenario: a read failure on a deleted video is not hidden
    #   Given a 100-byte mp4 video "movie_a" streamed in 10-byte chunks
    #   And its response has sent the first chunk
    #   When the file and its record are both deleted
    #   Then reading on raises the storage's error
    async def test_a_failed_read_of_a_deleted_video_raises(
        self, stream_svc, movie_a, local_resource_dir,
    ):
        response = await stream_svc.video_stream_resolver(str(movie_a.id), _request())
        body = response.body_iterator
        await anext(body)

        await movie_a.delete()
        (local_resource_dir / "movie_a.mp4").unlink()

        with pytest.raises(FileNotFoundError):
            await anext(body)
