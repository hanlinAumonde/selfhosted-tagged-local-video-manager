"""
Behaviour specification — ``LocalFSResourceHandler.list_subdirectories``.

Choosing a directory needs the names of its sub-directories and nothing else, so this
listing reads no size or mtime: on a mount where every stat is a round-trip, a directory
holding thousands of files would otherwise pay for each of them.
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


async def test_only_the_names_of_sub_directories_are_returned(
    local_handler, local_resource_dir: Path,
):
    """
    Given a directory holding two videos, a text file and the folders "subdir" and "drama"
    When its sub-directories are listed
    Then exactly "subdir" and "drama" are returned
    """
    (local_resource_dir / "drama").mkdir()

    names = await local_handler.list_subdirectories(str(local_resource_dir))

    assert sorted(names) == ["drama", "subdir"]


async def test_an_empty_directory_has_no_sub_directories(
    local_handler, local_resource_dir: Path,
):
    """
    Given a directory holding nothing
    When its sub-directories are listed
    Then the result is empty
    """
    assert await local_handler.list_subdirectories(
        str(local_resource_dir / "subdir" / "empty")
    ) == []


async def test_a_missing_directory_is_an_error(local_handler, local_resource_dir: Path):
    """
    Given a path nothing exists at
    When its sub-directories are listed
    Then FileNotFoundError is raised, rather than an empty listing
    """
    with pytest.raises(FileNotFoundError):
        await local_handler.list_subdirectories(str(local_resource_dir / "missing"))
