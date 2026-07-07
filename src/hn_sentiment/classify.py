"""Classify stage: label comment stances via OpenRouter.

OpenRouter exposes an OpenAI-compatible API that routes to many providers
(OpenAI, Anthropic, Google, and open-source models), so the same pipeline
can be run against multiple models and the label distributions compared.

Resumable: (comment_id, model) pairs already present in the output are skipped.
"""

from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

import requests

from .models import CATEGORIES, Comment
from .storage import append_jsonl, read_jsonl

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# A deliberately heterogeneous default panel: one each from Anthropic,
# OpenAI, Google, plus an open-source model. Override with --models.
DEFAULT_MODELS = (
    "anthropic/claude-haiku-4.5",
    "openai/gpt-4o-mini",
    "google/gemini-2.5-flash",
    "meta-llama/llama-3.3-70b-instruct",
)

MAX_COMMENT_CHARS = 4000


def parse_category(response_text: str) -> str | None:
    """Extract a valid category from a model response, or None."""
    text = response_text.strip().removeprefix("```json").removeprefix("```")
    text = text.removesuffix("```").strip()
    try:
        category = json.loads(text).get("category")
    except (json.JSONDecodeError, AttributeError):
        category = text.strip('"').lower()  # tolerate a bare category word
    return category if category in CATEGORIES else None


class OpenRouterClient:
    """Minimal chat-completions client with retry/backoff."""

    def __init__(self, api_key: str, retries: int = 4, timeout: int = 60) -> None:
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/wangjohn/hn-sentiment",
                "X-Title": "hn-sentiment",
            }
        )
        self._retries = retries
        self._timeout = timeout

    def complete(self, model: str, system: str, user: str) -> str:
        payload = {
            "model": model,
            "max_tokens": 64,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        for attempt in range(self._retries):
            try:
                resp = self._session.post(
                    OPENROUTER_URL, json=payload, timeout=self._timeout
                )
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise requests.HTTPError(f"status {resp.status_code}")
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
            except (requests.RequestException, KeyError, IndexError) as exc:
                if attempt == self._retries - 1:
                    raise RuntimeError(f"{model}: {exc}") from exc
                time.sleep(2**attempt)
        raise AssertionError("unreachable")


def _prompt_for(comment: Comment) -> str:
    return (
        f"Post title: {comment.story_title}\n\n"
        f"Comment:\n{comment.text[:MAX_COMMENT_CHARS]}"
    )


def classify_all(
    in_path: Path,
    out_path: Path,
    prompt_path: Path,
    models: tuple[str, ...],
    workers: int,
    limit: int,
) -> None:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        sys.exit("OPENROUTER_API_KEY is required")

    done = {(row["comment_id"], row["model"]) for row in read_jsonl(out_path)}
    comments = [Comment.from_dict(row) for row in read_jsonl(in_path)]
    pending = [
        (comment, model)
        for comment in comments
        for model in models
        if (comment.comment_id, model) not in done
    ]
    if limit:
        pending = pending[:limit]
    print(
        f"{len(done)} labels already done, {len(pending)} pending "
        f"across {len(models)} model(s)",
        file=sys.stderr,
    )

    client = OpenRouterClient(api_key)
    system_prompt = prompt_path.read_text(encoding="utf-8")
    write_lock = Lock()
    completed = failed = 0

    def work(comment: Comment, model: str) -> tuple[Comment, str, str | None]:
        try:
            response = client.complete(model, system_prompt, _prompt_for(comment))
            return comment, model, parse_category(response)
        except RuntimeError as exc:
            print(f"warn: comment {comment.comment_id}: {exc}", file=sys.stderr)
            return comment, model, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, c, m) for c, m in pending]
        for future in as_completed(futures):
            comment, model, category = future.result()
            if category is None:
                failed += 1
                continue
            with write_lock:
                append_jsonl(
                    out_path, comment.to_dict() | {"model": model, "category": category}
                )
                completed += 1
                if completed % 100 == 0:
                    print(f"progress: {completed}/{len(pending)}", file=sys.stderr)

    print(f"done: {completed} labeled, {failed} failed", file=sys.stderr)
