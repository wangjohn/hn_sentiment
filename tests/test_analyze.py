from collections import Counter

from hn_sentiment.analyze import _dedupe, by_model, consensus, hostility_index


def row(comment_id, category, model="m", year=2020, rank=1):
    return {
        "comment_id": comment_id,
        "model": model,
        "year": year,
        "rank": rank,
        "category": category,
    }


def test_consensus_majority_wins():
    rows = [
        row(1, "celebration", "a"),
        row(1, "dismissive_attack", "b"),
        row(1, "dismissive_attack", "c"),
    ]
    assert consensus(rows) == {2020: Counter({"dismissive_attack": 1})}


def test_consensus_tie_breaks_toward_less_negative():
    rows = [row(1, "dismissive_attack", "a"), row(1, "question", "b")]
    assert consensus(rows)[2020] == Counter({"question": 1})


def test_consensus_min_votes_excludes_thin_panels():
    rows = [row(1, "celebration", "a"), row(2, "nitpick", "a"), row(2, "nitpick", "b")]
    result = consensus(rows, min_votes=2)
    assert result[2020] == Counter({"nitpick": 1})
    assert sum(result[2020].values()) == 1


def test_consensus_groups_by_year():
    rows = [row(1, "question", year=2015), row(2, "celebration", year=2016)]
    result = consensus(rows)
    assert result[2015] == Counter({"question": 1})
    assert result[2016] == Counter({"celebration": 1})


def test_dedupe_keeps_newest_label():
    rows = [row(1, "question"), row(1, "celebration")]
    assert _dedupe(rows) == [row(1, "celebration")]


def test_by_model_groups_by_model_and_year():
    rows = [
        row(1, "question", "a", 2019),
        row(2, "question", "a", 2019),
        row(3, "nitpick", "b", 2020),
    ]
    counts = by_model(rows)
    assert counts[("a", 2019)] == Counter({"question": 2})
    assert counts[("b", 2020)] == Counter({"nitpick": 1})


def test_hostility_index():
    counts = Counter(
        {
            "celebration": 2,
            "constructive_critique": 1,
            "dismissive_attack": 1,
            "question": 5,
        }
    )
    assert hostility_index(counts) == 0.25


def test_hostility_index_no_substantive_reactions():
    assert hostility_index(Counter({"question": 3})) == 0.0
