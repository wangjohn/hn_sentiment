"""Analyze stage: aggregate labeled comments into per-year proportions.

Produces two views:
  - by model: one row per (model, year), for comparing model calibrations
  - consensus: majority vote across models per comment, ties resolved
    toward the less negative label (conservative)
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .models import CATEGORIES, SUBSTANTIVE
from .storage import read_jsonl

# Least- to most-negative, used only to break consensus ties conservatively.
_TIE_ORDER = (
    "celebration",
    "question",
    "off_topic",
    "nitpick",
    "constructive_critique",
    "dismissive_attack",
)


def hostility_index(counts: Counter[str]) -> float:
    """Attacks as a share of substantive reactions to the work itself."""
    substantive = sum(counts[c] for c in SUBSTANTIVE)
    return counts["dismissive_attack"] / substantive if substantive else 0.0


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the newest label per (comment, model)."""
    return list({(r["comment_id"], r["model"]): r for r in rows}.values())


def _filter(rows: list[dict[str, Any]], top_ranks: int) -> list[dict[str, Any]]:
    return [r for r in rows if not top_ranks or r["rank"] <= top_ranks]


def by_model(rows: list[dict[str, Any]]) -> dict[tuple[str, int], Counter[str]]:
    counts: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    for row in rows:
        counts[(row["model"], row["year"])][row["category"]] += 1
    return counts


def consensus(rows: list[dict[str, Any]], min_votes: int = 1) -> dict[int, Counter[str]]:
    """Majority vote across models per comment, grouped by year.

    Comments with fewer than min_votes labels (models that errored or
    returned garbage are absent) are excluded from the consensus view.
    """
    votes: dict[int, Counter[str]] = defaultdict(Counter)
    years: dict[int, int] = {}
    for row in rows:
        votes[row["comment_id"]][row["category"]] += 1
        years[row["comment_id"]] = row["year"]

    counts: dict[int, Counter[str]] = defaultdict(Counter)
    for comment_id, tally in votes.items():
        if sum(tally.values()) < min_votes:
            continue
        top = max(tally.values())
        tied = [c for c, n in tally.items() if n == top]
        winner = min(tied, key=_TIE_ORDER.index)
        counts[years[comment_id]][winner] += 1
    return counts


def _write_csv(
    path: Path, keyed_counts: dict[Any, Counter[str]], key_fields: list[str]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([*key_fields, "total", *CATEGORIES, "hostility_index"])
        for key in sorted(keyed_counts):
            counts = keyed_counts[key]
            total = sum(counts.values())
            if not total:
                continue
            key_cells = list(key) if isinstance(key, tuple) else [key]
            writer.writerow(
                [
                    *key_cells,
                    total,
                    *(f"{counts[c] / total:.4f}" for c in CATEGORIES),
                    f"{hostility_index(counts):.4f}",
                ]
            )
    print(f"wrote {path}", file=sys.stderr)


def analyze(
    in_path: Path, out_dir: Path, top_ranks: int = 0, min_votes: int = 1
) -> None:
    raw = list(read_jsonl(in_path))
    deduped = _dedupe(raw)
    if len(deduped) < len(raw):
        print(
            f"note: ignored {len(raw) - len(deduped)} duplicate (comment, model) "
            "labels, keeping the newest",
            file=sys.stderr,
        )
    rows = _filter(deduped, top_ranks)
    if not rows:
        sys.exit(f"no labeled rows found in {in_path}")

    coverage = Counter(Counter(r["comment_id"] for r in rows).values())
    print(
        "panel coverage (labels per comment -> comments): "
        + ", ".join(f"{k}: {n}" for k, n in sorted(coverage.items(), reverse=True)),
        file=sys.stderr,
    )

    consensus_counts = consensus(rows, min_votes)
    _write_csv(out_dir / "by_year_model.csv", by_model(rows), ["model", "year"])
    _write_csv(out_dir / "by_year_consensus.csv", consensus_counts, ["year"])

    # Human-readable summary of the consensus view.
    print(f"{'year':<6} {'total':<6} " + " ".join(f"{c:<22}" for c in CATEGORIES) + " hostility")
    for year, counts in sorted(consensus_counts.items()):
        total = sum(counts.values())
        cells = " ".join(f"{counts[c] / total:<22.3f}" for c in CATEGORIES)
        print(f"{year:<6} {total:<6} {cells} {hostility_index(counts):.3f}")
