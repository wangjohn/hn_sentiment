"""Command-line interface: hn-sentiment {fetch,classify,analyze}."""

from __future__ import annotations

import argparse
from pathlib import Path

from .analyze import analyze
from .classify import DEFAULT_MODELS, classify_all
from .fetch import fetch

COMMENTS = Path("data/comments.jsonl")
LABELED = Path("data/labeled.jsonl")
RESULTS_DIR = Path("results")
PROMPT = Path("prompts/classify.txt")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hn-sentiment")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="sample Show HN posts and comments")
    p_fetch.add_argument("--start", type=int, default=2012, help="first year to sample")
    p_fetch.add_argument("--end", type=int, default=2025, help="last year to sample")
    p_fetch.add_argument(
        "--per-year", type=int, default=200, help="posts sampled per year"
    )
    p_fetch.add_argument(
        "--comments-per-post",
        type=int,
        default=10,
        help="top-level comments kept per post",
    )
    p_fetch.add_argument(
        "--min-comments",
        type=int,
        default=3,
        help="minimum total comments for a post to qualify",
    )
    p_fetch.add_argument("--seed", type=int, default=42, help="sampling RNG seed")
    p_fetch.add_argument(
        "--fresh",
        action="store_true",
        help="discard existing output instead of resuming",
    )
    p_fetch.add_argument("--out", type=Path, default=COMMENTS, help="output JSONL path")

    p_classify = sub.add_parser("classify", help="label comment stances via OpenRouter")
    p_classify.add_argument(
        "--in", dest="in_path", type=Path, default=COMMENTS, help="input comments JSONL"
    )
    p_classify.add_argument(
        "--out", type=Path, default=LABELED, help="output labels JSONL"
    )
    p_classify.add_argument(
        "--prompt", type=Path, default=PROMPT, help="system prompt file"
    )
    p_classify.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help="comma-separated OpenRouter model IDs",
    )
    p_classify.add_argument(
        "--workers", type=int, default=8, help="concurrent requests"
    )
    p_classify.add_argument(
        "--limit",
        type=int,
        default=0,
        help="stop after N (comment, model) pairs (0 = no limit)",
    )

    p_analyze = sub.add_parser("analyze", help="aggregate per-year proportions")
    p_analyze.add_argument(
        "--in", dest="in_path", type=Path, default=LABELED, help="input labels JSONL"
    )
    p_analyze.add_argument(
        "--out-dir", type=Path, default=RESULTS_DIR, help="directory for CSV output"
    )
    p_analyze.add_argument(
        "--top-ranks",
        type=int,
        default=0,
        help="only use comments ranked <= N within their post (0 = all)",
    )
    p_analyze.add_argument(
        "--min-votes",
        type=int,
        default=1,
        help="consensus: require at least N model labels per comment",
    )

    return parser


def main() -> None:
    args = build_parser().parse_args()
    match args.command:
        case "fetch":
            fetch(
                out_path=args.out,
                start_year=args.start,
                end_year=args.end,
                per_year=args.per_year,
                comments_per_post=args.comments_per_post,
                min_comments=args.min_comments,
                seed=args.seed,
                fresh=args.fresh,
            )
        case "classify":
            classify_all(
                in_path=args.in_path,
                out_path=args.out,
                prompt_path=args.prompt,
                models=tuple(m.strip() for m in args.models.split(",") if m.strip()),
                workers=args.workers,
                limit=args.limit,
            )
        case "analyze":
            analyze(
                in_path=args.in_path,
                out_dir=args.out_dir,
                top_ranks=args.top_ranks,
                min_votes=args.min_votes,
            )


if __name__ == "__main__":
    main()
