"""Someone is watching a video when it is migrated: the web process is sending the file
while the worker moves it to another category and deletes the original.
"""

from fastapi import Request
import pytest

from src.features.playback.services import video_stream_service
from src.features.playback.services.video_stream_service import VideoStreamService
from tests.integration.helpers import browse_nodes
from tests.integration.migration.conftest import SOURCE_DIR

# Every byte at its offset differs from its neighbours, so a body stitched from the wrong
# place cannot pass for the file.
ALPHA = bytes(i % 251 for i in range(1000))


@pytest.fixture
def stream_svc(real_resource_handler_service, mock_ffmpeg_service, monkeypatch) -> VideoStreamService:
    monkeypatch.setattr(video_stream_service, "STREAM_CHUNK_SIZE", 100)
    return VideoStreamService(real_resource_handler_service, mock_ffmpeg_service)


async def _body(response) -> bytes:
    return b"".join([chunk async for chunk in response.body_iterator])


class TestWatchingDuringMigration:
    async def test_a_stream_started_before_the_migration_plays_to_the_end(
        self, execute_gql, create_migration, drain_queue, stream_svc,
        integration_resource_dir, target_resource_dir,
    ):
        """
        Given alpha.mp4 (1000 bytes) discovered by browsing Test-category/Test-resource
        And its stream has been requested and the first chunk received
        When a migration of alpha to Target-category/Target-resource is created through GraphQL
        And the worker runs the task to completion, deleting the original file
        And the rest of the stream is read
        Then the stream delivered all 1000 bytes of alpha
        And a fresh stream request for alpha is served from the target directory
        """
        (integration_resource_dir / "alpha.mp4").write_bytes(ALPHA)
        alpha_id = (await browse_nodes(execute_gql, SOURCE_DIR))["alpha"]["id"]
        watching = (await stream_svc.video_stream_resolver(alpha_id, Request({"type": "http", "headers": []})))
        first = await anext(watching.body_iterator)

        await create_migration(alpha_id)
        await drain_queue()
        assert not (integration_resource_dir / "alpha.mp4").exists()

        assert first + await _body(watching) == ALPHA
        fresh = await stream_svc.video_stream_resolver(alpha_id, Request({"type": "http", "headers": []}))
        assert await _body(fresh) == ALPHA
        assert (target_resource_dir / "alpha.mp4").read_bytes() == ALPHA
