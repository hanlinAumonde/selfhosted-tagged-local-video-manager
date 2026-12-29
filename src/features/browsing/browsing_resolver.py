from typing import AsyncGenerator

from bson import ObjectId
import strawberry

from src.context import ContextEnum, get_context_value
from src.errors import InputValidationError
from src.logger import get_logger

from src.features.browsing.services.batch_operation_service import BatchOperationService
from src.features.browsing.services.browse_file_service import BrowseFileService
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.catalog.services.catalog_service import CatalogService
from src.features.catalog.services.series_service import SeriesService
from src.features.catalog.models.data_objects import SeriesPlacement
from src.features.browsing.models.data_objects import (
    BrowseEntry,
    DirectoryEntry,
    DirectorySearchCriteria,
    VideoEntry,
    DirectoryDeletionStrategy
)

from src.platform.storage.absolute_path import AbsolutePath
from src.platform.storage.resource_handler_service import ResourceHandlerService

from src.schema.types.pydantic_types.batch_operation_type import SeriesOperationInputModel, VideosBatchOperationInputModel
from src.schema.utils.validate_input import validate_input
from src.schema.types.search_type import DirectoryMetadataResult
from src.schema.types.video_type import Video
from src.schema.types.fileBrowse_type import (
    BatchOperationStatus,
    CreateDirectoryInput,
    DirectoryMutationResult,
    FileBrowseNode,
    RelativePathInput,
    SearchInDirectoryInput,
    VideosBatchOperationInput,
)

logger = get_logger("browsing_resolver")


async def resolve_browse_directory(input: RelativePathInput, info: strawberry.Info) -> list[FileBrowseNode]:
    """
    Resolve function to browse videos in a directory specified by a relative path.

    :param input: The relative path input to browse.
    :type input: RelativePathInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of file browse nodes in the specified directory.
    :rtype: list[FileBrowseNode]
    """
    validated_input = validate_input(input, logger, "RelativePathInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    entries = await browseFileService.get_node_list_in_directory(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        ),
        skipCache=validated_input.skipCache,
        recursiveCalculation=validated_input.recursiveCalculation
    )
    return await to_browse_nodes(entries, info)


async def resolve_list_subdirectories(input: RelativePathInput, info: strawberry.Info) -> list[str]:
    """
    Resolve function to name the folders one level below a path.

    Of the input only the path matters: nothing is calculated, so there is no cache to
    skip and nothing to recurse into.

    :param input: The path to list; none lists the categories.
    :type input: RelativePathInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The folder names, unique within the path.
    :rtype: list[str]
    """
    validated_input = validate_input(input, logger, "RelativePathInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    return await browseFileService.list_subdirectories(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        )
    )


async def resolve_search_in_directory(input: SearchInDirectoryInput, info: strawberry.Info) -> list[FileBrowseNode]:
    """
    Resolve function to search the catalogued videos under a directory and everything
    below it, by name, author and tags.

    Results are published as ``FileBrowseNode`` — the same shape ``browseDirectory``
    returns — so the frontend renders them through the table it already has, with every
    row action working as it does in an ordinary listing.

    :param input: The directory to search and the fields to match.
    :type input: SearchInDirectoryInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of file browse nodes matching the search.
    :rtype: list[FileBrowseNode]
    """
    validated_input = validate_input(input, logger, "SearchInDirectoryInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    entries = await browseFileService.search_videos_in_directory(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.path.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        ),
        DirectorySearchCriteria(
            name=validated_input.name.keyWord,
            author=validated_input.author.keyWord,
            tags=validated_input.tags,
        )
    )
    return await to_browse_nodes(entries, info)


