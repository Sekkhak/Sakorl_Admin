import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram import Bot, Message, Chat
from telegram.error import BadRequest
from core.storage import PostDraft
from core.topics import ForumTopic
from core.publisher import (
    generate_telegram_post_link,
    dispatch_post,
    dispatch_post_all_topics,
)


def test_generate_telegram_post_link_with_topic():
    # Private supergroup with topic
    link1 = generate_telegram_post_link("-1001234567890", 999, topic_id=42)
    assert link1 == "https://t.me/c/1234567890/42/999"

    # Private supergroup without topic
    link2 = generate_telegram_post_link("-1001234567890", 999)
    assert link2 == "https://t.me/c/1234567890/999"

    # Public username with topic
    link3 = generate_telegram_post_link("@mychannel", 100, topic_id=15)
    assert link3 == "https://t.me/mychannel/15/100"

    # Chat username with topic
    link4 = generate_telegram_post_link("-1001234567890", 50, chat_username="pubgroup", topic_id=7)
    assert link4 == "https://t.me/pubgroup/7/50"


@pytest.mark.asyncio
async def test_dispatch_post_with_topic_id():
    bot = AsyncMock(spec=Bot)
    mock_msg = MagicMock(spec=Message)
    mock_msg.message_id = 123
    mock_msg.chat = MagicMock(spec=Chat)
    mock_msg.chat.username = None
    bot.send_message.return_value = mock_msg

    draft = PostDraft(
        user_id=1,
        chat_id=1,
        message_type="text",
        content_html="Hello Topic!",
        target_chat_id="-1001234567890",
        target_topic_id=42
    )

    sent, link, err = await dispatch_post(bot, draft, topic_id=42)
    assert err is None
    assert sent is not None
    assert link == "https://t.me/c/1234567890/42/123"

    # Verify message_thread_id was passed
    bot.send_message.assert_called_once()
    kwargs = bot.send_message.call_args[1]
    assert kwargs["message_thread_id"] == 42
    assert kwargs["chat_id"] == "-1001234567890"


@pytest.mark.asyncio
async def test_dispatch_post_all_topics_success():
    bot = AsyncMock(spec=Bot)

    def side_effect(*args, **kwargs):
        m = MagicMock(spec=Message)
        m.message_id = kwargs.get("message_thread_id", 0) * 10
        m.chat = MagicMock(spec=Chat)
        m.chat.username = None
        return m

    bot.send_message.side_effect = side_effect

    draft = PostDraft(
        user_id=1,
        chat_id=1,
        message_type="text",
        content_html="Broadcast to all topics!",
        target_chat_id="-1001234567890",
        send_to_all_topics=True
    )

    topics = [
        ForumTopic(thread_id=1, name="General", chat_id="-1001234567890"),
        ForumTopic(thread_id=10, name="Updates", chat_id="-1001234567890"),
        ForumTopic(thread_id=20, name="Chat", chat_id="-1001234567890"),
    ]

    successes, failures, fatal = await dispatch_post_all_topics(
        bot=bot,
        draft=draft,
        topics=topics,
        delay_between_topics=0.01  # Fast for tests
    )

    assert fatal is None
    assert len(failures) == 0
    assert len(successes) == 3
    assert bot.send_message.call_count == 3

    # Check links
    assert successes[0][2] == "https://t.me/c/1234567890/1/10"
    assert successes[1][2] == "https://t.me/c/1234567890/10/100"
    assert successes[2][2] == "https://t.me/c/1234567890/20/200"


@pytest.mark.asyncio
async def test_dispatch_post_all_topics_partial_failure():
    bot = AsyncMock(spec=Bot)

    def side_effect(*args, **kwargs):
        tid = kwargs.get("message_thread_id")
        if tid == 13:
            raise BadRequest("message thread not found")
        m = MagicMock(spec=Message)
        m.message_id = 99
        m.chat = MagicMock(spec=Chat)
        m.chat.username = None
        return m

    bot.send_message.side_effect = side_effect

    draft = PostDraft(
        user_id=1,
        chat_id=1,
        message_type="text",
        content_html="Broadcast test",
        target_chat_id="-1001234567890",
        send_to_all_topics=True
    )

    topics = [
        ForumTopic(thread_id=1, name="General", chat_id="-1001234567890"),
        ForumTopic(thread_id=13, name="Deleted Topic", chat_id="-1001234567890"),
        ForumTopic(thread_id=25, name="Chat", chat_id="-1001234567890"),
    ]

    successes, failures, fatal = await dispatch_post_all_topics(
        bot=bot,
        draft=draft,
        topics=topics,
        delay_between_topics=0.01
    )

    assert fatal is None
    assert len(successes) == 2
    assert len(failures) == 1
    assert failures[0][0].thread_id == 13
    assert "not found" in failures[0][1]


@pytest.mark.asyncio
async def test_dispatch_post_all_topics_empty():
    bot = AsyncMock(spec=Bot)
    draft = PostDraft(
        user_id=1,
        chat_id=1,
        message_type="text",
        content_html="Empty topics test",
        target_chat_id="-1001234567890",
        send_to_all_topics=True
    )

    successes, failures, fatal = await dispatch_post_all_topics(
        bot=bot,
        draft=draft,
        topics=[],
        delay_between_topics=0.01
    )
    assert fatal is not None
    assert "No topics found" in fatal
    assert len(successes) == 0

