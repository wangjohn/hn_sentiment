"""Classify stage: label each comment's stance using the Anthropic API.

Resumable: comment IDs already present in the output file are skipped.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

import anthropic

from .models import CATEGORIES, Comment
from .storage import append_jsonl, read_jsonl

DEFAULT_MODEL = "claude-haiku-4-5"
MAX_COMMENT_CHARS = 4000


def parse_category(response_text: str) -> str | None:
    """Extract a valid category from the model's response, or None."""
    text = response_text.strip().removeprefix("```json").removeprefix("```")
    text = text.removesuffix("```").strip()
    try:
        category = json.loads(text).get("category")
    except (json.JSONDecodeError, AttributeError):
        category = text.strip('"').lower()  # tolerate a bare category word
    return category if category in CATEGORIES else None


class Classifier:
    def __init__(self, system_prompt: str, model: str = DEFAULT_MODEL) -> None:
        self._client = anthropic.Anthropic(max_retries=4)
        self._system = system_prompt
        self._model = model

    def classify(self, comment: Comment) -> str | None:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=64,
            system=self._system,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Post title: {comment.story_title}\n\n"
                        f"Comment:\n{comment.text[:MAX_COMMENT_CHARS]}"
                    ),
                }
            ],
        )
        return parse_category(response.content[0].text)


def classify_all(
    in_path: Path,
    out_path: Path,
    prompt_path: Path,
    model: str,
    workers: int,
    limit: int,
) -> None:
    done = {row["comment_id"] for row in read_jsonl(out_path)}
    pending = [
        Comment.from_dict(row)
        for row in read_jsonl(in_path)
        if row["comment_id"] not in done
    ]
    if limit:
        pending = pending[:limit]
    print(f"{len(done)} already labeled, {len(pending)} pending", file=sys.stderr)

    classifier = Classifier(prompt_path.read_text(encoding="utf-8"), model)
    write_lock = Lock()
    completed = failed = 0

    def work(comment: Comment) -> tuple[Comment, str | None]:
        try:
            return comment, classifier.classify(comment)
        except anthropic.AnthropicError as exc:
            print(f"warn: comment {comment.comment_id}: {exc}", file=sys.stderr)
            return comment, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, c) for c in pending]
        for future in as_completed(futures):
            comment, category = future.result()
            if category is None:
                failed += 1
                continue
            with write_lock:
                append_jsonl(out_path, comment.to_dict() | {"category": category})
                completed += 1
                if completed % 100 == 0:
                    print(f"progress: {completed}/{len(pending)}", file=sys.stderr)

    print(f"done: {completed} labeled, {failed} failed", file=sys.stderr)
