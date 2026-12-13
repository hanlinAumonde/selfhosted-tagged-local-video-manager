from dataclasses import dataclass, field
from enum import Enum

from beanie import UpdateResponse
from bson import ObjectId

from src.config import Settings
from src.constants.catalog import UNKNOWN_AUTHOR
from src.features.catalog.series_model import SeriesModel
from src.features.catalog.series_service import SeriesService
from src.features.catalog.video_model import VideoModel
from src.features.catalog.video_tag_model import VideoTagModel
from src.features.library.library_service import LibraryService
from src.errors import DatabaseOperationError, InputValidationError, VideoNotFoundError
from src.logger import get_logger
from src.schema.types.pydantic_types.batch_operation_type import SeriesOrderEntryInputModel
from src.features.browsing.dir_metadata_service import DirMetadataService
from src.platform.media.ffmpeg_service import FFmpegService
from src.platform.storage.absolute_path import AbsolutePath
from src.platform.storage.resource_handler_service import ResourceHandlerService
from src.features.catalog.tag_operation_service import TagOperationService
from src.platform.jobs.path_locks import PathLockRegistry
from src.schema.types.pydantic_types.video_type import UpdateVideoMetadataInputModel

logger = get_logger("catalog_service")


class VideoSortOption(str, Enum):
    """How a result page is ordered. Published over GraphQL as-is."""
    LastUpdate = "LastUpdate"
    MostViewed = "MostViewed"
    MostLoved = "MostLoved"
    Longest = "Longest"


class AuthorSortOption(str, Enum):
    """How a page of authors is ordered. Published over GraphQL as-is."""
    LastUpdate = "LastUpdate"
    Name = "Name"


class SearchField(str, Enum):
    """Which field an autocomplete request is about."""
    Name = "Name"
    Author = "Author"
    Tag = "Tag"


_DEFAULT_SORT = [("lastModifyTime", -1)]

#: Sort specification per option. Anything unrecognised falls back to newest on disk.
_SORT_BY_OPTION = {
    VideoSortOption.LastUpdate.value: _DEFAULT_SORT,
    VideoSortOption.MostViewed.value: [("viewCount", -1), ("lastModifyTime", -1)],
    VideoSortOption.MostLoved.value: [("lovedCount", -1), ("lastModifyTime", -1)],
    VideoSortOption.Longest.value: [("duration", -1)],
}

#: Author values that credit nobody.
_NO_AUTHOR = (None, "", UNKNOWN_AUTHOR)


@dataclass(slots=True)
class VideoSearchCriteria:
    """
    What a caller is asking for.

    Page size is decided by the caller rather than here, because it depends on which
    surface is asking — the homepage rails show fewer than the search page.
    """
    page_number: int
    page_size: int
    title_keyword: str | None = None
    author: str | None = None
    tags: list[str] = field(default_factory=list)
    sort_by: str = VideoSortOption.LastUpdate.value


@dataclass(slots=True)
class VideoSearchPage:
    """
    One page of results.

    ``locked_paths`` is resolved once for the whole page rather than per video, so callers
    can mark every row without an extra query each.
    """
    videos: list[VideoModel]
    locked_paths: set[str]
    total_count: int
    page_size: int
    page_number: int


@dataclass(slots=True)
class AuthorSummary:
    """An author as the search lists them: the name, and how many videos carry it."""
    name: str
    video_count: int


@dataclass(slots=True)
class AuthorSearchPage:
    """One page of authors."""
    authors: list[AuthorSummary]
    total_count: int
    page_size: int
    page_number: int


@dataclass(slots=True)
class RelatedTag:
    """A tag to narrow a search with, and how many videos would be left."""
    name: str
    count: int


@dataclass(slots=True)
class RandomPicks:
    """
    One random batch for the homepage. Like ``VideoSearchPage``, ``locked_paths`` covers
    the whole batch in one query.
    """
    videos: list[VideoModel]
    locked_paths: set[str]


