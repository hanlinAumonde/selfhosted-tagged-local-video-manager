import time
from typing import AsyncGenerator, Callable
from uuid import uuid4

from beanie import init_beanie
from pymongo import AsyncMongoClient
import pytest_asyncio
from testcontainers.core.container import LogMessageWaitStrategy
from testcontainers.community.mongodb import MongoDbContainer
from testcontainers.community.redis import RedisContainer
import pytest

from src import config
from src.features.browsing.dir_metadata_model import DirMetadataModel
from src.features.migration.migration_batch_model import MigrationBatchModel
from src.features.migration.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from src.config import RedisConfig, Settings
from src.platform.redis.redis_cache import RedisCache
from src.platform.redis.redis_service import RedisService
from src.features.catalog.series_model import SeriesModel
from src.features.catalog.video_tag_model import VideoTagModel
from src.features.catalog.video_model import VideoModel
from src.features.accounts.user_model import UserModel
from src.features.library.user_loved_model import UserLovedModel
from src.features.library.view_history_model import ViewHistoryModel

# -----------------------------------------------------------------------
# ---------------------- Infrastructure fixtures -------------------------
# -----------------------------------------------------------------------

@pytest.fixture(scope="session")
def mongo_container():
    """Start a MongoDB testcontainer for the entire test session."""
    container = (
        MongoDbContainer(
            image="mongo:latest",
            username="test",
            password="test",
            dbname="test_video_tag_db",
        )
    )
    with container as mongo:
        mongo.waiting_for(LogMessageWaitStrategy('ready'))
        yield mongo


@pytest.fixture(scope="session")
def redis_container():
    """Start a Redis testcontainer for the entire test session."""
    with RedisContainer(image="redis:7-alpine") as redis:
        yield redis


@pytest.fixture(scope="session")
def redis_url(redis_container: RedisContainer) -> str:
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(redis_container.port)
    return f"redis://{host}:{port}/0"


@pytest.fixture
def redis_prefix() -> str:
    """A key prefix of this test's own: the Redis container is shared by the session."""
    return f"test-{uuid4().hex[:8]}"


@pytest_asyncio.fixture
async def redis_service(redis_url: str, redis_prefix: str) -> AsyncGenerator[RedisService, None]:
    service = RedisService(RedisConfig(url=redis_url, key_prefix=redis_prefix))
    yield service
    await service.aclose()


@pytest.fixture
def redis_cache(redis_service: RedisService) -> RedisCache:
    return RedisCache(redis_service)


@pytest.fixture(scope="session")
def test_settings(mongo_container: MongoDbContainer) -> Settings:
    """Create Settings instance pointing to the test MongoDB."""
    return Settings.model_validate({
        "resource_paths": {
            "Test-category": {"Test-resource": "/test/videos"},
        },
        "mongo": {
            "host": mongo_container.get_container_host_ip(),
            "port": int(mongo_container.get_exposed_port(27017)),
            "database": mongo_container.dbname,
            "username": mongo_container.username,
            "password": mongo_container.password,
        },
    })


@pytest.fixture(autouse=True)
def mock_get_settings(test_settings: Settings, monkeypatch):
    original = config._settings
    config._settings = test_settings
    yield
    config._settings = original


@pytest.fixture(autouse=True)
def fresh_redis_singletons(monkeypatch):
    """
    The process-wide Redis connection in src.context is built from whatever settings the
    first caller had. test_settings leaves redis.url at its default, localhost:6379, so a
    test resolving the real GraphQL context would otherwise hand that connection to every
    later test — which then passes only on machines that happen to run a Redis there.
    """
    from src import context
    monkeypatch.setattr(context, "_redis_service", None)
    monkeypatch.setattr(context, "_redis_cache", None)


# -----------------------------------------------------------------------
# ---------------------- Database fixtures --------------------------------
# -----------------------------------------------------------------------

