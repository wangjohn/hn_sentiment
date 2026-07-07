# hn-negativity

**Is Hacker News becoming more negative?** Specifically: have reactions to *things people built* shifted from celebration toward attack as HN has grown?

Prior work ([Dubach 2026](https://philippdubach.com/posts/65-of-hacker-news-posts-have-negative-sentiment-and-they-outperform/)) found that ~65% of HN posts register as negative and that negative posts earn ~27% more points — but that study was a single static snapshot. The longitudinal question is open. This repo answers it.

## Design

**Show HN as a natural experiment.** Show HN posts hold the post type constant across 15+ years: someone shipped something. If community norms shifted, the distribution of reactions to Show HN posts is where it shows up cleanly, without confounding from changing topic mix in general submissions.

1. **Fetch** (`cmd/fetch`): Sample ~200 Show HN posts per year (2012–2025) via the [Algolia HN Search API](https://hn.algolia.com/api/), stratified by month for temporal spread. Pull up to 10 top-level comments per post (top-level only — replies inherit tone from their parent).
2. **Classify** (`cmd/classify`): Label each comment with an LLM into six categories: `celebration`, `constructive_critique`, `dismissive_attack`, `nitpick`, `question`, `off_topic`. Categories beat raw sentiment scores: generic sentiment models miscalibrate on technical text (a detailed bug report reads "negative" but is a gift, not an attack).
3. **Analyze** (`cmd/analyze`): Per-year category proportions plus a **hostility index** = attacks ÷ (celebrations + critiques + attacks), i.e. attacks as a share of substantive reactions to the work itself.

## Usage

Requires Python 3.12+.

```bash
pip install -e .

# 1. Fetch (~1–2 hours, rate-limited politely; no API key needed)
hn-negativity fetch --start 2012 --end 2025 --per-year 200

# 2. Classify (resumable; ~30k comments ≈ a few dollars with Haiku)
export ANTHROPIC_API_KEY=sk-...
hn-negativity classify --workers 4

# Sanity-check the prompt on a small batch first:
hn-negativity classify --limit 200

# 3. Aggregate
hn-negativity analyze
# Also try: hn-negativity analyze --top-ranks 3
# (top-ranked comments proxy what the community upvotes to visibility)
```

Pipeline layout: `src/hn_negativity/` — `algolia.py` (API client), `fetch.py` (sampling), `classify.py` (LLM labeling), `analyze.py` (aggregation), `models.py` (shared dataclasses), `cli.py` (entry point).

## Known confounds & mitigations

| Confound | Mitigation |
|---|---|
| Topic mix shift (AI-era projects attract criticism regardless of norms) | Story titles are retained in the data; stratify by topic as a robustness check |
| Comment volume growth | We measure proportions, not counts; per-post comment cap is fixed |
| Moderation survivorship (flagged/dead comments missing from Algolia) | This *understates* negativity growth, so a positive trend survives it; the BigQuery path (`sql/`) retains dead/deleted flags to quantify it |
| Comment upvote scores are not public on HN | Comment rank within a thread (HN's ordering) is retained as a visibility proxy; use `-top-ranks` |
| Classifier drift on era-specific slang | Prompt is stance-based, not keyword-based; ambiguous cases resolve toward the less negative label (conservative against the hypothesis) |
| LLM classifier reliability | Spot-check a sample by hand; optionally re-run with a second model and report agreement |

## Data schema

`data/comments.jsonl` — one comment per line:

```json
{"story_id":"...","story_title":"Show HN: ...","story_points":42,"year":2014,"comment_id":123,"rank":1,"author":"...","text":"..."}
```

`data/labeled.jsonl` adds `"category"`. `results/by_year.csv` is the aggregate.

## License

MIT
