import re
from typing import Optional
from pydantic import BaseModel, field_validator
from src.config import get_settings
from src.constants.schema import REGEX_SPECIAL_CHARS

def escape_unescaped(text: str, special_chars: str) -> str:
    pattern = rf'(?<!\\)(?:\\\\)*([{re.escape(special_chars)}])'
    return re.sub(pattern, r'\\\1', text)


def escape_keyword(v: str) -> str:
    """
    Check a search keyword's length and escape what a regex would read as syntax.

    :param v: What the user typed.
    :type v: str
    :raises ValueError: If it is longer than ``name_max_length``.
    :return: The keyword, safe to put in a ``$regex``.
    :rtype: str
    """
    max_length = get_settings().validation.name_max_length
    if len(v) > max_length:
        raise ValueError(f"Keyword too long (max {max_length})")
    return escape_unescaped(v, REGEX_SPECIAL_CHARS)


class SearchKeywordModel(BaseModel):
    keyWord: Optional[str] = None

    @field_validator("keyWord", mode="after")
    @classmethod
    def validate_and_escape_keyword(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else escape_keyword(v)


def validate_tag_list(v: list[str]) -> list[str]:
    """
    Check a list of tag filters against the configured limits.

    Shared rather than written per input model: every surface that filters by tag is
    filtering the same field, so a tag that is too long in one place must be too long in
    all of them.

    :param v: The tags to check.
    :type v: list[str]
    :raises ValueError: If there are too many tags, or one is too long.
    :return: The tags, unchanged.
    :rtype: list[str]
    """
    validation = get_settings().validation

    if len(v) > validation.max_tags_count:
        raise ValueError(f"Too many tags (max {validation.max_tags_count})")

    for tag in v:
        if len(tag) > validation.tag_max_length:
            raise ValueError(f"Tag '{tag}' too long (max {validation.tag_max_length})")

    return v


def validate_page_number(v: int) -> int:
    """
    Check a page number against the configured range, shared by every paged video list.

    :param v: The 1-based page number asked for.
    :type v: int
    :raises ValueError: If it falls outside ``page_number_min`` .. ``page_number_max``.
    :return: The page number, unchanged.
    :rtype: int
    """
    validation = get_settings().validation
    if v < validation.page_number_min or v > validation.page_number_max:
        raise ValueError(f"Page number must be between {validation.page_number_min} and {validation.page_number_max}")
    return v


class SuggestionInputModel(BaseModel):
    keyword: SearchKeywordModel
    suggestionType: str  


class VideoSearchInputModel(BaseModel):
    titleKeyword: SearchKeywordModel
    author: SearchKeywordModel
    tags: list[str]
    sortBy: str  
    fromPage: str  
    currentPageNumber: Optional[int] = 1

    @field_validator("tags", mode="after")
    @classmethod
    def validate_tags(cls, v: list[str]) -> list[str]:
        return validate_tag_list(v)

    @field_validator("currentPageNumber", mode="after")
    @classmethod
    def validate_page_number(cls, v: Optional[int]) -> Optional[int]:
        return 1 if v is None else validate_page_number(v)


class AuthorSearchInputModel(BaseModel):
    keyword: str
    sortBy: str
    currentPageNumber: int = 1

    @field_validator("keyword", mode="after")
    @classmethod
    def validate_keyword(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Keyword must not be blank")
        return escape_keyword(trimmed)

    @field_validator("currentPageNumber", mode="after")
    @classmethod
    def validate_page_number(cls, v: int) -> int:
        return validate_page_number(v)


class AuthorVideosInputModel(BaseModel):
    # Compared whole, never put in a regex: a name nobody has simply finds no videos.
    name: str
    sortBy: str
    currentPageNumber: int = 1

    @field_validator("currentPageNumber", mode="after")
    @classmethod
    def validate_page_number(cls, v: int) -> int:
        return validate_page_number(v)


class RelatedTagsInputModel(BaseModel):
    titleKeyword: Optional[SearchKeywordModel] = None
    author: Optional[SearchKeywordModel] = None
    tags: list[str] = []

    @field_validator("tags", mode="after")
    @classmethod
    def validate_tags(cls, v: list[str]) -> list[str]:
        return validate_tag_list(v)


class RandomVideosInputModel(BaseModel):
    tags: list[str] = []

    @field_validator("tags", mode="after")
    @classmethod
    def validate_tags(cls, v: list[str]) -> list[str]:
        return validate_tag_list(v)


class LibraryPageInputModel(BaseModel):
    page: int = 1

    @field_validator("page", mode="after")
    @classmethod
    def validate_page(cls, v: int) -> int:
        return validate_page_number(v)