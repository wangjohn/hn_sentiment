import random

from hn_sentiment.algolia import StoryHit
from hn_sentiment.fetch import sample_year


class StubClient:
    """Stands in for AlgoliaClient with a fixed number of stories per month."""

    def __init__(self, per_month: list[int]) -> None:
        self.per_month = per_month

    def show_hn_stories(self, year: int, month: int, min_comments: int):
        return [
            StoryHit(f"{year}-{month:02d}-{i}", f"Show HN: {month}/{i}", i)
            for i in range(self.per_month[month - 1])
        ]


def month_of(hit: StoryHit) -> int:
    return int(hit.story_id.split("-")[1])


def test_sample_year_stratifies_evenly_across_months():
    client = StubClient([30] * 12)
    sampled = sample_year(client, 2020, 24, 3, random.Random(1))
    assert len(sampled) == 24
    counts = [sum(month_of(h) == m for h in sampled) for m in range(1, 13)]
    assert counts == [2] * 12


def test_sample_year_backfills_from_busy_months():
    client = StubClient([1] * 6 + [50] * 6)
    sampled = sample_year(client, 2020, 30, 3, random.Random(1))
    assert len(sampled) == 30
    assert len({h.story_id for h in sampled}) == 30
    # every thin month is fully represented
    for m in range(1, 7):
        assert sum(month_of(h) == m for h in sampled) == 1


def test_sample_year_caps_at_available():
    client = StubClient([1] * 12)
    sampled = sample_year(client, 2020, 200, 3, random.Random(1))
    assert len(sampled) == 12


def test_sample_year_deterministic_under_seed():
    client = StubClient([20] * 12)
    a = sample_year(client, 2020, 50, 3, random.Random(42))
    b = sample_year(client, 2020, 50, 3, random.Random(42))
    assert a == b
