import pytest

from hn_sentiment.classify import parse_category


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ('{"category": "question"}', "question"),
        ('```json\n{"category": "celebration"}\n```', "celebration"),
        ('{"category": "Dismissive Attack"}', "dismissive_attack"),
        ("nitpick", "nitpick"),
        ('"off_topic"', "off_topic"),
        ("Question", "question"),
        (
            'Here you go: {"category": "constructive_critique"} — hope that helps',
            "constructive_critique",
        ),
        ('{"category": "positive"}', None),
        ("I cannot classify this comment.", None),
        ("", None),
        ('{"stance": "question"}', None),
    ],
)
def test_parse_category(response: str, expected: str | None) -> None:
    assert parse_category(response) == expected