async def resolve_directory_metadata(input: RelativePathInput, info: strawberry.Info) -> DirectoryMetadataResult:
    """
    Resolve function to get metadata of a directory specified by a relative path.

    :param input: The relative path input of the directory.
    :type input: RelativePathInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Directory metadata result containing total size and last modified time.
    :rtype: DirectoryMetadataResult
    """
    validated_input = validate_input(input, logger, "RelativePathInput")
    
    abs_path = AbsolutePath.from_relative_path(
        parsedPath=validated_input.parsedPath,
        handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
        settings=get_context_value(info, ContextEnum.SETTINGS)
    )
    if abs_path.is_root_level() or abs_path.is_category_level():
        return DirectoryMetadataResult(
            totalSize=0.0,
            lastModifiedTime=0.0
        )
    dirMetadataService: DirMetadataService = get_context_value(info, ContextEnum.DIR_METADATA_SERVICE)
    size, last_update_time = await dirMetadataService.calculate_directory_metadata(
        abs_path,
        skipCache=True,
        recursiveCalculation=True
    )

    return DirectoryMetadataResult(
        totalSize=size,
        lastModifiedTime=last_update_time
    )


async def resolve_create_directory(input: CreateDirectoryInput, info: strawberry.Info) -> DirectoryMutationResult:
    """
    Resolve function to create a directory inside the directory being browsed.

    :param input: Input containing the parent directory path and the new folder name.
    :type input: CreateDirectoryInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: DirectoryMutationResult naming the directory that now exists.
    :rtype: DirectoryMutationResult
    """
    validated_input = validate_input(input, logger, "CreateDirectoryInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    db_path = await browseFileService.create_directory(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.parentPath.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        ),
        validated_input.name
    )
    return DirectoryMutationResult(success=True, name=validated_input.name, path=db_path)


async def resolve_batch_operations(input: VideosBatchOperationInput,
                                   update: bool,
                                   info: strawberry.Info) -> AsyncGenerator[BatchOperationStatus, None]:
    """
    Resolve function to batch update or delete videos based on provided video IDs or directory path.

    :param input: Input containing video IDs or relative path for batch operation.
    :type input: VideosBatchOperationInput
    :param update: True to update the selected videos, False to delete them.
    :type update: bool
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: An asynchronous generator yielding the status of the batch update operation.
    :rtype: AsyncGenerator[BatchOperationStatus, None]
    """
    validated_input = validate_input(input, logger, "VideosBatchOperationInput")

    dir_path = AbsolutePath.from_relative_path(
        parsedPath=validated_input.relativePath.parsedPath,
        handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
        settings=get_context_value(info, ContextEnum.SETTINGS)
    )
    category = dir_path.category

    series_operation = validated_input.seriesOperation
    by_ids = validated_input.videoIds is not None and len(validated_input.videoIds) > 0

    directory_deletion = _resolve_directory_deletion(
        validated_input.directoryDeletion, update=update, by_ids=by_ids, dir_path=dir_path
    )

    if series_operation is not None:
        if not update:
            raise InputValidationError(field="seriesOperation", issue="Series operation is only allowed in batch update, not delete")
        if not by_ids:
            raise InputValidationError(field="seriesOperation", issue="Series operation requires an explicit videoIds list")
        if not series_operation.clear:
            if not series_operation.name:
                raise InputValidationError(field="seriesOperation", issue="Series name is required when clear is false")
            orders_ids = {entry.videoId for entry in series_operation.orders}
            selected_ids = set(validated_input.videoIds)
            if orders_ids != selected_ids:
                raise InputValidationError(field="seriesOperation", issue="Series orders must cover exactly the selected video IDs")
    
    batchOperationService: BatchOperationService = get_context_value(info, ContextEnum.BATCH_OPERATION_SERVICE)
    if by_ids:
        catalog_service = get_context_value(info, ContextEnum.CATALOG_SERVICE)
        async for status in _batch_operation_by_ids(
            input=validated_input,  
            update=update, 
            batch_service=batchOperationService,
            catalog_service=catalog_service,
            category=category, 
            series_operation=series_operation, 
            dir_path=dir_path  # here dir_path is only used to update directory metadata after deleting videos by ID
        ):
            yield status
    else:
        # By directory path — expand virtual paths to real mounted paths, collect all entries
        category_path_pairs = _expand_directory_path(dir_path, info)
        browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)

        async for status in _batch_operation_by_dir_path(
            input=validated_input,
            dir_path=dir_path,
            update=update,
            category_path_pairs=category_path_pairs,
            batch_service=batchOperationService,
            browse_service=browseFileService,
            category=category,
            directory_deletion=directory_deletion
        ):
            yield status


