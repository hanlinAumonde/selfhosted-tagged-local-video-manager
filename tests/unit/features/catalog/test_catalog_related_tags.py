"""
Behaviour specification — related tags.

The tags to narrow a video search with: each carries how many videos would be left if it
were added, so following one never lands on an empty page.
"""

import pytest

from src.features.catalog.services.catalog_service import VideoSearchCriteria

pytestmark = pytest.mark.unit


def _pairs(related) -> list[tuple[str, int]]:
    return [(t.name, t.count) for t in related]


async def test_without_criteria_they_are_the_most_common_tags_of_the_catalogue(
    catalog_svc, video_factory, unmounted_video_factory,
):
    """
    Scenario: U6 — no criteria
    Given "beach" on 3 videos, "cat" and "ant" on 2 each, and "dusk" on 1
    And "beach" and "lost" on a video in an unmounted category
    When related tags are asked with no criteria
    Then they are beach (3), ant (2), cat (2), dusk (1): most used first, then by name
    """
    await video_factory(name="1", tags=["beach", "cat"])
    await video_factory(name="2", tags=["beach", "ant", "cat"])
    await video_factory(name="3", tags=["beach", "ant", "dusk"])
    await video_factory(name="4", tags=[])
    await unmounted_video_factory("gone", tags=["beach", "lost"])

    related = await catalog_svc.related_tags(limit=20)

    assert _pairs(related) == [("beach", 3), ("ant", 2), ("cat", 2), ("dusk", 1)]


async def test_each_count_is_what_the_search_finds_once_the_tag_is_added(catalog_svc, video_factory):
    """
    Scenario: U6 — counts follow the title, the author and the tags already chosen
    Given videos by "Ann" and "Bob", titled "trip ..." or "home ...", with assorted tags
    When related tags are asked for title "trip", author "ann", tag "beach"
    Then they are sun (2) and cat (1), without "beach" itself
    And searching with each of them added finds exactly that many videos
    """
    await video_factory(name="trip 1", author="Ann", tags=["beach", "sun", "cat"])
    await video_factory(name="trip 2", author="Ann", tags=["beach", "sun"])
    await video_factory(name="trip 3", author="Ann", tags=["sun", "snow"])
    await video_factory(name="trip 4", author="Bob", tags=["beach", "sun", "boat"])
    await video_factory(name="home 5", author="Ann", tags=["beach", "cat", "sofa"])

    related = await catalog_svc.related_tags(title_keyword="trip", author="ann", tags=["beach"], limit=20)

    assert _pairs(related) == [("sun", 2), ("cat", 1)]
    for tag in related:
        page = await catalog_svc.search_videos(VideoSearchCriteria(
            page_number=1, page_size=10, title_keyword="trip", author="ann", tags=["beach", tag.name],
        ))
        assert page.total_count == tag.count


async def test_only_the_most_common_ones_are_kept(catalog_svc, video_factory):
    """
    Scenario: U6 — the limit keeps the top of the list
    Given "a" on 3 videos, "b" on 2 and "c" on 1
    When 2 related tags are asked for
    Then they are a and b
    """
    await video_factory(name="1", tags=["a", "b", "c"])
    await video_factory(name="2", tags=["a", "b"])
    await video_factory(name="3", tags=["a"])

    assert _pairs(await catalog_svc.related_tags(limit=2)) == [("a", 3), ("b", 2)]
