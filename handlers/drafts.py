import html
import logging
from telegram import Update
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import storage, PostDraft
from core.buttons import parse_inline_buttons
from core.formatter import extract_content_and_buttons
from core.staging_ui import send_draft_staging
from core.topics import topic_manager

logger = logging.getLogger(__name__)


async def handle_incoming_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Process incoming messages (text, photos, videos, documents) from authorized admins in private chat.
    Handles:
      1. Button syntax submission (if in waiting_buttons state).
      2. Content replacement (if in waiting_content state).
      3. Manual topic ID entry (if in waiting_topic state).
      4. New draft staging (standard mode).
    """
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    config: BotConfig = context.bot_data["config"]

    # Only process in private chat and for admins
    if not chat or chat.type != "private" or not user or not config.is_admin(user.id):
        return

    existing_draft = storage.get_draft(user.id)
    current_state = storage.get_state(user.id)

    # -------------------------------------------------------------
    # Case 1: Admin is submitting inline button definitions
    # -------------------------------------------------------------
    if current_state == "waiting_buttons" and existing_draft:
        if not message.text:
            await message.reply_text(
                "⚠️ Please send the buttons as text in <code>Text | URL</code> format.",
                parse_mode="HTML"
            )
            return

        button_rows, err = parse_inline_buttons(message.text)
        if err:
            await message.reply_text(
                f"❌ <b>Invalid Button Syntax:</b>\n{err}\n\n"
                "Please fix the format and send again, or use /cancel to abort.",
                parse_mode="HTML"
            )
            return

        existing_draft.buttons = button_rows or []
        existing_draft.buttons_raw = message.text
        existing_draft.state = "staging"
        storage.save_draft(existing_draft)

        await message.reply_text("✅ Buttons successfully updated!", parse_mode="HTML")
        await send_draft_staging(context.bot, chat.id, existing_draft, config)
        return

    # -------------------------------------------------------------
    # Case 2: Admin is replacing content/media for existing draft
    # -------------------------------------------------------------
    if current_state == "waiting_content" and existing_draft:
        msg_type, file_id, raw_html = extract_message_payload(message)
        if not msg_type:
            await message.reply_text(
                "⚠️ Unsupported message type. Please send text, photo, video, or document.",
                parse_mode="HTML"
            )
            return

        content, buttons_part = extract_content_and_buttons(raw_html)
        existing_draft.message_type = msg_type
        existing_draft.file_id = file_id
        existing_draft.content_html = content
        existing_draft.state = "staging"

        # If admin also provided buttons in this update, parse them too
        if buttons_part:
            button_rows, err = parse_inline_buttons(buttons_part)
            if not err and button_rows:
                existing_draft.buttons = button_rows
                existing_draft.buttons_raw = buttons_part

        storage.save_draft(existing_draft)
        await message.reply_text("✅ Post content updated!", parse_mode="HTML")
        await send_draft_staging(context.bot, chat.id, existing_draft, config)
        return

    # -------------------------------------------------------------
    # Case 3: Admin is entering a manual topic ID / name
    # -------------------------------------------------------------
    if current_state == "waiting_topic" and existing_draft:
        raw_text = (message.text or "").strip()
        parts = raw_text.split(None, 1)
        if not parts or not parts[0].isdigit():
            await message.reply_text(
                "❌ Please send a valid numeric topic ID (e.g. <code>42</code> or <code>42 Announcements</code>).\n"
                "You can also use /cancel to return to the preview.",
                parse_mode="HTML"
            )
            return

        tid = int(parts[0])
        tname = parts[1].strip() if len(parts) > 1 else (
            "General" if tid == 1 else f"Topic #{tid}"
        )
        topic_manager.record_topic(existing_draft.target_chat_id, tid, name=tname)
        existing_draft.target_topic_id = tid
        existing_draft.target_topic_name = tname
        existing_draft.send_to_all_topics = False
        existing_draft.state = "staging"
        storage.save_draft(existing_draft)

        await message.reply_text(
            f"✅ Topic set to <b>{html.escape(tname)}</b> (ID: <code>{tid}</code>)!",
            parse_mode="HTML"
        )
        await send_draft_staging(context.bot, chat.id, existing_draft, config)
        return

    # -------------------------------------------------------------
    # Case 4: Creating a fresh draft or staging a new message
    # -------------------------------------------------------------
    msg_type, file_id, raw_html = extract_message_payload(message)
    if not msg_type:
        await message.reply_text(
            "⚠️ Unsupported message type. Please send text, photo, video, document, or animation.",
            parse_mode="HTML"
        )
        return

    content, buttons_part = extract_content_and_buttons(raw_html)
    button_rows = []
    buttons_raw_str = ""

    if buttons_part:
        parsed_rows, btn_err = parse_inline_buttons(buttons_part)
        if not btn_err and parsed_rows:
            button_rows = parsed_rows
            buttons_raw_str = buttons_part
        elif btn_err:
            await message.reply_text(
                f"⚠️ Note: Inline buttons could not be parsed:\n{btn_err}\n"
                "You can configure buttons using the <b>Set Buttons</b> button.",
                parse_mode="HTML"
            )

    # Determine default target chat
    target_name = "Default"
    target_id = config.target_chat_id or ""
    if config.target_chats:
        target_name = next(iter(config.target_chats))
        target_id = config.target_chats[target_name]

    # Determine default topic if configured
    default_tid = config.default_topic_id
    default_tname = None
    if default_tid is not None:
        default_tname = config.target_topics.get(default_tid, f"Topic #{default_tid}")

    # Clean up previous draft messages if overwriting
    if existing_draft:
        if existing_draft.preview_message_id:
            try:
                await context.bot.delete_message(chat_id=chat.id, message_id=existing_draft.preview_message_id)
            except Exception:
                pass
        if existing_draft.control_message_id:
            try:
                await context.bot.delete_message(chat_id=chat.id, message_id=existing_draft.control_message_id)
            except Exception:
                pass

    new_draft = PostDraft(
        user_id=user.id,
        chat_id=chat.id,
        message_type=msg_type,
        file_id=file_id,
        content_html=content,
        buttons_raw=buttons_raw_str,
        buttons=button_rows,
        target_chat_name=target_name,
        target_chat_id=target_id,
        target_topic_id=default_tid,
        target_topic_name=default_tname,
        send_to_all_topics=False,
        include_footer=config.append_footer_by_default,
        state="staging"
    )

    storage.save_draft(new_draft)
    await send_draft_staging(context.bot, chat.id, new_draft, config)


def extract_message_payload(message) -> tuple[str | None, str | None, str]:
    """
    Extract message type, file_id, and HTML text/caption from a Telegram Message.
    """
    if message.photo:
        return "photo", message.photo[-1].file_id, message.caption_html or ""
    elif message.video:
        return "video", message.video.file_id, message.caption_html or ""
    elif message.document:
        return "document", message.document.file_id, message.caption_html or ""
    elif message.animation:
        return "animation", message.animation.file_id, message.caption_html or ""
    elif message.text:
        return "text", None, message.text_html or ""
    return None, None, ""