#-------------------------------------------------------------------------------------------------
#------------------------------- Helpers ---------------------------------------------------------
#-------------------------------------------------------------------------------------------------

async def _batch_operation_by_ids(
        input: VideosBatchOperationInputModel,
        update: bool,
        batch_service: BatchOperationService,
        catalog_service: CatalogService,
        category: str,
        series_operation: SeriesOperationInputModel,
        dir_path: AbsolutePath
) -> AsyncGenerator[BatchOperationStatus, None]:
    await catalog_service.assert_videos_unlocked(input.videoIds)

    if update:
        async for status in batch_service.batch_update(
            category=category,
            videoIDs=input.videoIds,
            fileEntries=None,
            author=input.author,
            tagsOperation=input.tagsOperation,
            seriesOperation=series_operation,
        ):
            yield BatchOperationStatus.from_service(status)
    else:
        async for status in batch_service.batch_delete(
            dir_path=dir_path,
            videoIds=input.videoIds,
            fileEntries=None
        ):
            yield BatchOperationStatus.from_service(status)
    return

async def _batch_operation_by_dir_path(
        input: VideosBatchOperationInputModel,
        dir_path: str,
        category_path_pairs: list[tuple[str, AbsolutePath]],
        batch_service: BatchOperationService,
        browse_service: BrowseFileService,
        update: bool,
        category: str,
        directory_deletion: DirectoryDeletionStrategy

) -> AsyncGenerator[BatchOperationStatus, None]:
    all_entries = []
    for cat, abs_path in category_path_pairs:
        entries = await browse_service.get_all_video_entries_in_directory(
            abs_path.FS_format_path(),
            cat
        )
        if entries:
            all_entries.extend(entries)
            yield BatchOperationStatus.from_service(batch_service.constructBatchOperationStatus(
                status=f"Scanning '{abs_path.get_path()}' — {len(all_entries)} videos found so far"
            ))

    yield BatchOperationStatus.from_service(batch_service.constructBatchOperationStatus(
        status=f"Found {len(all_entries)} video entries in '{input.relativePath.relativePath}'"
    ))

    if update:
        async for status in batch_service.batch_update(
            category=category,
            videoIDs=None,
            fileEntries=all_entries,
            author=input.author,
            tagsOperation=input.tagsOperation,
        ):
            yield BatchOperationStatus.from_service(status)
    else:
        async for status in batch_service.batch_delete(
            dir_path=dir_path,
            videoIds=None,
            fileEntries=all_entries,
            directoryDeletion=directory_deletion,
        ):
            yield BatchOperationStatus.from_service(status)


def _resolve_directory_deletion(requested: DirectoryDeletionStrategy | None,
                                update: bool,
                                by_ids: bool,
                                dir_path: AbsolutePath) -> DirectoryDeletionStrategy | None:
    """
    Decide what the request is asking of the directory itself.

    Deleting by directory is always a "Delete all" on a folder, so it always gets an
    answer; a client that names none means the folder stays, which is what the menu item
    did before the choice existed. Everything else must not carry one at all — an update
    never removes a folder, and a request that names videos is not about a folder.

    :param requested: The strategy the client sent, if any.
    :type requested: DirectoryDeletionStrategy | None
    :param update: Whether this is a batch update rather than a batch delete.
    :type update: bool
    :param by_ids: Whether the request names videos rather than a directory.
    :type by_ids: bool
    :param dir_path: The path the request is about.
    :type dir_path: AbsolutePath
    :return: The strategy to hand the service, or None when the folder is not in play.
    :rtype: DirectoryDeletionStrategy | None
    :raises InputValidationError: If a strategy was sent where it means nothing.
    """
    if update or by_ids:
        if requested is not None:
            raise InputValidationError(
                field="directoryDeletion",
                issue="a deletion strategy only applies when deleting by directory",
            )
        return None

    if dir_path.is_root_level() or dir_path.is_category_level():
        if requested is not None:
            raise InputValidationError(
                field="directoryDeletion",
                issue="only a directory on the storage can be deleted",
            )
        return None

    return requested or DirectoryDeletionStrategy.KeepFolder


