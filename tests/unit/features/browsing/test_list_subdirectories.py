"""
Behaviour specification — listing the folders a migration could move files into.

Unlike browsing, this is a pure read: it names what is on the storage, whether or not it
holds a video, and leaves the catalogue and the directory metadata alone. What it holds
back is what nobody would choose — system folders — and what would swallow the files: a
folder a user deleted stays hidden in the browser even after videos are moved into it.
"""

from pathlib import Path

import pytest

from src.config import Settings
from src.errors import FileBrowseError, InputValidationError
from src.features.browsing.models.dir_metadata_model import DirMetadataModel
from src.features.browsing.services.browse_file_service import DirectoryEntry
from src.features.catalog.models.video_model import VideoModel
from src.platform.storage.absolute_path import AbsolutePath

pytestmark = pytest.mark.unit

CATEGORY = "Test-category"
MOUNT = f"{CATEGORY}/Test-resource"


@pytest.fixture
def path_of(local_resource_handler_service, fs_settings: Settings):
    """Resolve what a request names: nothing, a category, a mount, or a folder below it."""
    def _path(pseudo_name: str | None = None, sub_path: str | None = None) -> AbsolutePath:
        return AbsolutePath.from_relative_path(
            parsedPath=(CATEGORY, pseudo_name, sub_path),
            handlerService=local_resource_handler_service,
            settings=fs_settings,
        )
    return _path


@pytest.fixture
def mount(path_of) -> AbsolutePath:
    return path_of("Test-resource")


# -----------------------------------------------------------------------
# ------------------------------ Levels ----------------------------------
# -----------------------------------------------------------------------

async def test_the_root_lists_categories_and_a_category_lists_its_mounts(
    browse_svc, init_db, path_of,
):
    """
    Given one category "Test-category" with one mount "Test-resource"
    When the root and then the category are listed
    Then they name the category and the mount
    """
    root = AbsolutePath.from_relative_path(parsedPath=None)

    assert await browse_svc.list_subdirectories(root) == ["Test-category"]
    assert await browse_svc.list_subdirectories(path_of()) == ["Test-resource"]


async def test_folders_without_any_video_are_listed(
    browse_svc, init_db, mount, path_of, local_resource_dir: Path,
):
    """
    Given a mount holding "subdir" with a video and "docs" with only a text file
    And "subdir" holding the empty folder "empty"
    When the mount and "subdir" are listed
    Then "docs", "subdir" and "empty" are all there
    """
    (local_resource_dir / "docs").mkdir()
    (local_resource_dir / "docs" / "readme.txt").write_text("no videos here")

    assert sorted(await browse_svc.list_subdirectories(mount)) == ["docs", "subdir"]
    assert await browse_svc.list_subdirectories(path_of("Test-resource", "/subdir")) == ["empty"]


async def test_listing_changes_nothing_in_the_database(browse_svc, init_db, ffmpeg_svc, mount):
    """
    Given a mount holding videos the catalogue has never seen
    When its sub-directories are listed
    Then no video is catalogued, no duration is probed and no directory metadata is stored
    """
    await browse_svc.list_subdirectories(mount)

    assert await VideoModel.find_all().count() == 0
    assert await DirMetadataModel.find_all().count() == 0
    ffmpeg_svc.get_video_duration.assert_not_awaited()


async def test_an_unreadable_directory_is_reported(browse_svc, init_db, path_of):
    """
    Given a path below the mount that no longer exists
    When its sub-directories are listed
    Then FileBrowseError is raised
    """
    with pytest.raises(FileBrowseError):
        await browse_svc.list_subdirectories(path_of("Test-resource", "/missing"))


# -----------------------------------------------------------------------
# --------------------------- What is hidden -----------------------------
# -----------------------------------------------------------------------

async def test_a_folder_a_user_deleted_is_not_listed(browse_svc, init_db, dir_meta_svc, mount):
    """
    Given "subdir", still on the storage, marked as deleted by a user
    When the mount is listed
    Then "subdir" is not there
    """
    await dir_meta_svc.mark_user_deleted(CATEGORY, f"{MOUNT}/subdir")

    assert await browse_svc.list_subdirectories(mount) == []


async def test_a_hidden_prefix_hides_a_folder_unless_it_is_an_exception(
    browse_svc, init_db, mount, local_resource_dir: Path, fs_settings: Settings,
):
    """
    Given the folders ".cache", "$temp", "@music", "@photos" and "subdir"
    When the mount is listed with no exception configured
    Then only "subdir" is there
    When "@Music" is configured as an exception
    Then "@music" is listed too, and "@photos" is still hidden
    """
    for name in (".cache", "$temp", "@music", "@photos"):
        (local_resource_dir / name).mkdir()

    assert await browse_svc.list_subdirectories(mount) == ["subdir"]

    fs_settings.hidden_directory_exceptions = ["@Music"]
    assert sorted(await browse_svc.list_subdirectories(mount)) == ["@music", "subdir"]


async def test_a_folder_a_user_created_is_listed_despite_its_prefix(
    browse_svc, init_db, mount,
):
    """
    Given "@music" created through the application
    When the mount is listed
    Then "@music" is there without any configuration
    """
    await browse_svc.create_directory(mount, "@music")

    assert sorted(await browse_svc.list_subdirectories(mount)) == ["@music", "subdir"]


async def test_a_system_folder_is_never_listed(
    browse_svc, init_db, dir_meta_svc, mount, local_resource_dir: Path, fs_settings: Settings,
):
    """
    Given "$Recycle.Bin", "lost+found" and "@eaDir" on the storage
    And "@eaDir" configured as an exception, and "lost+found" marked as created by a user
    When the mount is listed
    Then none of the three is there, whatever the letter case of its name
    """
    for name in ("$Recycle.Bin", "lost+found", "@eaDir"):
        (local_resource_dir / name).mkdir()
    fs_settings.hidden_directory_exceptions = ["@eaDir"]
    await dir_meta_svc.mark_user_created(CATEGORY, f"{MOUNT}/lost+found")

    assert await browse_svc.list_subdirectories(mount) == ["subdir"]


def test_no_exception_is_configured_by_default():
    """
    Given settings that say nothing about hidden folders
    When they are loaded
    Then there is no exception
    """
    assert Settings().hidden_directory_exceptions == []


async def test_the_file_browser_does_not_apply_the_rule(
    browse_svc, init_db, mount, local_resource_dir: Path,
):
    """
    Given "@music" holding a video
    When the mount is opened in the file browser
    Then "@music" is still listed
    """
    (local_resource_dir / "@music").mkdir()
    (local_resource_dir / "@music" / "clip.mp4").write_bytes(b"m" * 50)

    entries = await browse_svc.get_node_list_in_directory(mount)

    assert sorted(e.name for e in entries if isinstance(e, DirectoryEntry)) == ["@music", "subdir"]


# -----------------------------------------------------------------------
# ----------------------------- Creating ---------------------------------
# -----------------------------------------------------------------------

@pytest.mark.parametrize("name", ["@eaDir", "System volume information", " lost+found "])
async def test_a_system_folder_name_cannot_be_created(
    browse_svc, init_db, mount, local_resource_dir: Path, name: str,
):
    """
    Given a name the system reserves, in any letter case and padding
    When a user creates a folder with it
    Then it is refused, and nothing appears on the storage
    """
    with pytest.raises(InputValidationError):
        await browse_svc.create_directory(mount, name)

    assert sorted(p.name for p in local_resource_dir.iterdir() if p.is_dir()) == ["subdir"]
