"""Analyze stage: aggregate labeled comments into per-year proportions."""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .models import CATEGORIES, SUBSTANTIVE
from .storage import read_jsonl


def aggregate(in_path: Path, top_ranks: int = 0) -> dict[int, Counter[str]]:
    """Count categories per year, optionally restricted to top-ranked comments."""
    counts: dict[int, Counter[str]] = defaultdict(Counter)
    for row in read_jsonl(in_path):
        if top_ranks and row["rank"] > top_ranks:
            continue
        counts[row["year"]][row["category"]] += 1
    return counts


def hostility_index(year_counts: Counter[str]) -> float:
    """Attacks as a share of substantive reactions to the work itself."""
    substantive = sum(year_counts[c] for c in SUBSTANTIVE)
    return year_counts["dismissive_attack"] / substantive if substantive else 0.0


def analyze(in_path: Path, out_path: Path, top_ranks: int = 0) -> None:
    counts = aggregate(in_path, top_ranks)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    header = ["year", "total", *CATEGORIES, "hostility_index"]
    print(" ".join(f"{h:<22}" if h in CATEGORIES else f"{h:<6}" for h in header))

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for year in sorted(counts):
            year_counts = counts[year]
            total = sum(year_counts.values())
            if not total:
                continue
            proportions = [year_counts[c] / total for c in CATEGORIES]
            hostility = hostility_index(year_counts)
            writer.writerow(
                [year, total, *(f"{p:.4f}" for p in proportions), f"{hostility:.4f}"]
            )
            cells = " ".join(f"{p:<22.3f}" for p in proportions)
            print(f"{year:<6} {total:<6} {cells} {hostility:.3f}")

    print(f"wrote {out_path}", file=sys.stderr)
