"""
Behaviour specification — finding authors, and one author's videos.

An author is a name written on videos, so both lookups read the videos themselves.
"Unknown" is the placeholder for a video nobody was credited for, not an author.
"""

import pytest

from src.features.catalog.services.catalog_service import AuthorSortOption, VideoSortOption

pytestmark = pytest.mark.unit


async def _search(svc, keyword: str, sort_by=AuthorSortOption.LastUpdate, page_number=1, page_size=20):
    return await svc.search_authors(
        keyword=keyword, sort_by=sort_by.value, page_number=page_number, page_size=page_size,
    )


async def _videos_of(svc, author: str, sort_by=VideoSortOption.LastUpdate, page_number=1, page_size=20):
    return await svc.author_videos(
        author=author, sort_by=sort_by.value, page_number=page_number, page_size=page_size,
    )


def _counts(page) -> dict[str, int]:
    return {a.name: a.video_count for a in page.authors}


# -----------------------------------------------------------------------
# ---------------------- Searching authors -------------------------------
# -----------------------------------------------------------------------

async def test_authors_are_found_by_any_part_of_their_name_whatever_the_case(catalog_svc, video_factory):
    """
    Scenario: U2 — substring match, with the number of videos each author has
    Given 3 videos by "Hannah", 1 by "ANNA" and 2 by "Bob"
    When authors are searched for "ann"
    Then "Hannah" comes back with 3 videos and "ANNA" with 1
    And the total is 2 authors
    """
    for i in range(3):
        await video_factory(name=f"h{i}", author="Hannah")
    await video_factory(name="a", author="ANNA")
    for i in range(2):
        await video_factory(name=f"b{i}", author="Bob")

    page = await _search(catalog_svc, "ann")

    assert _counts(page) == {"Hannah": 3, "ANNA": 1}
    assert page.total_count == 2


async def test_uncredited_and_unmounted_videos_make_no_author(
    catalog_svc, video_factory, unmounted_video_factory,
):
    """
    Scenario: U2 — what does not count
    Given videos whose author is "Unknown", empty or missing
    And "Nora" with 1 video in a configured category and 2 in one since unmounted
    And "Gone" whose only video is in the unmounted category
    When authors are searched for "n", and for "" as a pattern matching every name
    Then only "Nora" comes back, with 1 video
    """
    await video_factory(name="u1", author="Unknown")
    await video_factory(name="u2", author="")
    await video_factory(name="u3", author=None)
    await video_factory(name="nora", author="Nora")
    await unmounted_video_factory("nora_gone_1", author="Nora")
    await unmounted_video_factory("nora_gone_2", author="Nora")
    await unmounted_video_factory("gone", author="Gone")

    assert _counts(await _search(catalog_svc, "n")) == {"Nora": 1}
    assert _counts(await _search(catalog_svc, "")) == {"Nora": 1}


async def test_the_recently_updated_author_leads(catalog_svc, video_factory):
    """
    Scenario: U3 — an author is as recent as their newest video
    Given "a-old" with videos modified at 100 and 200, "a-new" at 50 and 900, "a-mid" at 500
    When authors are searched for "a-" sorted by last update
    Then the order is a-new, a-mid, a-old
    """
    for author, times in {"a-old": [100.0, 200.0], "a-new": [50.0, 900.0], "a-mid": [500.0]}.items():
        for t in times:
            await video_factory(name=f"{author}-{t}", author=author, lastModifyTime=t)

    page = await _search(catalog_svc, "a-", AuthorSortOption.LastUpdate)

    assert [a.name for a in page.authors] == ["a-new", "a-mid", "a-old"]


async def test_sorting_by_name_ignores_case_without_merging_names(catalog_svc, video_factory):
    """
    Scenario: U3 — case matters to who an author is, not to where they are listed
    Given 1 video by "ana", 2 by "Ana", and 1 each by "anb" and "ANC"
    When authors are searched for "an" sorted by name
    Then "Ana" and "ana" are two authors, with 2 videos and 1
    And the order is both of them, then anb, then ANC
    """
    await video_factory(name="1", author="anb")
    await video_factory(name="2", author="ANC")
    await video_factory(name="3", author="ana")
    await video_factory(name="4", author="Ana")
    await video_factory(name="5", author="Ana")

    page = await _search(catalog_svc, "an", AuthorSortOption.Name)

    assert [(a.name, a.video_count) for a in page.authors] == [("Ana", 2), ("ana", 1), ("anb", 1), ("ANC", 1)]