@pytest_asyncio.fixture
async def init_db(mock_get_settings, test_settings: Settings):
    """Initialize Beanie with test MongoDB; clean up all collections after each test."""
    mongo_config = test_settings.mongo
    mongo_uri = "mongodb://"
    mongo_host_port = f"{mongo_config.host}:{mongo_config.port}"
    if mongo_config.username and mongo_config.password:
        mongo_uri += f"{mongo_config.username}:{mongo_config.password}@" + mongo_host_port + f"/{mongo_config.database}" + f"?authSource=admin"
    else:
        mongo_uri += mongo_host_port
    print(f"Connecting to MongoDB at {mongo_uri}")
    client = AsyncMongoClient(mongo_uri)
    await init_beanie(database=client.get_database(mongo_config.database), document_models=[VideoModel, VideoTagModel, DirMetadataModel, MigrationTaskModel, MigrationBatchModel, SeriesModel, UserModel, UserLovedModel, ViewHistoryModel])

    yield
    await SeriesModel.delete_all()
    await VideoModel.delete_all()
    await VideoTagModel.delete_all()
    await DirMetadataModel.delete_all()
    await MigrationTaskModel.delete_all()
    await MigrationBatchModel.delete_all()
    await UserModel.delete_all()
    await UserLovedModel.delete_all()
    await ViewHistoryModel.delete_all()


# -----------------------------------------------------------------------
# ---------------------- Test data factory fixtures ----------------------
# -----------------------------------------------------------------------

@pytest_asyncio.fixture
def video_factory(init_db) -> Callable:
    """
    Factory fixture to create VideoModel documents in the test DB.

    Usage:
        video = await video_factory(name="my video")
        video = await video_factory(name="v2", tags=["action"], lovedCount=1)
    """
    async def _create(**kwargs) -> VideoModel:
        defaults = {
            "category": "Test-category",
            "path": f"Test-category/Test-resource/{kwargs.get('name', 'default')}.mp4",
            "isDir": False,
            "lastModifyTime": 1700000000.0,
            "name": "Test Video",
            "size": 1024000.0,
            "tags": [],
            "duration": 120.0,
        }
        defaults.update(kwargs)
        video = VideoModel(**defaults)
        await video.insert()
        return video
    return _create


@pytest_asyncio.fixture
def series_factory(init_db) -> Callable:
    """
    Factory fixture to create a SeriesModel listing the given videos, in that order, and
    point each of them back at it.

    Usage:
        series = await series_factory("Show", a, b, c)
    """
    async def _create(name: str, *videos: VideoModel) -> SeriesModel:
        series = SeriesModel(name=name, videoIds=[v.id for v in videos])
        await series.insert()
        for video in videos:
            video.seriesId = series.id
            await video.save()
        return series
    return _create


@pytest_asyncio.fixture
def task_factory(init_db) -> Callable:
    """
    Factory fixture to create MigrationTaskModel documents in the test DB.

    Usage:
        task = await task_factory()
        task = await task_factory(status=TaskStatus.PROCESSING, file_size=100)
    """
    async def _create(**kwargs) -> MigrationTaskModel:
        now = time.time()
        defaults = {
            "source_path": "Test-category/Test-resource/movie_a.mp4",
            "source_category": "Test-category",
            "target_path": "Target-category/Target-resource/movie_a.mp4",
            "target_category": "Target-category",
            "file_name": "movie_a",
            "file_size": 100,
            "status": TaskStatus.PENDING,
            "created_at": now,
            "updated_at": now,
        }
        defaults.update(kwargs)
        task = MigrationTaskModel(**defaults)
        await task.insert()
        return task
    return _create


@pytest_asyncio.fixture
def tag_factory(init_db) -> Callable:
    """
    Factory fixture to create VideoTagModel documents in the test DB.

    Usage:
        tag = await tag_factory(name="action", tag_count=5)
    """
    async def _create(**kwargs) -> VideoTagModel:
        defaults = {
            "name": "test-tag",
            "tag_count": 1,
        }
        defaults.update(kwargs)
        tag = VideoTagModel(**defaults)
        await tag.insert()
        return tag
    return _create
