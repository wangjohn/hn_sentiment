"""Fetch stage: sample Show HN posts per year and collect top-level comments.

Resumable at story granularity: stories already present in the output file
are skipped, so an interrupted run can be re-run with the same arguments.
"""

from __future__ import annotations

import random
import sys
from itertools import zip_longest
from pathlib import Path

from .algolia import AlgoliaClient, StoryHit, clean_html
from .models import Comment
from .storage import append_jsonl, read_jsonl


def sample_year(
    client: AlgoliaClient, year: int, per_year: int, min_comments: int, rng: random.Random
) -> list[StoryHit]:
    """Sample stratified by month: draw round-robin, one story per month.

    Keeps monthly representation as even as the candidate pool allows, so
    within-year seasonality and volume growth can't skew the year's sample.
    """
    monthly: list[list[StoryHit]] = []
    for month in range(1, 13):
        candidates = client.show_hn_stories(year, month, min_comments)
        rng.shuffle(candidates)
        monthly.append(candidates)
    interleaved = [
        hit for round_ in zip_longest(*monthly) for hit in round_ if hit is not None
    ]
    return interleaved[:per_year]


def fetch(
    out_path: Path,
    start_year: int,
    end_year: int,
    per_year: int,
    comments_per_post: int,
    min_comments: int,
    seed: int,
    fresh: bool = False,
) -> None:
    if fresh:
        out_path.unlink(missing_ok=True)
    done_stories = {row["story_id"] for row in read_jsonl(out_path)}
    if done_stories:
        print(
            f"resuming: {len(done_stories)} stories already in {out_path} "
            "(use --fresh to refetch from scratch)",
            file=sys.stderr,
        )

    client = AlgoliaClient()
    rng = random.Random(seed)
    total = 0

    for year in range(start_year, end_year + 1):
        stories = sample_year(client, year, per_year, min_comments, rng)
        print(f"{year}: sampled {len(stories)} posts", file=sys.stderr)

        for story in stories:
            if story.story_id in done_stories:
                continue
            children = client.top_level_comments(story.story_id)
            cleaned = [(child, clean_html(child["text"])) for child in children]
            kept = [(child, text) for child, text in cleaned if text][:comments_per_post]
            for rank, (child, text) in enumerate(kept, start=1):
                comment = Comment(
                    story_id=story.story_id,
                    story_title=story.title,
                    story_points=story.points,
                    year=year,
                    comment_id=child["id"],
                    rank=rank,
                    author=child.get("author") or "",
                    text=text,
                )
                append_jsonl(out_path, comment.to_dict())
                total += 1

    print(f"wrote {total} new comments to {out_path}", file=sys.stderr)
