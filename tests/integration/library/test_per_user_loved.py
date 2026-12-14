"""
Journey: two users love and watch the same videos. Each sees only their own marks and
keeps their own history, over counts that are shared by everyone.
"""

from src.features.accounts.models.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import GET_VIDEO_BY_ID, RECORD_VIDEO_VIEW, SEARCH_VIDEOS, SET_VIDEO_LOVED
from tests.integration.helpers import (
    RESOURCE_DIR,
    DRAMA_DIR,
    assert_no_errors,
    discover_videos,
    history_rows,
    make_search_input,
)

USER_ID = "e1e1e1e1e1e1e1e1e1e1e1e1"


async def _love(execute_gql, video_id: str, loved: bool = True) -> None:
    assert_no_errors(await execute_gql(SET_VIDEO_LOVED, {"videoId": video_id, "loved": loved}))


async def _marks(execute_gql) -> dict[str, tuple[bool, int]]:
    """name -> (loved by the requester, lovedCount), as the search page shows them."""
    result = await execute_gql(SEARCH_VIDEOS, {"input": make_search_input()})
    assert_no_errors(result)
    return {v["name"]: (v["loved"], v["lovedCount"]) for v in result.data["SearchVideos"]["videos"]}


class TestPerUserLoved:
    async def test_two_users_keep_separate_loved_marks_over_one_count(self, execute_gql, act_as, init_db):
        """
        Given three discovered videos A, B, C, an admin and a plain user
        When the admin loves A and B, and the user loves B and C
        Then the admin's search shows A, B loved and C not
        And the user's search shows B, C loved and A not
        And both see lovedCount A=1, B=2, C=1
        When the user unloves B
        Then both see lovedCount B=1, and the admin still has B loved
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR, DRAMA_DIR)
        a, b, c = ids["alpha"], ids["beta"], ids["charlie"]
        await _love(execute_gql, a)
        await _love(execute_gql, b)
        await act_as(USER_ID, Role.USER)
        await _love(execute_gql, b)
        await _love(execute_gql, c)

        assert await _marks(execute_gql) == {
            "alpha": (False, 1), "beta": (True, 2), "charlie": (True, 1), "delta": (False, 0),
        }
        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        assert await _marks(execute_gql) == {
            "alpha": (True, 1), "beta": (True, 2), "charlie": (False, 1), "delta": (False, 0),
        }

        await act_as(USER_ID, Role.USER)
        await _love(execute_gql, b, loved=False)

        assert await _marks(execute_gql) == {
            "alpha": (False, 1), "beta": (False, 1), "charlie": (True, 1), "delta": (False, 0),
        }
        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        assert await _marks(execute_gql) == {
            "alpha": (True, 1), "beta": (True, 1), "charlie": (False, 1), "delta": (False, 0),
        }

    async def test_watching_records_each_users_own_history(self, execute_gql, act_as, init_db):
        """
        Given two discovered videos, an admin and a plain user
        When the admin watches the first and the user watches both
        Then the admin's history holds one video and the user's two
        And the first video's viewCount is 2
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR)
        first, second = ids["alpha"], ids["beta"]
        assert_no_errors(await execute_gql(RECORD_VIDEO_VIEW, {"videoId": first}))
        await act_as(USER_ID, Role.USER)
        for video_id in (first, second):
            assert_no_errors(await execute_gql(RECORD_VIDEO_VIEW, {"videoId": video_id}))

        assert await history_rows() == {
            (INTEGRATION_ADMIN_ID, first), (USER_ID, first), (USER_ID, second),
        }
        viewed = await execute_gql(GET_VIDEO_BY_ID, {"videoId": first})
        assert_no_errors(viewed)
        assert viewed.data["getVideoById"]["viewCount"] == 2
