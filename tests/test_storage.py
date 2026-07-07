from hn_sentiment.storage import append_jsonl, read_jsonl


def test_read_missing_file_yields_nothing(tmp_path):
    assert list(read_jsonl(tmp_path / "absent.jsonl")) == []


def test_append_then_read_roundtrip(tmp_path):
    path = tmp_path / "rows.jsonl"
    append_jsonl(path, {"a": 1})
    append_jsonl(path, {"b": "café"})
    assert list(read_jsonl(path)) == [{"a": 1}, {"b": "café"}]


def test_append_creates_parent_dirs(tmp_path):
    path = tmp_path / "nested" / "dir" / "rows.jsonl"
    append_jsonl(path, {"a": 1})
    assert list(read_jsonl(path)) == [{"a": 1}]
