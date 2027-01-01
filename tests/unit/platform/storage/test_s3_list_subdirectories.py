"""
Behaviour specification — ``S3ResourceHandler.list_subdirectories``.

Driven through ``botocore.stub.Stubber``: no network, and the exact API calls are part
of what is asserted.
"""

import pytest
from botocore.stub import Stubber

from src.config import S3HandlerConfig
from src.platform.storage.s3.s3_handler import S3ResourceHandler

pytestmark = pytest.mark.unit

BUCKET = "test-bucket"
PSEUDO_NAME = "S3-resource"
DIR_KEY = f"videos/{PSEUDO_NAME}/action"
PREFIX = DIR_KEY + "/"


@pytest.fixture
def s3_handler() -> S3ResourceHandler:
    """A handler pointed at an endpoint nothing listens on; every call is stubbed."""
    return S3ResourceHandler(
        category="S3-category",
        pseudo_paths={PSEUDO_NAME: PSEUDO_NAME},
        handler_configs={
            PSEUDO_NAME: S3HandlerConfig(
                endpoint_url="http://localhost:9999",
                access_key="test-key",
                secret_key="test-secret",
                bucket=BUCKET,
            )
        },
    )


@pytest.fixture
def stub(s3_handler: S3ResourceHandler) -> Stubber:
    stubber = Stubber(s3_handler._clients[PSEUDO_NAME])
    with stubber:
        yield stubber


async def test_names_carry_no_slash_and_the_directory_does_not_list_itself(
    s3_handler: S3ResourceHandler, stub: Stubber,
):
    """
    Given a prefix holding its own marker object, a video, and the prefixes "2023/" and "2024/"
    When its sub-directories are listed
    Then exactly "2023" and "2024" are returned
    """
    stub.add_response(
        "list_objects_v2",
        {
            "IsTruncated": False,
            "Contents": [{"Key": PREFIX, "Size": 0}, {"Key": f"{PREFIX}movie.mp4", "Size": 9}],
            "CommonPrefixes": [{"Prefix": f"{PREFIX}2023/"}, {"Prefix": f"{PREFIX}2024/"}],
        },
        {"Bucket": BUCKET, "Prefix": PREFIX, "Delimiter": "/"},
    )

    assert await s3_handler.list_subdirectories(DIR_KEY) == ["2023", "2024"]


async def test_every_page_of_the_listing_is_read(s3_handler: S3ResourceHandler, stub: Stubber):
    """
    Given a prefix whose listing takes two pages, the first of which holds only objects
    When its sub-directories are listed
    Then the sub-directory on the second page is returned
    """
    stub.add_response(
        "list_objects_v2",
        {
            "IsTruncated": True,
            "NextContinuationToken": "page-2",
            "Contents": [{"Key": f"{PREFIX}movie.mp4", "Size": 9}],
        },
        {"Bucket": BUCKET, "Prefix": PREFIX, "Delimiter": "/"},
    )
    stub.add_response(
        "list_objects_v2",
        {"IsTruncated": False, "CommonPrefixes": [{"Prefix": f"{PREFIX}2024/"}]},
        {"Bucket": BUCKET, "Prefix": PREFIX, "Delimiter": "/", "ContinuationToken": "page-2"},
    )

    assert await s3_handler.list_subdirectories(DIR_KEY) == ["2024"]
