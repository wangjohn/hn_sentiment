# hn-sentiment

**How has the sentiment of Show HN comments changed over time?** A longitudinal analysis of how the Hacker News community responds to things people build.

Prior work ([Dubach 2026](https://philippdubach.com/posts/65-of-hacker-news-posts-have-negative-sentiment-and-they-outperform/)) found that ~65% of HN posts register as negative and that negative posts earn ~27% more points — but that study was a single static snapshot. The longitudinal question is open. This repo answers it.

## Design

**Show HN as a natural experiment.** Show HN posts hold the post type constant across 15+ years: someone shipped something. If community norms shifted, the distribution of reactions to Show HN posts is where it shows up cleanly, without confounding from changing topic mix in general submissions.

1. **Fetch**: Sample ~200 Show HN posts per year (2012–2025) via the [Algolia HN Search API](https://hn.algolia.com/api/), stratified by month (round-robin draw over the full monthly candidate pool) for temporal spread. Pull up to 10 top-level comments per post (top-level only — replies inherit tone from their parent), ordered by HN's display ranking from the [official HN API](https://github.com/HackerNews/API) — Algolia alone returns comments chronologically, which would make comment rank meaningless as a visibility signal.
2. **Classify**: Label each comment's stance via [OpenRouter](https://openrouter.ai/), which routes to models from multiple providers behind one API. The default panel is deliberately heterogeneous — Claude Haiku (Anthropic), GPT-4o mini (OpenAI), Gemini Flash (Google), and Llama 3.3 70B (open source) — so no single vendor's calibration drives the result. Six stance categories: `celebration`, `constructive_critique`, `dismissive_attack`, `nitpick`, `question`, `off_topic`. Categories beat raw sentiment scores: generic sentiment models miscalibrate on technical text (a detailed bug report reads "negative" but is a gift, not an attack).
3. **Analyze**: Two views — per-model trends (to check whether the trend is robust across model calibrations) and a consensus view (majority vote per comment, ties resolved toward the less negative label). Each includes per-year category proportions plus a **hostility index** = attacks ÷ (celebrations + critiques + attacks).

## Usage

Requires Python 3.12+ and an [OpenRouter API key](https://openrouter.ai/keys).

```bash
pip install -e .

# 1. Fetch (~1–2 hours, rate-limited politely; no API key needed)
#    Resumable: re-running skips already-fetched posts; --fresh starts over.
hn-sentiment fetch --start 2012 --end 2025 --per-year 200

# 2. Classify (temperature 0; resumable per comment × model)
export OPENROUTER_API_KEY=sk-or-...
hn-sentiment classify --workers 8

# Sanity-check the prompt on a small batch first:
hn-sentiment classify --limit 200

# Custom model panel (any OpenRouter model IDs):
hn-sentiment classify --models "anthropic/claude-haiku-4.5,qwen/qwen-2.5-72b-instruct"

# 3. Aggregate -> results/by_year_model.csv + results/by_year_consensus.csv
hn-sentiment analyze
# Also try: hn-sentiment analyze --top-ranks 3
#   (top-ranked comments proxy what the community upvotes to visibility)
# and: hn-sentiment analyze --min-votes 3
#   (drop comments labeled by fewer than 3 models from the consensus view)
```

Pipeline layout: `src/hn_sentiment/` — `algolia.py` (HN API client), `fetch.py` (sampling), `classify.py` (OpenRouter labeling), `analyze.py` (aggregation), `models.py` (shared dataclasses), `cli.py` (entry point).

## Known confounds & mitigations

| Confound | Mitigation |
|---|---|
| Topic mix shift (AI-era projects attract criticism regardless of norms) | Story titles are retained in the data; stratify by topic as a robustness check |
| Comment volume growth | We measure proportions, not counts; per-post comment cap is fixed |
| Moderation survivorship (flagged/dead comments missing from Algolia) | Growth in negativity would be *understated*, so a positive trend survives it; the BigQuery path (`sql/`) retains dead/deleted flags to quantify it |
| Comment upvote scores are not public on HN | Comment rank within a thread (HN's display ordering, taken from the official API's `kids` list) is retained as a visibility proxy; use `--top-ranks` |
| Single-model calibration bias | Multi-model panel across four providers; per-model CSV shows whether the trend holds for every model independently |
| Classifier drift on era-specific slang | Prompt is stance-based, not keyword-based; ambiguous cases and consensus ties resolve toward the less negative label |

## Data schema

`data/comments.jsonl` — one comment per line:

```json
{"story_id":"...","story_title":"Show HN: ...","story_points":42,"year":2014,"comment_id":123,"rank":1,"author":"...","text":"..."}
```

`data/labeled.jsonl` adds `"model"` and `"category"`. `results/` holds the aggregate CSVs.

## Development

```bash
pip install -e . --group dev
pytest
```

Note on caching: classification resumes by `(comment_id, model)`, so editing `prompts/classify.txt` does **not** invalidate existing labels — use a fresh `--out` (or delete `data/labeled.jsonl`) after prompt changes.

## License

MIT