class CatalogService:
    """
    Everything that reads or writes the video catalogue.

    Owns the queries that used to sit inline in the GraphQL resolvers, so the same
    behaviour is reachable from the REST router, a background task, or a test that never
    builds a schema.
    """

    def __init__(
        self,
        settings: Settings,
        tag_operation_service: TagOperationService,
        dir_metadata_service: DirMetadataService,
        resource_handler_service: ResourceHandlerService,
        ffmpeg_service: FFmpegService,
        path_locks: PathLockRegistry,
        series_service: SeriesService,
        library_service: LibraryService,
    ):
        self.settings = settings
        self.seriesService = series_service
        self.libraryService = library_service
        self.tagOperationService = tag_operation_service
        self.dirMetadataService = dir_metadata_service
        self.resourceHandlerService = resource_handler_service
        self.ffmpegService = ffmpeg_service
        self.pathLocks = path_locks

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    async def search_videos(self, criteria: VideoSearchCriteria) -> VideoSearchPage:
        """
        Run a paged search, backfilling any duration that was never resolved.

        Categories no longer present in the configuration are excluded, so unmounting a
        directory stops surfacing its videos without needing the records deleted.

        :param criteria: The filters, ordering and page to fetch.
        :type criteria: VideoSearchCriteria
        :return: The page, with the locked paths of every row it contains.
        :rtype: VideoSearchPage
        :raises DatabaseOperationError: If the query itself fails.
        """
        return await self._video_page(
            "video search",
            self._search_filters(criteria.title_keyword, criteria.author, criteria.tags),
            criteria.sort_by, criteria.page_number, criteria.page_size,
        )

    async def author_videos(
        self, author: str, sort_by: str, page_number: int, page_size: int,
    ) -> VideoSearchPage:
        """
        One page of the videos credited to exactly this author.

        Unlike the author filter of ``search_videos``, which matches part of a name, the
        whole name has to match, case included.

        :param author: The author's name. The placeholder for "nobody" has no videos.
        :type author: str
        :param sort_by: A ``VideoSortOption`` value.
        :type sort_by: str
        :param page_number: 1-based page to read.
        :type page_number: int
        :param page_size: Videos per page.
        :type page_size: int
        :return: The page; empty when nobody has that name.
        :rtype: VideoSearchPage
        :raises DatabaseOperationError: If the query itself fails.
        """
        if author in _NO_AUTHOR:
            return VideoSearchPage(
                videos=[], locked_paths=set(), total_count=0,
                page_size=page_size, page_number=page_number,
            )
        filters = {**self._search_filters(), "author": author}
        return await self._video_page("author videos", filters, sort_by, page_number, page_size)

    async def search_authors(
        self, keyword: str, sort_by: str, page_number: int, page_size: int,
    ) -> AuthorSearchPage:
        """
        One page of the authors whose name contains the keyword, case-insensitively.

        :param keyword: Part of a name, its regex metacharacters already escaped.
        :type keyword: str
        :param sort_by: An ``AuthorSortOption`` value.
        :type sort_by: str
        :param page_number: 1-based page to read.
        :type page_number: int
        :param page_size: Authors per page.
        :type page_size: int
        :return: The page, each author with the number of videos carrying their name.
        :rtype: AuthorSearchPage
        :raises DatabaseOperationError: If the aggregation fails.
        """
        # The name breaks every tie, so an author is never on two pages or on none.
        if sort_by == AuthorSortOption.Name.value:
            sort = {"nameKey": 1, "_id": 1}
        else:
            sort = {"lastModifyTime": -1, "_id": 1}

        pipeline = [
            {"$match": {
                **self._search_filters(),
                "author": {"$regex": keyword, "$options": "i", "$nin": list(_NO_AUTHOR)},
            }},
            {"$group": {
                "_id": "$author",
                "videoCount": {"$sum": 1},
                "lastModifyTime": {"$max": "$lastModifyTime"},
            }},
            # Not a case-insensitive collation: that would apply to the $group as well
            # and merge authors whose names differ only by case.
            {"$addFields": {"nameKey": {"$toLower": "$_id"}}},
            {"$facet": {
                "rows": [{"$sort": sort}, {"$skip": (page_number - 1) * page_size}, {"$limit": page_size}],
                "total": [{"$count": "count"}],
            }},
        ]
        try:
            [found] = await VideoModel.aggregate(pipeline).to_list()
        except Exception as e:
            logger.exception(f"Database operation error during author search: {e}")
            raise DatabaseOperationError(
                operation="author search", details=f"Keyword-{keyword}, Sort-{sort_by}, Page-{page_number}",
            )

        return AuthorSearchPage(
            authors=[AuthorSummary(name=r["_id"], video_count=r["videoCount"]) for r in found["rows"]],
            total_count=found["total"][0]["count"] if found["total"] else 0,
            page_size=page_size,
            page_number=page_number,
        )

    async def related_tags(
        self,
        limit: int,
        title_keyword: str | None = None,
        author: str | None = None,
        tags: list[str] | None = None,
    ) -> list[RelatedTag]:
        """
        The most common other tags among the videos a search with these filters finds.

        :param limit: The most tags to return.
        :type limit: int
        :param title_keyword: As in ``search_videos``.
        :type title_keyword: str | None
        :param author: As in ``search_videos``.
        :type author: str | None
        :param tags: As in ``search_videos``; these are left out of the answer.
        :type tags: list[str] | None
        :return: The tags, most common first, then by name; each count is what the search
            finds once that tag is added.
        :rtype: list[RelatedTag]
        :raises DatabaseOperationError: If the aggregation fails.
        """
        chosen = tags or []
        pipeline = [
            {"$match": self._search_filters(title_keyword, author, chosen)},
            {"$unwind": "$tags"},
            {"$match": {"tags": {"$nin": chosen}}},
            {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
            {"$sort": {"count": -1, "_id": 1}},
            {"$limit": limit},
        ]
        try:
            rows = await VideoModel.aggregate(pipeline).to_list()
        except Exception as e:
            logger.exception(f"Database operation error during related tags: {e}")
            raise DatabaseOperationError(
                operation="related tags", details=f"Title-{title_keyword}, Author-{author}, Tags-{chosen}",
            )
        return [RelatedTag(name=row["_id"], count=row["count"]) for row in rows]

    def _search_filters(
        self, title_keyword: str | None = None, author: str | None = None, tags: list[str] | None = None,
    ) -> dict:
        """What a video search matches on; with no arguments, every video still mounted."""
        filters: dict = {"category": {"$in": self.settings.get_valid_categories()}}
        if title_keyword:
            filters["name"] = {"$regex": title_keyword, "$options": "i"}
        if author:
            filters["author"] = {"$regex": author, "$options": "i"}
        if tags:
            filters["tags"] = {"$all": tags}
        return filters

    async def _video_page(
        self, operation: str, filters: dict, sort_by: str, page_number: int, page_size: int,
    ) -> VideoSearchPage:
        sort_criteria = _SORT_BY_OPTION.get(sort_by, _DEFAULT_SORT)
        skip = (page_number - 1) * page_size

        try:
            query = VideoModel.find(filters)
            total_count = await query.count()
            videos = await query.sort(sort_criteria).skip(skip).limit(page_size).to_list()
        except Exception as e:
            logger.exception(f"Database operation error during {operation}: {e}")
            raise DatabaseOperationError(
                operation=operation,
                details=f"Filters-{filters}, Sort-{sort_criteria}, Skip-{skip}, Limit-{page_size}",
            )

        for video in videos:
            await self._ensure_duration(video)

        return VideoSearchPage(
            videos=videos,
            locked_paths=await self.pathLocks.locked_paths(v.path for v in videos),
            total_count=total_count,
            page_size=page_size,
            page_number=page_number,
        )

    async def random_videos(self, tags: list[str], size: int) -> RandomPicks:
        """
        Draw a random batch from the candidate pool, backfilling any missing duration.

        Without tags the pool is every video in a valid category. With tags it is every
        such video carrying any of them, ranked by how many of the tags it carries, so
        full matches come first and fewer shared tags fill later slots; each group is in
        random order.

        :param tags: The pick tags. Empty means the whole catalogue.
        :type tags: list[str]
        :param size: The most videos to return.
        :type size: int
        :return: The batch, with the locked paths of every video it contains.
        :rtype: RandomPicks
        :raises DatabaseOperationError: If the aggregation fails.
        """
        valid_categories = self.settings.get_valid_categories()
        if not valid_categories:
            return RandomPicks(videos=[], locked_paths=set())

        match: dict = {"category": {"$in": valid_categories}}
        if not tags:
            pipeline = [{"$match": match}, {"$sample": {"size": size}}]
        else:
            match["tags"] = {"$in": tags}
            # A $sort followed directly by $limit keeps only the top `size` in memory,
            # whatever the size of the pool.
            pipeline = [
                {"$match": match},
                {"$addFields": {
                    "_matchCount": {"$size": {
                        "$setIntersection": [tags, {"$ifNull": ["$tags", []]}],
                    }},
                    "_randomKey": {"$rand": {}},
                }},
                {"$sort": {"_matchCount": -1, "_randomKey": 1}},
                {"$limit": size},
                {"$project": {"_matchCount": 0, "_randomKey": 0}},
            ]

        try:
            rows = await VideoModel.aggregate(pipeline, projection_model=VideoModel).to_list()
        except Exception as e:
            logger.exception(f"Database operation error during random picks: {e}")
            raise DatabaseOperationError(
                operation="random picks", details=f"Tags-{tags}, Size-{size}",
            )

        # $sample after $match does not repeat documents; this only guards that assumption.
        seen: set = set()
        videos = []
        for video in rows:
            if video.id not in seen:
                seen.add(video.id)
                videos.append(video)

        for video in videos:
            await self._ensure_duration(video)

        return RandomPicks(
            videos=videos,
            locked_paths=await self.pathLocks.locked_paths(v.path for v in videos),
        )

    async def suggest(self, field_name: str, keyword: str) -> list[str]:
        """
        Autocomplete one search field.

        Tags come from the tag collection so reference counts decide the ordering; names
        and authors are distinct values aggregated straight off the videos. For tags the
        prefix matches lead and only the remaining slots are filled from matches anywhere
        in the name, so typing "act" offers "action" before "abstract".

        :param field_name: Which field to complete: a ``SearchField`` value.
        :type field_name: str
        :param keyword: What the user has typed. Empty yields the top tags.
        :type keyword: str
        :return: Suggestions, at most the configured limit for that field.
        :rtype: list[str]
        :raises DatabaseOperationError: If the lookup fails.
        """
        limits = self.settings.suggestion_limit
        try:
            if field_name == SearchField.Tag.value:
                return await self._suggest_tags(keyword, limits.tag)

            limit = limits.name if field_name == SearchField.Name.value else limits.author
            return await self._suggest_distinct_values(field_name.lower(), keyword, limit)
        except Exception as e:
            logger.exception(f"Database operation error during get suggestions: {e}")
            raise DatabaseOperationError(
                operation="get suggestions",
                details=f"Keyword-{keyword}, SuggestionType-{field_name}",
            )

    async def _suggest_tags(self, keyword: str, limit: int) -> list[str]:
        """
        Tag completion: prefix matches first, then contains-matches for any slots left.

        :param keyword: What the user has typed.
        :type keyword: str
        :param limit: Maximum suggestions to return.
        :type limit: int
        :return: Tag names, most-used first within each match group.
        :rtype: list[str]
        """
        if not keyword:
            return [tag.name for tag in await self.tagOperationService.get_top_tag_docs(limit)]

        prefix_query = VideoTagModel.find(
            {"name": {"$regex": f"^{keyword}", "$options": "i"}}
        )
        names = [
            tag.name
            for tag in await self.tagOperationService.get_top_tag_docs(limit, prefix_query)
        ]

        if limit - len(names) > 0:
            contains_query = VideoTagModel.find(
                {"name": {"$regex": f".*{keyword}.*", "$options": "i", "$nin": names}}
            )
            names.extend(
                tag.name
                for tag in await self.tagOperationService.get_top_tag_docs(limit, contains_query)
            )

        return names

    @staticmethod
    async def _suggest_distinct_values(db_field: str, keyword: str, limit: int) -> list[str]:
        """
        Distinct values of one video field that contain the keyword.

        :param db_field: The document field to group on.
        :type db_field: str
        :param keyword: Substring to match, case-insensitively.
        :type keyword: str
        :param limit: Maximum suggestions to return.
        :type limit: int
        :return: The distinct values found, empty ones dropped.
        :rtype: list[str]
        """
        pipeline = [
            {"$match": {db_field: {"$regex": keyword, "$options": "i"}}},
            {"$group": {"_id": "$" + db_field}},
            {"$limit": limit},
        ]
        rows = await VideoModel.aggregate(pipeline).to_list()
        return [row["_id"] for row in rows if row["_id"] not in (None, "")]

    async def _get_video_for(self, operation: str, video_id: str) -> VideoModel:
        """
        Fetch a video on behalf of a named operation.

        A lookup failure is reported under the operation the caller invoked rather than
        under the lookup itself, so the error a client sees names what it asked for.

        :param operation: The caller-facing operation name.
        :type operation: str
        :param video_id: The video's ObjectId, as a string.
        :type video_id: str
        :return: The document.
        :rtype: VideoModel
        """
        try:
            return await self.get_video(video_id)
        except DatabaseOperationError:
            raise DatabaseOperationError(operation, f"videoId-{video_id}")

    async def get_video(self, video_id: str) -> VideoModel:
        """
        Fetch one video by id.

        :param video_id: The video's ObjectId, as a string.
        :type video_id: str
        :return: The document.
        :rtype: VideoModel
        :raises VideoNotFoundError: If no video has that id.
        :raises DatabaseOperationError: If the lookup itself fails.
        """
        try:
            video = await VideoModel.get(ObjectId(str(video_id)))
        except Exception as e:
            logger.exception(f"Database operation error during get video by id: {e}")
            raise DatabaseOperationError(
                operation="get video by id", details=f"videoId-{video_id}"
            )

        if video is None:
            logger.warning(f"Video not found: {video_id}")
            raise VideoNotFoundError(str(video_id))
        return video

    async def is_locked(self, db_path: str) -> bool:
        """
        Whether unfinished background work currently holds this path.

        :param db_path: Path in DB format.
        :type db_path: str
        :return: True if the file is spoken for, e.g. mid-migration.
        :rtype: bool
        """
        return await self.pathLocks.is_locked(db_path)

    async def locked_paths(self, db_paths) -> set[str]:
        """
        Which of the given paths unfinished background work currently holds.

        Bulk by design: a list of videos costs one lookup rather than one per row.

        :param db_paths: Paths in DB format.
        :return: The subset that is locked.
        :rtype: set[str]
        """
        return await self.pathLocks.locked_paths(db_paths)

    async def assert_videos_unlocked(self, video_ids: list[str]) -> None:
        """
        Reject a bulk operation that would touch a file being migrated.

        Checked up front for the whole selection rather than per video mid-run, so a batch
        either starts clean or does not start at all.

        :param video_ids: The videos about to be operated on.
        :type video_ids: list[str]
        :rtype: None
        :raises InputValidationError: If any is locked, naming the first one found.
        """
        videos = await VideoModel.find(
            {"_id": {"$in": [ObjectId(vid) for vid in video_ids]}}
        ).to_list()

        locked_paths = await self.pathLocks.locked_paths(v.path for v in videos)
        for video in videos:
            if video.path in locked_paths:
                raise InputValidationError(
                    field="videoIds",
                    issue=f"video '{video.name}' is being migrated and cannot be modified",
                )

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    async def update_metadata(self, validated_input: UpdateVideoMetadataInputModel) -> VideoModel:
        """
        Apply a metadata edit, including any series re-ordering it carries.

        Tag reference counts move by the difference between the old and new tag sets, so a
        tag that survives the edit is neither double-counted nor dropped.

        :param validated_input: An already-validated ``UpdateVideoMetadataInputModel``.
        :return: The updated document.
        :rtype: VideoModel
        :raises InputValidationError: If the file is mid-migration, or the series ordering
            is inconsistent.
        :raises DatabaseOperationError: If the write fails.
        """
        video = await self._get_video_for("update_video_metadata", str(validated_input.videoId))

        if await self.is_locked(video.path):
            raise InputValidationError(
                field="videoId", issue="the file is being migrated and cannot be modified"
            )

        old_tags = set(video.tags or [])
        new_tags = set(validated_input.tags or [])
        update_tags: dict[str, tuple[int, bool]] = {
            **{tag: (1, True) for tag in new_tags - old_tags},
            **{tag: (1, False) for tag in old_tags - new_tags},
        }

        changes: dict = {"tags": validated_input.tags}
        for name in ("name", "introduction", "author"):
            value = getattr(validated_input, name)
            if value is not None:
                changes[name] = value

        # series: None = no change; clear=True = take this video out of its series;
        # otherwise (name + orders) = place it among the members the panel listed
        ordered_ids: list[str] | None = None
        if validated_input.series is not None and not validated_input.series.clear:
            ordered_ids = self._validated_series_sequence(
                current_video_id=str(video.id),
                orders=validated_input.series.orders
            )
            await self._assert_orders_stay_within_the_series(
                current_video_id=str(video.id),
                target_series_name=validated_input.series.name,
                ordered_ids=ordered_ids,
            )

        try:
            if validated_input.series is not None:
                if validated_input.series.clear:
                    change = await self.seriesService.clear([str(video.id)])
                else:
                    change = await self.seriesService.assign(
                        validated_input.series.name, ordered_ids
                    )
                changes["seriesId"] = change.series_id
            # $set of the edited fields only: this copy was read before the awaits above,
            # and a save() would put back a lovedCount or viewCount moved meanwhile.
            await video.set(changes)
        except Exception as e:
            logger.exception(f"Database operation error during update video metadata: {e}")
            raise DatabaseOperationError(
                "update_video_metadata", f"videoId-{validated_input.videoId}"
            )

        await self.tagOperationService.update_tag_counts(update_tags=update_tags)
        return video

    @staticmethod
    def _validated_series_sequence(
        current_video_id: str,
        orders: list[SeriesOrderEntryInputModel],
    ) -> list[str]:
        """
        Read the panel's ``orders`` as the sequence it is, refusing an ambiguous one.

        The numbers themselves are not the stored orders — the planner assigns those — but
        they are what puts the entries in sequence, so a repeated id or a repeated number
        leaves the requested order undefined. Resolving it by picking a winner would store
        an arrangement the user never asked for, so it is refused instead.

        :param current_video_id: The video being edited, which must appear in the ordering.
        :type current_video_id: str
        :param orders: The requested ordering.
        :type orders: list[SeriesOrderEntryInputModel]
        :return: The video ids in the requested order.
        :rtype: list[str]
        :raises InputValidationError: If the ordering is empty, ambiguous, or leaves out
            the video being edited.
        """
        if not orders:
            raise InputValidationError(
                field="series.orders",
                issue="orders must be non-empty when assigning a series",
            )

        seen_ids: set[str] = set()
        seen_orders: set[int] = set()
        for entry in orders:
            if entry.videoId in seen_ids:
                raise InputValidationError(
                    field="series.orders",
                    issue=f"duplicate videoId in orders: {entry.videoId}",
                )
            if entry.order in seen_orders:
                raise InputValidationError(
                    field="series.orders",
                    issue=f"duplicate order value in orders: {entry.order}",
                )
            seen_ids.add(entry.videoId)
            seen_orders.add(entry.order)

        if current_video_id not in seen_ids:
            raise InputValidationError(
                field="series.orders",
                issue="orders must include the current video being edited",
            )

        return [e.videoId for e in sorted(orders, key=lambda e: e.order)]

    @staticmethod
    async def _assert_orders_stay_within_the_series(
        current_video_id: str,
        target_series_name: str,
        ordered_ids: list[str],
    ) -> None:
        """
        Refuse an ordering that reaches videos outside the series being edited.

        This panel edits one video, and the rest of the list is only there so the user can
        place it among them. One save from it must therefore not be able to drag other
        videos out of the series they belong to — the batch panel is where a selection is
        moved between series, and it says so on screen.

        :param current_video_id: The video being edited; it is the one allowed to join.
        :type current_video_id: str
        :param target_series_name: The series every other listed video must already be in.
        :type target_series_name: str
        :param ordered_ids: The video ids in the requested order.
        :type ordered_ids: list[str]
        :raises InputValidationError: If any other id is unknown or belongs elsewhere.
        """
        other_ids = [vid for vid in ordered_ids if vid != current_video_id]
        if not other_ids:
            return

        try:
            other_object_ids = [ObjectId(vid) for vid in other_ids]
        except Exception:
            raise InputValidationError(
                field="series.orders", issue="invalid videoId in orders"
            )

        existing_by_id = {
            str(m.id): m
            for m in await VideoModel.find({"_id": {"$in": other_object_ids}}).to_list()
        }
        missing = [vid for vid in other_ids if vid not in existing_by_id]
        if missing:
            raise InputValidationError(
                field="series.orders", issue=f"videoIds not found: {missing}"
            )

        target = await SeriesModel.find_one({"name": target_series_name})
        target_id = target.id if target is not None else None
        foreign = [
            vid for vid, m in existing_by_id.items()
            if target_id is None or m.seriesId != target_id
        ]
        if foreign:
            raise InputValidationError(
                field="series.orders",
                issue=(
                    f"videoIds do not currently belong to series "
                    f"'{target_series_name}': {foreign}"
                ),
            )

    async def record_view(self, video_id: str) -> VideoModel:
        """
        Increment a video's global view count. Who watched it is the library's business.

        :param video_id: The video's ObjectId, as a string.
        :type video_id: str
        :return: The updated document.
        :rtype: VideoModel
        :raises VideoNotFoundError: If no video has that id.
        :raises DatabaseOperationError: If the write fails.
        """
        video = await self._get_video_for("record_video_view", video_id)
        try:
            # Incremented in the database, not read-add-save: concurrent viewers would
            # otherwise count once. $ifNull because older records store a null count,
            # which $inc refuses.
            updated = await VideoModel.find_one({"_id": video.id}).update(
                [{"$set": {"viewCount": {"$add": [{"$ifNull": ["$viewCount", 0]}, 1]}}}],
                response_type=UpdateResponse.NEW_DOCUMENT,
            )
        except Exception as e:
            logger.exception(f"Database operation error during record video view: {e}")
            raise DatabaseOperationError("record_video_view", f"videoId-{video_id}")

        if updated is None:
            raise VideoNotFoundError(str(video_id))
        return updated

    async def delete_video(self, video_id: str) -> None:
        """
        Delete a video record, its file, and the tag counts it contributed to.

        The record goes first: a file left on disk reappears on the next browse, whereas a
        record pointing at a deleted file is a broken row in every listing.

        :param video_id: The video's ObjectId, as a string.
        :type video_id: str
        :rtype: None
        :raises InputValidationError: If the file is mid-migration.
        :raises DatabaseOperationError: If the delete fails.
        """
        video = await self._get_video_for("delete_video", video_id)

        if await self.is_locked(video.path):
            raise InputValidationError(
                field="videoId", issue="the file is being migrated and cannot be deleted"
            )

        handler = self.resourceHandlerService.get_handler(video.category)
        video_path = AbsolutePath.from_existing_path(
            path=video.path, category=video.category, handler=handler
        )
        old_tags = set(video.tags or [])

        try:
            await video.delete()
            await self.seriesService.detach([video_id])
            await self.libraryService.forget([video_id])
            await self.tagOperationService.update_tag_counts(
                update_tags={tag: (1, False) for tag in old_tags}
            )

            video_fs_path = video_path.FS_format_path()
            await handler.delete_file(video_fs_path)

            directory_path = handler.dirname(video_fs_path)
            if directory_path:
                await self.dirMetadataService.update_directory_metadata_forward(
                    AbsolutePath.from_existing_path(
                        path=directory_path, category=video.category, handler=handler
                    )
                )
        except Exception as e:
            logger.exception(f"Database operation error during delete video: {e}")
            raise DatabaseOperationError("delete_video", f"videoId-{video_id}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _ensure_duration(self, video: VideoModel) -> None:
        """
        Fill in a duration that was never resolved, and persist it.

        Cheap in the common case: only records still missing a duration cost an ffprobe,
        and each one only ever costs it once.

        :param video: The document to top up, updated in place.
        :type video: VideoModel
        :rtype: None
        """
        if video.duration:
            return

        handler = self.resourceHandlerService.get_handler(video.category)
        fs_path = AbsolutePath.from_existing_path(
            path=video.path, category=video.category, handler=handler
        ).FS_format_path()
        duration = await self.ffmpegService.get_video_duration(handler, fs_path)
        # $set alone: the probe is slow, and a save() of this copy would put back any
        # counter moved while it ran.
        await video.set({"duration": duration})
