import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram import Update, User, Chat, Message, CallbackQuery
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import DraftStorage, PostDraft
from handlers.commands import start_command, id_command, cancel_command, clearbuttons_command
from handlers.drafts import handle_incoming_message
from handlers.callbacks import handle_callback_query


@pytest.fixture
def test_config():
    return BotConfig(
        bot_token="123456:TEST_TOKEN",
        admin_ids=[12345],
        target_chat_id="-1001234567890",
        target_chats={"Default": "-1001234567890"},
        default_footer="Follow us!",
        append_footer_by_default=True
    )


@pytest.fixture
def mock_context(test_config):
    context = MagicMock(spec=ContextTypes.DEFAULT_TYPE)
    context.bot_data = {"config": test_config}
    context.bot = AsyncMock()
    return context


@pytest.mark.asyncio
async def test_start_command_unauthorized(mock_context):
    update = MagicMock(spec=Update)
    update.effective_user = User(id=99999, first_name="Intruder", is_bot=False)
    update.effective_chat = Chat(id=99999, type="private")
    update.message = AsyncMock(spec=Message)

    await start_command(update, mock_context)
    update.message.reply_text.assert_called_once()
    assert "Access Denied" in update.message.reply_text.call_args[0][0]


@pytest.mark.asyncio
async def test_start_command_authorized_admin(mock_context):
    update = MagicMock(spec=Update)
    update.effective_user = User(id=12345, first_name="SuperAdmin", is_bot=False)
    update.effective_chat = Chat(id=12345, type="private")
    update.message = AsyncMock(spec=Message)

    await start_command(update, mock_context)
    update.message.reply_text.assert_called_once()
    assert "Welcome" in update.message.reply_text.call_args[0][0]


@pytest.mark.asyncio
async def test_id_command(mock_context):
    update = MagicMock(spec=Update)
    update.effective_user = User(id=12345, first_name="SuperAdmin", is_bot=False)
    update.effective_chat = Chat(id=-1001234567890, title="My Group", type="supergroup")
    update.message = AsyncMock(spec=Message)
    update.message.reply_to_message = None

    await id_command(update, mock_context)
    update.message.reply_text.assert_called_once()
    text = update.message.reply_text.call_args[0][0]
    assert "12345" in text
    assert "-1001234567890" in text


@pytest.mark.asyncio
async def test_staging_draft_from_text_message(mock_context, monkeypatch):
    import core.storage
    test_storage = DraftStorage(persistence_file="/tmp/test_staging_draft.json")
    monkeypatch.setattr(core.storage, "storage", test_storage)
    import handlers.drafts
    monkeypatch.setattr(handlers.drafts, "storage", test_storage)

    update = MagicMock(spec=Update)
    update.effective_user = User(id=12345, first_name="Admin", is_bot=False)
    update.effective_chat = Chat(id=12345, type="private")

    msg = MagicMock(spec=Message)
    msg.text = "Hello Community!\n---buttons---\nJoin | https://t.me/example"
    msg.text_html = "Hello Community!\n---buttons---\nJoin | https://t.me/example"
    msg.photo = None
    msg.video = None
    msg.document = None
    msg.animation = None
    update.effective_message = msg

    await handle_incoming_message(update, mock_context)

    draft = test_storage.get_draft(12345)
    assert draft is not None
    assert draft.content_html == "Hello Community!"
    assert len(draft.buttons) == 1
    assert draft.buttons[0][0]["text"] == "Join"
    assert draft.buttons[0][0]["url"] == "https://t.me/example"


@pytest.mark.asyncio
async def test_callback_cancel_draft(mock_context, monkeypatch):
    import core.storage
    test_storage = DraftStorage(persistence_file="/tmp/test_cancel_draft.json")
    monkeypatch.setattr(core.storage, "storage", test_storage)
    import handlers.callbacks
    monkeypatch.setattr(handlers.callbacks, "storage", test_storage)

    # Seed a draft
    draft = PostDraft(
        user_id=12345,
        chat_id=12345,
        content_html="Sample post",
        target_chat_id="-1001234567890"
    )
    test_storage.save_draft(draft)
    assert test_storage.get_draft(12345) is not None

    update = MagicMock(spec=Update)
    update.effective_user = User(id=12345, first_name="Admin", is_bot=False)
    update.effective_chat = Chat(id=12345, type="private")

    query = AsyncMock(spec=CallbackQuery)
    query.data = "pub:cancel"
    query.message = AsyncMock(spec=Message)
    update.callback_query = query

    await handle_callback_query(update, mock_context)

    assert test_storage.get_draft(12345) is None
    query.edit_message_text.assert_called_once()
    called_text = (
        query.edit_message_text.call_args[0][0]
        if query.edit_message_text.call_args[0]
        else query.edit_message_text.call_args[1].get("text", "")
    )
    assert "Draft Discarded" in called_text