@pytest.mark.parametrize("sort_by", list(AuthorSortOption))
async def test_paging_through_authors_meets_each_one_once(catalog_svc, video_factory, sort_by):
    """
    Scenario: U4 — stable pages, even when every author is equally recent
    Given 5 authors whose only video was modified at the same time
    When they are read in pages of 2
    Then the pages hold 2, 2 and 1 authors, each reporting a total of 5
    And every author appears exactly once
    """
    names = ["ma", "mb", "mc", "md", "me"]
    for name in names:
        await video_factory(name=f"v-{name}", author=name, lastModifyTime=100.0)

    pages = [await _search(catalog_svc, "m", sort_by, page_number=n, page_size=2) for n in (1, 2, 3)]

    assert [len(p.authors) for p in pages] == [2, 2, 1]
    assert [p.total_count for p in pages] == [5, 5, 5]
    assert sorted(a.name for p in pages for a in p.authors) == names


async def test_no_author_matches(catalog_svc, video_factory):
    """
    Scenario: U2 — nothing found
    Given one video by "Bob"
    When authors are searched for "zed"
    Then the page is empty and the total is 0
    """
    await video_factory(name="b", author="Bob")

    page = await _search(catalog_svc, "zed")

    assert (page.authors, page.total_count) == ([], 0)


# -----------------------------------------------------------------------
# ---------------------- One author's videos -----------------------------
# -----------------------------------------------------------------------

async def test_an_authors_videos_are_matched_by_the_exact_name(
    catalog_svc, video_factory, unmounted_video_factory,
):
    """
    Scenario: U5 — the whole name, case included, read literally
    Given videos by "A.n", "A.nn", "a.n" and "Abn", and one by "A.n" in an unmounted category
    When the videos of "A.n" are read
    Then only the mounted video by "A.n" comes back
    """
    await video_factory(name="exact", author="A.n")
    await video_factory(name="longer", author="A.nn")
    await video_factory(name="other_case", author="a.n")
    await video_factory(name="dot_is_no_wildcard", author="Abn")
    await unmounted_video_factory("gone", author="A.n")

    page = await _videos_of(catalog_svc, "A.n")

    assert [v.name for v in page.videos] == ["exact"]
    assert page.total_count == 1


@pytest.mark.parametrize("sort_by, expected", [
    (VideoSortOption.LastUpdate, ["newest", "loved", "viewed"]),
    (VideoSortOption.MostLoved, ["loved", "newest", "viewed"]),
    (VideoSortOption.MostViewed, ["viewed", "newest", "loved"]),
])
async def test_an_authors_videos_can_be_sorted(catalog_svc, video_factory, sort_by, expected):
    """
    Scenario: U5 — newest, most loved, most viewed
    Given three videos by "Ann": the newest, the most loved and the most viewed
    When her videos are read with each sort
    Then that sort's video leads and the rest follow, newest first on a tie
    """
    await video_factory(name="viewed", author="Ann", viewCount=9, lastModifyTime=100.0)
    await video_factory(name="loved", author="Ann", lovedCount=2, lastModifyTime=200.0)
    await video_factory(name="newest", author="Ann", lastModifyTime=300.0)

    page = await _videos_of(catalog_svc, "Ann", sort_by)

    assert [v.name for v in page.videos] == expected


async def test_an_authors_videos_are_paged(catalog_svc, video_factory):
    """
    Scenario: U5 — pages
    Given 3 videos by "Ann"
    When page 2 is read in pages of 2
    Then it holds the oldest video and reports a total of 3
    """
    for i, t in enumerate([100.0, 200.0, 300.0]):
        await video_factory(name=f"v{i}", author="Ann", lastModifyTime=t)

    page = await _videos_of(catalog_svc, "Ann", page_number=2, page_size=2)

    assert [v.name for v in page.videos] == ["v0"]
    assert page.total_count == 3


@pytest.mark.parametrize("author", ["Unknown", "", "Nobody"])
async def test_a_name_that_is_no_author_has_no_videos(catalog_svc, video_factory, author):
    """
    Scenario: U5 — the placeholder, an empty name and a name nobody has
    Given videos by "Ann", by "Unknown" and with an empty author
    When the videos of "Unknown", "" or "Nobody" are read
    Then the page is empty and the total is 0
    """
    await video_factory(name="a", author="Ann")
    await video_factory(name="u", author="Unknown")
    await video_factory(name="e", author="")

    page = await _videos_of(catalog_svc, author)

    assert (page.videos, page.total_count) == ([], 0)
