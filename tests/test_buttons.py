import pytest
from core.buttons import (
    parse_inline_buttons,
    validate_url,
    build_inline_keyboard,
    buttons_to_raw_text,
)


def test_validate_url():
    # Valid URLs
    assert validate_url("https://example.com") is True
    assert validate_url("http://example.com/page?ref=123") is True
    assert validate_url("https://t.me/examplechannel") is True
    assert validate_url("tg://resolve?domain=telegram") is True

    # Invalid URLs
    assert validate_url("javascript:alert(1)") is False
    assert validate_url("ftp://example.com") is False
    assert validate_url("just_random_string") is False
    assert validate_url("") is False


def test_parse_simple_buttons():
    raw = (
        "Join Channel | https://t.me/example\n"
        "Visit Website | https://example.com"
    )
    rows, err = parse_inline_buttons(raw)
    assert err is None
    assert rows is not None
    assert len(rows) == 2
    assert rows[0] == [{"text": "Join Channel", "url": "https://t.me/example"}]
    assert rows[1] == [{"text": "Visit Website", "url": "https://example.com"}]


def test_parse_multi_column_buttons():
    raw = "Google | https://google.com && Bing | https://bing.com"
    rows, err = parse_inline_buttons(raw)
    assert err is None
    assert rows is not None
    assert len(rows) == 1
    assert len(rows[0]) == 2
    assert rows[0][0]["text"] == "Google"
    assert rows[0][1]["text"] == "Bing"


def test_parse_auto_prepend_https():
    raw = "My Site | mysite.org"
    rows, err = parse_inline_buttons(raw)
    assert err is None
    assert rows[0][0]["url"] == "https://mysite.org"


def test_parse_invalid_format():
    raw = "Invalid line without delimiter"
    rows, err = parse_inline_buttons(raw)
    assert rows is None
    assert "Invalid button format" in err


def test_parse_empty_text():
    raw = " | https://example.com"
    rows, err = parse_inline_buttons(raw)
    assert rows is None
    assert "text cannot be empty" in err


def test_parse_empty_url():
    raw = "Button | "
    rows, err = parse_inline_buttons(raw)
    assert rows is None
    assert "URL for button" in err


def test_build_inline_keyboard():
    rows = [
        [{"text": "Btn 1", "url": "https://link1.com"}, {"text": "Btn 2", "url": "https://link2.com"}],
        [{"text": "Btn 3", "url": "https://link3.com"}]
    ]
    kb = build_inline_keyboard(rows)
    assert kb is not None
    assert len(kb.inline_keyboard) == 2
    assert len(kb.inline_keyboard[0]) == 2
    assert kb.inline_keyboard[0][0].text == "Btn 1"
    assert kb.inline_keyboard[0][0].url == "https://link1.com"


def test_buttons_to_raw_text():
    rows = [
        [{"text": "Btn 1", "url": "https://link1.com"}, {"text": "Btn 2", "url": "https://link2.com"}],
        [{"text": "Btn 3", "url": "https://link3.com"}]
    ]
    raw = buttons_to_raw_text(rows)
    assert "Btn 1 | https://link1.com && Btn 2 | https://link2.com" in raw
    assert "Btn 3 | https://link3.com" in raw
