import pytest
from config import parse_admin_ids, parse_target_chats, BotConfig
from core.publisher import generate_telegram_post_link


def test_parse_admin_ids():
    raw = "12345, 67890; 112233"
    ids = parse_admin_ids(raw)
    assert ids == [12345, 67890, 112233]

    empty = parse_admin_ids("")
    assert empty == []


def test_parse_target_chats():
    raw = "Main Group:-1001234567890, Announcements:-1009876543210"
    targets = parse_target_chats(raw, default_chat_id="-1001111111111")
    assert targets["Default"] == "-1001111111111"
    assert targets["Main Group"] == "-1001234567890"
    assert targets["Announcements"] == "-1009876543210"


def test_admin_whitelist_check():
    config = BotConfig(
        bot_token="test_token",
        admin_ids=[12345, 67890]
    )
    assert config.is_admin(12345) is True
    assert config.is_admin(67890) is True
    assert config.is_admin(99999) is False


def test_generate_telegram_post_link():
    # Supergroup with -100 prefix
    link = generate_telegram_post_link("-1001234567890", 42)
    assert link == "https://t.me/c/1234567890/42"

    # Public channel by @username
    link_public = generate_telegram_post_link("@mychannel", 100)
    assert link_public == "https://t.me/mychannel/100"

    # With chat_username provided from API
    link_username = generate_telegram_post_link("-1001234567890", 55, chat_username="awesomegroup")
    assert link_username == "https://t.me/awesomegroup/55"
