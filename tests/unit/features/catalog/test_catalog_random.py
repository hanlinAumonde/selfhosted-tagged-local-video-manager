"""
Behaviour specification — Random Picks sampling.

``CatalogService.random_videos(tags, size)`` draws a batch from the candidate pool:
the whole valid catalogue when there are no pick tags, otherwise every video carrying
any of them, with the videos that carry all of them taking the first slots.
"""

import pytest

from src import config
from src.config import Settings
from src.features.catalog.models.video_model import VideoModel

pytestmark = pytest.mark.unit


class _NoLocks:
    """A lock registry that never reports a lock; sampling does not depend on lock state."""

    async def locked_paths(self, db_paths) -> set[str]:
        return set()

    async def is_locked(self, db_path: str) -> bool:
        return False


def _ids(videos: list[VideoModel]) -> list[str]:
    return [str(v.id) for v in videos]


async def test_untagged_draw_only_samples_valid_categories_without_duplicates(
    catalog_svc_factory, init_db, video_factory, fs_settings, monkeypatch,
):
    """
    Scenario: U1 — no pick tags draws from the whole valid catalogue
    Given 8 videos in the configured category and 4 in a category since unmounted
    When 5 random picks are drawn with no pick tags, repeatedly
    Then each draw holds exactly 5 distinct videos
    And none of them ever comes from the unconfigured category
    """
    valid = {str((await video_factory(name=f"valid_{i}", tags=[f"t{i % 3}"])).id) for i in range(8)}
    payload = fs_settings.model_dump()
    payload["resource_paths"]["Unmounted-category"] = {"x": "/nowhere"}
    with monkeypatch.context() as m:
        m.setattr(config, "_settings", Settings.model_validate(payload))
        for i in range(4):
            await video_factory(
                name=f"gone_{i}", category="Unmounted-category",
                path=f"Unmounted-category/x/gone_{i}.mp4",
            )
    svc = catalog_svc_factory(_NoLocks())

    for _ in range(10):
        picks = await svc.random_videos(tags=[], size=5)
        ids = _ids(picks.videos)
        assert len(ids) == 5
        assert len(set(ids)) == 5
        assert set(ids) <= valid


async def test_a_pool_smaller_than_the_batch_is_returned_whole(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U2 — the pool is smaller than the batch size
    Given 3 videos in the valid category, with different tags
    When 10 random picks are drawn with no pick tags
    Then all 3 videos are returned, once each
    """
    created = [
        await video_factory(name="a", tags=["x"]),
        await video_factory(name="b", tags=[]),
        await video_factory(name="c", tags=["x", "y"]),
    ]
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=[], size=10)

    assert sorted(_ids(picks.videos)) == sorted(_ids(created))


async def test_videos_carrying_every_pick_tag_lead_and_partial_matches_fill_the_rest(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U3 — full matches first, partial matches top up
    Given 3 videos tagged a+b, 3 tagged only a, 3 tagged only b, and 3 tagged neither
    When 5 random picks are drawn with pick tags [a, b]
    Then the first 3 picks are exactly the a+b videos
    And the last 2 come from the a-only or b-only videos
    And no video tagged neither is picked
    """
    both = {str((await video_factory(name=f"both_{i}", tags=["a", "b", "z"])).id) for i in range(3)}
    partial = {str((await video_factory(name=f"a_{i}", tags=["a"])).id) for i in range(3)}
    partial |= {str((await video_factory(name=f"b_{i}", tags=["b", "z"])).id) for i in range(3)}
    for i in range(3):
        await video_factory(name=f"none_{i}", tags=["z"] if i else [])
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=["a", "b"], size=5)

    ids = _ids(picks.videos)
    assert len(ids) == 5
    assert set(ids[:3]) == both
    assert set(ids[3:]) <= partial


async def test_enough_full_matches_leave_no_room_for_partial_ones(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U4 — full matches alone fill the batch
    Given 6 videos tagged a+b and 4 tagged only a
    When 5 random picks are drawn with pick tags [a, b]
    Then all 5 picks carry both a and b
    """
    both = {str((await video_factory(name=f"both_{i}", tags=["a", "b"])).id) for i in range(6)}
    for i in range(4):
        await video_factory(name=f"a_{i}", tags=["a"])
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=["a", "b"], size=5)

    ids = _ids(picks.videos)
    assert len(ids) == 5
    assert set(ids) <= both


async def test_videos_sharing_more_pick_tags_rank_ahead_of_those_sharing_fewer(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U8 — partial matches are graded by how many pick tags they share
    Given pick tags [a, b, c]
    And 2 videos tagged a+b+c, 3 tagged two of them (a+b, b+c, a+c+z),
        10 tagged one of them (a, b, c, a+z, ...), and 2 tagged none
    When 6 random picks are drawn with pick tags [a, b, c]
    Then the first 2 picks are exactly the a+b+c videos
    And the next 3 are exactly the two-tag videos
    And the last 1 is one of the one-tag videos
    (with one-tag videos mixed in, the two-tag ones lead the rest only by chance: 1 / C(13, 3))
    """
    three = {str((await video_factory(name=f"abc_{i}", tags=["a", "b", "c"])).id) for i in range(2)}
    two = {
        str((await video_factory(name=f"two_{i}", tags=tags)).id)
        for i, tags in enumerate([["a", "b"], ["b", "c"], ["a", "c", "z"]])
    }
    one_tag_sets = [["a"], ["b"], ["c"], ["a", "z"], ["b", "z"]]
    one = {
        str((await video_factory(name=f"one_{i}", tags=one_tag_sets[i % 5])).id)
        for i in range(10)
    }
    await video_factory(name="none_0", tags=["z"])
    await video_factory(name="none_1", tags=[])
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=["a", "b", "c"], size=6)

    ids = _ids(picks.videos)
    assert len(ids) == 6
    assert set(ids[:2]) == three
    assert set(ids[2:5]) == two
    assert ids[5] in one


async def test_no_video_carrying_a_pick_tag_yields_nothing(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U5 — no candidate carries any pick tag
    Given videos tagged x, y, or nothing
    When random picks are drawn with pick tags [a, b]
    Then the batch is empty
    """
    await video_factory(name="x", tags=["x"])
    await video_factory(name="y", tags=["y"])
    await video_factory(name="bare", tags=[])
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=["a", "b"], size=5)

    assert picks.videos == []


@pytest.mark.parametrize("tags", [[], ["a"]], ids=["untagged", "tagged"])
async def test_repeated_draws_from_a_large_pool_differ(
    catalog_svc_factory, init_db, video_factory, tags,
):
    """
    Scenario: U6 — draws are random
    Given 30 videos tagged a
    When 3 random picks are drawn 5 times
    Then not every draw returns the same set
    (all five equal by chance: (1 / C(30, 3))^4, negligible)
    """
    for i in range(30):
        await video_factory(name=f"v{i}", tags=["a"])
    svc = catalog_svc_factory(_NoLocks())

    draws = [
        frozenset(_ids((await svc.random_videos(tags=tags, size=3)).videos))
        for _ in range(5)
    ]

    assert len(set(draws)) > 1


async def test_a_picked_video_without_duration_gets_it_backfilled(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Scenario: U7 — duration backfill, as in search
    Given a single video whose duration was never resolved
    When random picks are drawn
    Then the returned video carries the probed duration
    And the probed duration is stored
    """
    video = await video_factory(name="v", duration=0.0)
    svc = catalog_svc_factory(_NoLocks())

    picks = await svc.random_videos(tags=[], size=5)

    assert [v.duration for v in picks.videos] == [120.0]
    assert (await VideoModel.get(video.id)).duration == 120.0
