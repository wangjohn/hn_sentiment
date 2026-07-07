"""Data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Self

CATEGORIES = (
    "celebration",
    "constructive_critique",
    "dismissive_attack",
    "nitpick",
    "question",
    "off_topic",
)

# Categories that express a substantive stance toward the work itself.
SUBSTANTIVE = ("celebration", "constructive_critique", "dismissive_attack")


@dataclass(frozen=True, slots=True)
class Comment:
    """A top-level comment on a sampled Show HN post."""

    story_id: str
    story_title: str
    story_points: int
    year: int
    comment_id: int
    rank: int  # position among top-level comments (HN's ordering)
    author: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        return cls(**{f: d[f] for f in cls.__dataclass_fields__})


@dataclass(frozen=True, slots=True)
class LabeledComment(Comment):
    """A comment with its classified stance."""

    category: str

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category: {self.category!r}")
