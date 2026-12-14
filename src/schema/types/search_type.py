from enum import Enum
from typing import Annotated

import strawberry

from src.schema.types.video_type import Video
from src.features.catalog.services.catalog_service import AuthorSortOption, SearchField, VideoSortOption
from src.schema.types.pydantic_types.search_type import (
    AuthorSearchInputModel,
    AuthorVideosInputModel,
    LibraryPageInputModel,
    RandomVideosInputModel,
    RelatedTagsInputModel,
    SearchKeywordModel,
    SuggestionInputModel,
    VideoSearchInputModel
)

VideoSortOptionEnum = Annotated[VideoSortOption, strawberry.enum]
AuthorSortOptionEnum = Annotated[AuthorSortOption, strawberry.enum]
SearchFieldEnum = Annotated[SearchField, strawberry.enum]

@strawberry.enum
class SearchFrom(Enum):
    """Which surface is asking. Decides page size, so it is purely a transport concern."""
    FrontalPage = "FrontalPage"
    SearchPage = "SearchPage"


@strawberry.type
class Pagination:
    size: int
    totalCount: int
    currentPageNumber: int


@strawberry.experimental.pydantic.input(model=SearchKeywordModel)
class SerachKeyword:
    keyWord: strawberry.auto


@strawberry.experimental.pydantic.input(model=SuggestionInputModel)
class SuggestionInput:
    keyword: SerachKeyword
    suggestionType: SearchFieldEnum


@strawberry.experimental.pydantic.input(model=VideoSearchInputModel)
class VideoSearchInput:
    titleKeyword: SerachKeyword
    author: SerachKeyword
    tags: strawberry.auto
    sortBy: VideoSortOptionEnum = VideoSortOptionEnum.LastUpdate
    fromPage: SearchFrom
    currentPageNumber: strawberry.auto


@strawberry.experimental.pydantic.input(model=AuthorSearchInputModel)
class AuthorSearchInput:
    keyword: strawberry.auto
    sortBy: AuthorSortOptionEnum
    currentPageNumber: strawberry.auto = 1


@strawberry.experimental.pydantic.input(model=AuthorVideosInputModel)
class AuthorVideosInput:
    name: strawberry.auto
    sortBy: VideoSortOptionEnum
    currentPageNumber: strawberry.auto = 1


@strawberry.experimental.pydantic.input(model=RelatedTagsInputModel)
class RelatedTagsInput:
    titleKeyword: SerachKeyword | None = None
    author: SerachKeyword | None = None
    tags: list[str] = strawberry.field(default_factory=list)


@strawberry.experimental.pydantic.input(model=RandomVideosInputModel)
class RandomVideosInput:
    tags: list[str] = strawberry.field(default_factory=list)


@strawberry.experimental.pydantic.input(model=LibraryPageInputModel)
class LibraryPageInput:
    page: strawberry.auto = 1


@strawberry.type
class VideoSearchResult:
    pagination: Pagination
    videos: list[Video]


@strawberry.type
class Author:
    name: str
    videoCount: int


@strawberry.type
class AuthorSearchResult:
    pagination: Pagination
    authors: list[Author]


@strawberry.type
class DirectoryMetadataResult:
    totalSize: float
    lastModifiedTime: float