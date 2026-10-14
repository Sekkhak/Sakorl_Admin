import pytest
from core.formatter import (
    extract_content_and_buttons,
    apply_layout,
    format_admin_preview_header,
    MAX_TEXT_LENGTH,
    MAX_CAPTION_LENGTH,
)


def test_extract_content_and_buttons_with_delimiter():
    raw = (
        "Here is the announcement.\n"
        "---buttons---\n"
        "Join | https://t.me/example"
    )
    content, buttons = extract_content_and_buttons(raw)
    assert content == "Here is the announcement."
    assert buttons == "Join | https://t.me/example"


def test_extract_content_without_delimiter():
    raw = "Just simple text with no buttons delimiter."
    content, buttons = extract_content_and_buttons(raw)
    assert content == raw
    assert buttons is None


def test_apply_layout_with_footer():
    content = "Hello World"
    footer = "📢 Powered by MyBot"
    formatted, warn = apply_layout(content, footer=footer, include_footer=True)
    assert "Hello World" in formatted
    assert "📢 Powered by MyBot" in formatted
    assert warn is None


def test_apply_layout_footer_disabled():
    content = "Hello World"
    footer = "📢 Powered by MyBot"
    formatted, warn = apply_layout(content, footer=footer, include_footer=False)
    assert formatted == "Hello World"
    assert "Powered by MyBot" not in formatted
    assert warn is None


def test_apply_layout_length_warning():
    long_caption = "A" * (MAX_CAPTION_LENGTH + 50)
    formatted, warn = apply_layout(long_caption, is_caption=True)
    assert warn is not None
    assert "exceeds Telegram's limit" in warn


def test_format_admin_preview_header():
    header = format_admin_preview_header(
        message_type="photo",
        target_name="Main Group",
        target_id="-1001234567890",
        has_buttons=True,
        footer_enabled=True,
        warning=None
    )
    assert "Post Staging Area" in header
    assert "Photo Post" in header
    assert "Main Group" in header
    assert "Attached" in header
    assert "Enabled" in header
