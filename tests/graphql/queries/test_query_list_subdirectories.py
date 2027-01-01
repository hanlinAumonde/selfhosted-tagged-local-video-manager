"""Tests for the ``listSubdirectories`` query."""

import pytest

from tests.graphql.helpers import (
    LIST_SUBDIRECTORIES,
    assert_error_contains,
    assert_no_errors,
    make_relative_path_input,
)

pytestmark = pytest.mark.query


async def test_the_names_of_the_sub_directories_are_published(
    execute_gql, init_db, mock_browse_file_service,
):
    """
    Given a mount whose sub-directories are "action" and "drama"
    When listSubdirectories is queried for it
    Then it returns those two names
    And the service was asked about exactly that mount
    """
    mock_browse_file_service.list_subdirectories.return_value = ["action", "drama"]

    result = await execute_gql(
        LIST_SUBDIRECTORIES, {"input": make_relative_path_input("Test-category/Test-resource")}
    )

    assert_no_errors(result)
    assert result.data["listSubdirectories"] == ["action", "drama"]
    path = mock_browse_file_service.list_subdirectories.await_args.args[0]
    assert path.DB_format_path() == "Test-category/Test-resource"


async def test_a_path_escaping_its_mount_is_rejected(
    execute_gql, init_db, mock_browse_file_service,
):
    """
    Given a path that climbs out of its mount
    When listSubdirectories is queried for it
    Then it fails validation, and the service is never asked
    """
    result = await execute_gql(
        LIST_SUBDIRECTORIES,
        {"input": make_relative_path_input("Test-category/Test-resource/../..")},
    )

    assert_error_contains(result, "RelativePathInput")
    mock_browse_file_service.list_subdirectories.assert_not_awaited()
