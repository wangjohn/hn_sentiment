"""Thin client for the Algolia HN Search API (no auth required)."""

from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

BASE_URL = "https://hn.algolia.com/api/v1"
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

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{BASE_URL}/{path}"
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
        """Show HN stories submitted in a given month with enough comments."""
        start = int(datetime(year, month, 1, tzinfo=UTC).timestamp())
        next_month = (year + 1, 1) if month == 12 else (year, month + 1)
        end = int(datetime(*next_month, 1, tzinfo=UTC).timestamp())
        data = self._get(
            "search_by_date",
            params={
                "tags": "show_hn,story",
                "numericFilters": (
                    f"created_at_i>={start},created_at_i<{end},"
                    f"num_comments>={min_comments}"
                ),
                "hitsPerPage": 100,
            },
        )
        return [
            StoryHit(hit["objectID"], hit.get("title") or "", hit.get("points") or 0)
            for hit in data.get("hits", [])
        ]

    def top_level_comments(self, story_id: str) -> list[dict[str, Any]]:
        """Non-empty top-level comments in HN display order.

        Deleted/dead comments arrive with empty text and are dropped.
        """
        tree = self._get(f"items/{story_id}")
        return [
            child
            for child in tree.get("children", [])
            if child and (child.get("text") or "").strip()
        ]
