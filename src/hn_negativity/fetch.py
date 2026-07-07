"""Fetch stage: sample Show HN posts per year and collect top-level comments."""

from __future__ import annotations

import random
import sys
from pathlib import Path

from .algolia import AlgoliaClient, StoryHit, clean_html
from .models import Comment
from .storage import append_jsonl


def sample_year(
    client: AlgoliaClient, year: int, per_year: int, min_comments: int, rng: random.Random
) -> list[StoryHit]:
    """Sample posts across all 12 months for temporal spread within the year."""
    candidates: list[StoryHit] = []
    for month in range(1, 13):
        candidates.extend(client.show_hn_stories(year, month, min_comments))
    rng.shuffle(candidates)
    return candidates[:per_year]


def fetch(
    out_path: Path,
    start_year: int,
    end_year: int,
    per_year: int,
    comments_per_post: int,
    min_comments: int,
    seed: int,
) -> None:
    client = AlgoliaClient()
    rng = random.Random(seed)
    out_path.unlink(missing_ok=True)
    total = 0

    for year in range(start_year, end_year + 1):
        stories = sample_year(client, year, per_year, min_comments, rng)
        print(f"{year}: sampled {len(stories)} posts", file=sys.stderr)

        for story in stories:
            for rank, child in enumerate(
                client.top_level_comments(story.story_id)[:comments_per_post], start=1
            ):
                comment = Comment(
                    story_id=story.story_id,
                    story_title=story.title,
                    story_points=story.points,
                    year=year,
                    comment_id=child["id"],
                    rank=rank,
                    author=child.get("author") or "",
                    text=clean_html(child["text"]),
                )
                append_jsonl(out_path, comment.to_dict())
                total += 1

    print(f"wrote {total} comments to {out_path}", file=sys.stderr)
