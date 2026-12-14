"""Finding videos through their author: the names an admin writes in batch edits are the
authors a plain user finds, with exactly the videos carrying them now.
"""

from src.features.accounts.models.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import AUTHOR_VIDEOS, BATCH_UPDATE_SUBSCRIPTION, SEARCH_AUTHORS
from tests.integration.helpers import (
    DRAMA_DIR,
    RESOURCE_DIR,
    assert_no_errors,
    discover_videos,
    make_batch_input,
    update_video,
)

USER_ID = "e3e3e3e3e3e3e3e3e3e3e3e3"


async def _credit(subscribe_gql, video_ids: list[str], author: str) -> None:
    """Set the author of every given video, the way the batch panel does."""
    events = await subscribe_gql(
        BATCH_UPDATE_SUBSCRIPTION, {"input": make_batch_input(video_ids, RESOURCE_DIR, author=author)},
    )
    for event in events:
        assert_no_errors(event)
    assert events[-1].data["batchUpdateSubscription"]["result"]["resultType"] == "Success"


async def _authors(execute_gql, keyword: str) -> list[tuple[str, int]]:
    result = await execute_gql(SEARCH_AUTHORS, {"input": {"keyword": keyword, "sortBy": "Name"}})
    assert_no_errors(result)
    page = result.data["searchAuthors"]
    assert page["pagination"]["totalCount"] == len(page["authors"])
    return [(a["name"], a["videoCount"]) for a in page["authors"]]


async def _videos_of(execute_gql, author: str) -> list[str]:
    result = await execute_gql(AUTHOR_VIDEOS, {"input": {"name": author, "sortBy": "LastUpdate"}})
    assert_no_errors(result)
    return sorted(v["name"] for v in result.data["authorVideos"]["videos"])


class TestFindByAuthor:
    async def test_an_author_is_found_with_the_videos_credited_to_them_now(
        self, execute_gql, subscribe_gql, act_as, init_db,
    ):
        """
        Scenario: I1 — credit, find, credit to someone else
        Given alpha, beta, charlie and delta discovered by browsing, beta already by "Old Mara"
        When the admin sets the author of alpha, beta and charlie to "Mara" in one batch
        Then a plain user searching authors for "mar" finds exactly "Mara" with 3 videos
        And her videos are alpha, beta and charlie
        And nobody is found for "unknown", though delta was never credited
        When the admin credits charlie to "Marek"
        Then the user finds "Mara" with 2 videos and "Marek" with 1
        When the admin credits alpha and beta to "Marek" too
        Then the user finds only "Marek", with 3 videos, and "Mara" has none
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR, DRAMA_DIR)
        await update_video(execute_gql, ids["beta"], author="Old Mara")

        await _credit(subscribe_gql, [ids["alpha"], ids["beta"], ids["charlie"]], "Mara")

        await act_as(USER_ID, Role.USER)
        assert await _authors(execute_gql, "mar") == [("Mara", 3)]
        assert await _videos_of(execute_gql, "Mara") == ["alpha", "beta", "charlie"]
        assert await _authors(execute_gql, "unknown") == []

        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        await _credit(subscribe_gql, [ids["charlie"]], "Marek")

        await act_as(USER_ID, Role.USER)
        assert await _authors(execute_gql, "mar") == [("Mara", 2), ("Marek", 1)]

        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        await _credit(subscribe_gql, [ids["alpha"], ids["beta"]], "Marek")

        await act_as(USER_ID, Role.USER)
        assert await _authors(execute_gql, "mar") == [("Marek", 3)]
        assert await _videos_of(execute_gql, "Marek") == ["alpha", "beta", "charlie"]
        assert await _videos_of(execute_gql, "Mara") == []
