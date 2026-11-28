"""
Journey: ``python -m src.scripts.migrate_legacy_user_data`` turns the global ``loved`` /
``lastViewTime`` of the pre-account catalogue into one admin's loved list and history.
Crosses the raw legacy documents, the library's collections and the live GraphQL path
other users keep using while the script has not run yet.
"""

from beanie import PydanticObjectId
import pytest

from src.features.accounts.user_model import Role
from src.features.catalog.video_model import VideoModel
from src.features.library.user_loved_model import UserLovedModel
from src.features.library.view_history_model import ViewHistoryModel
from tests.integration.graphql_documents import RECORD_VIDEO_VIEW, SET_VIDEO_LOVED
from tests.integration.helpers import assert_no_errors
from tests.integration.library.conftest import LEGACY_INDEXES

pytestmark = pytest.mark.integration


async def _loved(user_id: str) -> dict[str, float]:
    rows = await UserLovedModel.find({"user_id": PydanticObjectId(user_id)}).to_list()
    return {str(r.video_id): r.loved_at for r in rows}


async def _history(user_id: str) -> dict[str, float]:
    rows = await ViewHistoryModel.find({"user_id": PydanticObjectId(user_id)}).to_list()
    return {str(r.video_id): r.viewed_at for r in rows}


async def _loved_counts() -> dict[str, int]:
    docs = VideoModel.get_pymongo_collection().find({}, {"lovedCount": 1})
    return {str(d["_id"]): d.get("lovedCount", 0) async for d in docs}


async def _legacy_field_count() -> int:
    return await VideoModel.get_pymongo_collection().count_documents(
        {"$or": [{"loved": {"$exists": True}}, {"lastViewTime": {"$exists": True}}]}
    )


async def _index_names() -> set[str]:
    return set((await VideoModel.get_pymongo_collection().index_information()).keys())


async def test_legacy_marks_become_the_admins_and_the_old_fields_disappear(
    legacy_script, make_user, insert_legacy_video, create_legacy_indexes,
    execute_gql, act_as, integration_settings,
):
    """
    Given one admin, a plain user, a view history limit of 3,
      and legacy videos inserted through the raw collection, in different states:
        L: loved, never viewed; V: viewed, not loved; LV: loved and viewed;
        N: neither; plus four more viewed ones, so views exceed the limit;
      and the legacy indexes on loved / lastViewTime present
    And before the script runs, the plain user loves LV with setVideoLoved
    When the script runs
    Then it exits 0
    And the admin's loved rows are L and LV, LV's loved_at its lastViewTime and L's its lastModifyTime
    And the admin's history keeps only the 3 most recently viewed
    And LV's lovedCount is 2 and L's is 1
    And no video has a loved or lastViewTime field
    And the four legacy indexes are gone
    """
    integration_settings.library.view_history_limit = 3
    admin_id = await make_user("AppAdmin", Role.ADMIN)
    user_id = await make_user("viewer", Role.USER)
    l = await insert_legacy_video("L", loved=True, last_modify_time=50.0)
    v = await insert_legacy_video("V", last_view_time=500.0)
    lv = await insert_legacy_video("LV", loved=True, last_view_time=400.0)
    n = await insert_legacy_video("N")
    x1, x2, x3, x4 = [
        await insert_legacy_video(f"X{i}", last_view_time=t)
        for i, t in enumerate((100.0, 200.0, 300.0, 600.0), start=1)
    ]
    await create_legacy_indexes()
    await act_as(user_id, Role.USER)
    assert_no_errors(await execute_gql(SET_VIDEO_LOVED, {"videoId": lv, "loved": True}))

    assert await legacy_script() == 0

    assert await _loved(admin_id) == {l: 50.0, lv: 400.0}
    assert await _history(admin_id) == {x4: 600.0, v: 500.0, lv: 400.0}
    counts = await _loved_counts()
    assert (counts[lv], counts[l], counts[v], counts[n], counts[x1]) == (2, 1, 0, 0, 0)
    assert await _legacy_field_count() == 0
    assert not (await _index_names()) & LEGACY_INDEXES.keys()


async def test_running_again_reports_nothing_to_migrate_and_changes_nothing(
    legacy_script, make_user, insert_legacy_video, capsys,
):
    """
    Given a catalogue the script has already migrated
    When the script runs again
    Then it exits 0 and says there is nothing to migrate
    And the loved rows, history rows and lovedCounts are unchanged
    """
    admin_id = await make_user("AppAdmin", Role.ADMIN)
    await insert_legacy_video("L", loved=True, last_view_time=300.0)
    await insert_legacy_video("V", last_view_time=200.0)
    assert await legacy_script() == 0
    before = (await _loved(admin_id), await _history(admin_id), await _loved_counts())
    capsys.readouterr()

    assert await legacy_script() == 0

    assert "nothing to migrate" in capsys.readouterr().out.lower()
    assert (await _loved(admin_id), await _history(admin_id), await _loved_counts()) == before


async def test_a_newer_view_from_the_new_code_is_kept(
    legacy_script, make_user, insert_legacy_video, execute_gql, act_as,
):
    """
    Given a legacy video with lastViewTime 100
    And the admin watched it through the new code at a later time
    When the script runs
    Then the admin's history row for it keeps the later time
    """
    admin_id = await make_user("AppAdmin", Role.ADMIN)
    video_id = await insert_legacy_video("V", last_view_time=100.0)
    await act_as(admin_id, Role.ADMIN)
    assert_no_errors(await execute_gql(RECORD_VIDEO_VIEW, {"videoId": video_id}))
    watched_at = (await _history(admin_id))[video_id]

    assert await legacy_script() == 0

    assert watched_at > 100.0
    assert await _history(admin_id) == {video_id: watched_at}


async def test_named_target_must_be_an_admin(legacy_script, make_user, insert_legacy_video):
    """
    Given legacy data, an admin and a plain user
    When the script runs with --username naming the plain user
    Then it exits non-zero
    And the legacy fields are still there and no loved row was written
    """
    await make_user("AppAdmin", Role.ADMIN)
    await make_user("viewer", Role.USER)
    await insert_legacy_video("L", loved=True, last_view_time=100.0)

    assert await legacy_script("--username", "viewer") != 0

    assert await _legacy_field_count() == 1
    assert await UserLovedModel.count() == 0


async def test_no_admin_is_an_error_that_changes_nothing(legacy_script, make_user, insert_legacy_video, capsys):
    """
    Given legacy data and no admin
    When the script runs without --username
    Then it exits non-zero, telling the operator to run ensure-admin
    And the legacy fields are still there
    """
    await make_user("viewer", Role.USER)
    await insert_legacy_video("L", loved=True, last_view_time=100.0)

    assert await legacy_script() != 0

    assert "ensure-admin" in capsys.readouterr().err
    assert await _legacy_field_count() == 1


async def test_several_admins_require_naming_one(legacy_script, make_user, insert_legacy_video, capsys):
    """
    Given legacy data and two admins
    When the script runs without --username
    Then it exits non-zero, listing both admin usernames
    And the legacy fields are still there
    """
    await make_user("FirstAdmin", Role.ADMIN)
    await make_user("SecondAdmin", Role.ADMIN)
    await insert_legacy_video("L", loved=True, last_view_time=100.0)

    assert await legacy_script() != 0

    err = capsys.readouterr().err
    assert "FirstAdmin" in err and "SecondAdmin" in err
    assert await _legacy_field_count() == 1
