"""
The three lookups behind author search, the author page and the related tags of a video
search: ``searchAuthors``, ``authorVideos`` and ``relatedTags``.
"""

import time

import pytest
from beanie import PydanticObjectId

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from tests.graphql.helpers import (
    AUTHOR_VIDEOS,
    RELATED_TAGS,
    SEARCH_AUTHORS,
    assert_error_contains,
    assert_no_errors,
)

pytestmark = pytest.mark.query

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"

EACH_QUERY = pytest.mark.parametrize(
    "document, variables, field",
    [
        (SEARCH_AUTHORS, {"input": {"keyword": "ann", "sortBy": "LastUpdate"}}, "searchAuthors"),
        (AUTHOR_VIDEOS, {"input": {"name": "Ann", "sortBy": "LastUpdate"}}, "authorVideos"),
        (RELATED_TAGS, {"input": {}}, "relatedTags"),
    ],
    ids=["searchAuthors", "authorVideos", "relatedTags"],
)

FOUND_BY_A_USER = {
    "searchAuthors": {
        "pagination": {"size": 20, "totalCount": 1, "currentPageNumber": 1},
        "authors": [{"name": "Ann", "videoCount": 1}],
    },
    "relatedTags": [{"name": "beach", "count": 1}],
}


@EACH_QUERY
async def test_a_plain_user_may_ask(
    graphql_context, request_auth_for, session_store, execute_gql, video_factory, document, variables, field,
):
    """
    Scenario: G1 — ordinary users are allowed, and the page defaults to the first
    Given a request authenticated as a plain user, and one video by "Ann" tagged "beach"
    When searchAuthors, authorVideos or relatedTags is asked
    Then it answers with that author, that video or that tag
    """
    video = await video_factory(name="only", author="Ann", tags=["beach"])
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(document, variables)

    assert_no_errors(result)
    answer = result.data[field]
    if field == "authorVideos":
        assert answer["pagination"] == {"size": 20, "totalCount": 1, "currentPageNumber": 1}
        assert [v["id"] for v in answer["videos"]] == [str(video.id)]
    else:
        assert answer == FOUND_BY_A_USER[field]


@EACH_QUERY
async def test_an_anonymous_request_is_unauthenticated(
    graphql_context, request_auth_for, execute_gql, init_db, document, variables, field,
):
    """
    Scenario: G1 — anonymous requests are refused
    Given an anonymous request
    When searchAuthors, authorVideos or relatedTags is asked
    Then the error code is UNAUTHENTICATED
    """
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)

    result = await execute_gql(document, variables)

    assert [e.extensions["code"] for e in result.errors] == ["UNAUTHENTICATED"]


@pytest.mark.parametrize("keyword", ["", "   "], ids=["empty", "blank"])
async def test_a_blank_author_keyword_is_refused(execute_gql, init_db, keyword):
    """
    Scenario: G2 — listing every author is not what this search is for
    Given an empty keyword, or one of spaces only
    When searchAuthors is asked with it
    Then the request fails with an input validation error
    """
    result = await execute_gql(SEARCH_AUTHORS, {"input": {"keyword": keyword, "sortBy": "Name"}})

    assert result.data is None
    assert_error_contains(result, "Input validation error on field 'AuthorSearchInput'")


async def test_an_author_keyword_is_trimmed_and_read_literally(execute_gql, video_factory):
    """
    Scenario: G2 — what reaches the search
    Given authors "A.n" and "Abn"
    When searchAuthors is asked for " a.n "
    Then only "A.n" comes back
    """
    await video_factory(name="1", author="A.n")
    await video_factory(name="2", author="Abn")

    result = await execute_gql(SEARCH_AUTHORS, {"input": {"keyword": " a.n ", "sortBy": "Name"}})

    assert_no_errors(result)
    assert [a["name"] for a in result.data["searchAuthors"]["authors"]] == ["A.n"]


async def test_the_sort_and_the_page_reach_the_author_lookups(execute_gql, video_factory):
    """
    Scenario: G1 — sort and page
    Given 21 authors "a00".."a20", the later ones older, each with one video
    When searchAuthors is asked for "a" by name, page 2
    Then it holds only "a20"
    Given two videos by "a00", the older one loved once
    When authorVideos is asked for "a00" by MostLoved
    Then the loved one leads
    """
    for i in range(21):
        await video_factory(name=f"v{i}", author=f"a{i:02}", lastModifyTime=1000.0 - i)
    await video_factory(name="loved", author="a00", lovedCount=1, lastModifyTime=1.0)

    authors = await execute_gql(
        SEARCH_AUTHORS, {"input": {"keyword": "a", "sortBy": "Name", "currentPageNumber": 2}})
    videos = await execute_gql(AUTHOR_VIDEOS, {"input": {"name": "a00", "sortBy": "MostLoved"}})

    assert_no_errors(authors)
    assert authors.data["searchAuthors"]["authors"] == [{"name": "a20", "videoCount": 1}]
    assert authors.data["searchAuthors"]["pagination"] == {"size": 20, "totalCount": 21, "currentPageNumber": 2}
    assert_no_errors(videos)
    assert [v["name"] for v in videos.data["authorVideos"]["videos"]] == ["loved", "v0"]


async def test_the_search_criteria_reach_the_related_tags(execute_gql, video_factory):
    """
    Scenario: G1 — criteria, the author read literally like everywhere else
    Given a video "trip (1)" by "Ann" tagged beach and sun, and others differing in one criterion each
    When relatedTags is asked for title "trip (1)", author "ann" and tag "beach"
    Then only sun (1) comes back
    """
    await video_factory(name="trip (1)", author="Ann", tags=["beach", "sun"])
    await video_factory(name="trip 1", author="Ann", tags=["beach", "t"])
    await video_factory(name="trip (1) b", author="Bob", tags=["beach", "a"])
    await video_factory(name="trip (1) c", author="Ann", tags=["c"])

    result = await execute_gql(RELATED_TAGS, {"input": {
        "titleKeyword": {"keyWord": "trip (1)"}, "author": {"keyWord": "ann"}, "tags": ["beach"],
    }})

    assert_no_errors(result)
    assert result.data["relatedTags"] == [{"name": "sun", "count": 1}]


async def test_an_authors_videos_carry_their_lock_and_series_placement(
    execute_gql, video_factory, series_factory,
):
    """
    Scenario: G3 — card fields match SearchVideos
    Given by "Ann": a plain video, one mid-migration, and "episode", second in series "Show"
    When authorVideos is asked for "Ann"
    Then "moving" is locked, "episode" carries series "Show" at order 2, "plain" neither
    """
    await video_factory(name="plain", author="Ann")
    moving = await video_factory(name="moving", author="Ann")
    first = await video_factory(name="first", author="Bob")
    episode = await video_factory(name="episode", author="Ann")
    await series_factory("Show", first, episode)
    now = time.time()
    await MigrationTaskModel(
        source_path=moving.path, source_category=moving.category,
        target_path="Target-category/Target-resource/moving.mp4", target_category="Target-category",
        file_name="moving", file_size=100, status=TaskStatus.PROCESSING,
        migration_id=PydanticObjectId(), created_at=now, updated_at=now,
    ).insert()

    result = await execute_gql(AUTHOR_VIDEOS, {"input": {"name": "Ann", "sortBy": "LastUpdate"}})

    assert_no_errors(result)
    placed = {
        v["name"]: (v["isLocked"], v["seriesName"], v["seriesOrder"])
        for v in result.data["authorVideos"]["videos"]
    }
    assert placed == {
        "plain": (False, None, None), "moving": (True, None, None), "episode": (False, "Show", 2),
    }