def _expand_directory_path(dir_path: AbsolutePath, info: strawberry.Info) -> list[tuple[str, AbsolutePath]]:
    """
    Expand a virtual directory path (root/category level) into real mounted paths.

    :param dir_path: The virtual directory path to expand
    :type dir_path: AbsolutePath
    :return: A list of tuples containing the category and the corresponding absolute path
    :rtype: list[tuple[str, AbsolutePath]]
    """
    resourceHandlerService: ResourceHandlerService = get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE)
    settings = get_context_value(info, ContextEnum.SETTINGS)
    if dir_path.is_root_level():
        return [
            (cat, AbsolutePath.from_relative_path(
                    parsedPath=(cat, pn, None),
                    handlerService=resourceHandlerService,
                    settings=settings
            ))
            for cat in resourceHandlerService.get_all_categories()
            for pn in resourceHandlerService.get_pseudo_names(cat)
        ]
    elif dir_path.is_category_level():
        category = dir_path.category
        return [
            (category, AbsolutePath.from_relative_path(
                parsedPath=(category, pn, None),
                handlerService=resourceHandlerService,
                settings=settings
            ))
            for pn in resourceHandlerService.get_pseudo_names(category)
        ]
    else:
        return [(dir_path.category, dir_path)]


async def to_browse_nodes(entries: list[BrowseEntry], info: strawberry.Info) -> list[FileBrowseNode]:
    """
    Present a listing, resolving the series position of every video row in one lookup.

    :param entries: The listing, in the order it is shown.
    :type entries: list[BrowseEntry]
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: list[FileBrowseNode]
    """
    documents = [e.document for e in entries if isinstance(e, VideoEntry)]
    positions = await SeriesService.positions_of(documents)
    return [await to_browse_node(entry, positions) for entry in entries]


async def to_browse_node(
    entry: BrowseEntry, positions: dict[str, SeriesPlacement]
) -> FileBrowseNode:
    """
    Present one directory-listing entry as the GraphQL node the frontend consumes.

    The schema models both rows as a ``Video``, so a directory is given a throwaway
    ObjectId to satisfy the non-null ``id`` field. That is a quirk of this transport and
    stays here: the browse service deals in directories and documents, and has no reason
    to mint identifiers for things that do not have one.

    :param entry: A directory or video row produced by ``BrowseFileService``.
    :type entry: BrowseEntry
    :param positions: Series placements for the listing's videos, keyed by video id.
    :type positions: dict[str, SeriesPlacement]
    :return: The node in its published shape.
    :rtype: FileBrowseNode
    """
    if isinstance(entry, DirectoryEntry):
        return FileBrowseNode(
            node=Video.create_new(
                id=strawberry.ID(str(ObjectId())),
                name=entry.name,
                isDir=True,
                lastModifyTime=entry.last_modify_time,
                size=entry.size,
            )
        )
    
    return FileBrowseNode(
        node=Video.from_mongoDB(
            entry.document,
            isLocked=entry.is_locked,
            # Empty means "in the directory that was asked about", which is every row of
            # an ordinary listing — published as null rather than as an empty string.
            relativePath=entry.relative_dir or None,
            series=positions.get(str(entry.document.id)),
        )
    )
