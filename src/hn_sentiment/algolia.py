"""Thin client for the Algolia HN Search API (no auth required)."""

from __future__ import annotations

import html
import re
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

BASE_URL = "https://hn.algolia.com/api/v1"
# Official HN API; used only for comment display order, which Algolia lacks.
FIREBASE_URL = "https://hacker-news.firebaseio.com/v0"
_TAG_RE = re.compile(r"<[^>]+>")


def clean_html(text: str) -> str:
    """Strip HN comment markup down to plain text."""
    text = text.replace("<p>", "\n")
    return html.unescape(_TAG_RE.sub("", text)).strip()


@dataclass(frozen=True, slots=True)
class StoryHit:
    story_id: str
    title: str
    points: int


class AlgoliaClient:
    def __init__(self, delay_seconds: float = 0.3, retries: int = 3) -> None:
        self._session = requests.Session()
        self._delay = delay_seconds
        self._retries = retries

    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(self._retries):
            try:
                resp = self._session.get(url, params=params, timeout=30)
                resp.raise_for_status()
                time.sleep(self._delay)
                return resp.json()
            except requests.RequestException:
                if attempt == self._retries - 1:
                    raise
                time.sleep(2 * (attempt + 1))
        raise AssertionError("unreachable")

    def show_hn_stories(
        self, year: int, month: int, min_comments: int
    ) -> list[StoryHit]:
        """All Show HN stories submitted in a given month with enough comments.

        Paginated: busy months exceed one page, and search_by_date returns
        newest-first, so a single page would bias the pool toward month-end.
        """
        start = int(datetime(year, month, 1, tzinfo=UTC).timestamp())
        next_month = (year + 1, 1) if month == 12 else (year, month + 1)
        end = int(datetime(*next_month, 1, tzinfo=UTC).timestamp())
        hits: list[StoryHit] = []
        page = 0
        while True:
            data = self._get(
                f"{BASE_URL}/search_by_date",
                params={
                    "tags": "show_hn,story",
                    "numericFilters": (
                        f"created_at_i>={start},created_at_i<{end},"
                        f"num_comments>={min_comments}"
                    ),
                    "hitsPerPage": 1000,
                    "page": page,
                },
            )
            hits.extend(
                StoryHit(hit["objectID"], hit.get("title") or "", hit.get("points") or 0)
                for hit in data.get("hits", [])
            )
            page += 1
            if not data.get("hits") or page >= data.get("nbPages", 0):
                break
        if (nb_hits := data.get("nbHits", 0)) > len(hits):
            print(
                f"warn: {year}-{month:02d}: retrieved {len(hits)} of {nb_hits} "
                "stories (Algolia pagination ceiling)",
                file=sys.stderr,
            )
        return hits

    def top_level_comments(self, story_id: str) -> list[dict[str, Any]]:
        """Non-empty top-level comments in HN display order.

        Algolia returns children oldest-first; HN's display order (its
        upvote-weighted ranking) is the `kids` list on the official API,
        so we fetch that and sort by it. Deleted/dead comments arrive with
        empty text and are dropped.
        """
        tree = self._get(f"{BASE_URL}/items/{story_id}")
        children = [
            child
            for child in tree.get("children", [])
            if child and (child.get("text") or "").strip()
        ]
        item = self._get(f"{FIREBASE_URL}/item/{story_id}.json") or {}
        display_rank = {cid: i for i, cid in enumerate(item.get("kids") or [])}
        children.sort(key=lambda c: display_rank.get(c["id"], len(display_rank)))
        return children
