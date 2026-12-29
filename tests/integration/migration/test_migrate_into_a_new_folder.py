"""Moving videos into a folder made while choosing the target directory.

The folder holds no video when it is chosen, so nothing but the choice itself lists it:
the listing, the creation and the migration have to agree on the same place.
"""

from pathlib import Path

from tests.integration.graphql_documents import CREATE_DIRECTORY, LIST_SUBDIRECTORIES
from tests.integration.helpers import (
    assert_no_errors,
    browse_nodes,
    discover_videos,
    make_browse_input,
    update_video,
)
from tests.integration.migration.conftest import SOURCE_DIR, TARGET_DIR


async def _subdirectories(execute_gql, relative_path: str) -> list[str]:
    result = await execute_gql(LIST_SUBDIRECTORIES, {"input": make_browse_input(relative_path)})
    assert_no_errors(result)
    return sorted(result.data["listSubdirectories"])


async def test_videos_move_into_a_folder_created_while_choosing_the_target(
    execute_gql, create_migration, drain_queue, target_resource_dir: Path,
):
    """
    Given alpha.mp4 by "Ann" and drama/charlie.mp4 without an author, discovered by browsing
    And a target mount holding only the empty folder "archive"
    When its sub-directories are listed
    Then "archive" is offered
    When a folder "@new" is created there and the sub-directories are listed again
    Then "@new" is offered too
    When both videos are migrated into "@new"
    Then both files are on the storage there
    And the file browser lists "@new", and in it exactly the two videos, "alpha" still by "Ann"
    """
    (target_resource_dir / "archive").mkdir()
    ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
    await update_video(execute_gql, ids["alpha"], author="Ann")
    assert await _subdirectories(execute_gql, TARGET_DIR) == ["archive"]

    created = await execute_gql(CREATE_DIRECTORY, {"input": {
        "parentPath": make_browse_input(TARGET_DIR), "name": "@new",
    }})
    assert_no_errors(created)
    assert await _subdirectories(execute_gql, TARGET_DIR) == ["@new", "archive"]

    await create_migration(ids["alpha"], ids["charlie"], target_dir=f"{TARGET_DIR}/@new")
    await drain_queue()

    assert sorted(p.name for p in (target_resource_dir / "@new").iterdir()) == ["alpha.mp4", "charlie.mp4"]
    assert list(await browse_nodes(execute_gql, TARGET_DIR)) == ["@new"]
    moved = await browse_nodes(execute_gql, f"{TARGET_DIR}/@new")
    assert {name: node["author"] for name, node in moved.items()} == {"alpha": "Ann", "charlie": "Unknown"}
