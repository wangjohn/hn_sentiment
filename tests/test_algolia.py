from hn_sentiment.algolia import clean_html


def test_clean_html_strips_tags_and_breaks_paragraphs():
    raw = 'First<p>Second <i>styled</i> and <a href="http://x.com">link</a>'
    assert clean_html(raw) == "First\nSecond styled and link"


def test_clean_html_preserves_user_escaped_code():
    # A user who typed <div> has it HTML-escaped by HN; it must survive
    # tag stripping (which is why unescape runs after the tag regex).
    raw = "use &lt;div&gt; &amp; enjoy"
    assert clean_html(raw) == "use <div> & enjoy"


def test_clean_html_strips_surrounding_whitespace():
    assert clean_html("<p>hello<p>") == "hello"
