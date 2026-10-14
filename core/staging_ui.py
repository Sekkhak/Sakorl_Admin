import logging
from typing import Optional
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Message
from telegram.error import TelegramError
from config import BotConfig
from core.storage import PostDraft, storage
from core.buttons import build_inline_keyboard
from core.formatter import apply_layout, format_admin_preview_header

logger = logging.getLogger(__name__)


def build_control_keyboard(draft: PostDraft, config: BotConfig) -> InlineKeyboardMarkup:
    """Build the administrative action keyboard for the staging control panel."""
    buttons = [
        [InlineKeyboardButton("🚀 Publish Now", callback_data="pub:publish")],
        [
            InlineKeyboardButton("🔘 Set Buttons", callback_data="pub:edit_buttons"),
            InlineKeyboardButton("📝 Edit Content", callback_data="pub:edit_content"),
        ],
    ]

    # Row 3: Options (Footer and Destination)
    option_row = []
    footer_label = "🏷️ Footer: ON" if draft.include_footer else "🏷️ Footer: OFF"
    option_row.append(InlineKeyboardButton(footer_label, callback_data="pub:toggle_footer"))

    if len(config.target_chats) > 1:
        option_row.append(InlineKeyboardButton(f"🎯 Target ({draft.target_chat_name})", callback_data="pub:choose_target"))

    if option_row:
        buttons.append(option_row)

    # Row 4: Cancel draft
    buttons.append([InlineKeyboardButton("❌ Discard Draft", callback_data="pub:cancel")])

    return InlineKeyboardMarkup(buttons)


async def send_draft_staging(
    bot: Bot,
    chat_id: int,
    draft: PostDraft,
    config: BotConfig
) -> None:
    """
    Render a clean two-part staging view in the admin's private chat:
      Part 1: The exact WYSIWYG live preview of the post with inline buttons.
      Part 2: The administrative control panel with action buttons.
    """
    # Clean up previous preview/control messages if present to avoid clutter
    if draft.preview_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=draft.preview_message_id)
        except Exception:
            pass
    if draft.control_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=draft.control_message_id)
        except Exception:
            pass

    # 1. Format the content for preview
    is_caption = draft.message_type != "text"
    text_content, warning = apply_layout(
        content=draft.content_html,
        footer=config.default_footer,
        include_footer=draft.include_footer,
        is_caption=is_caption
    )
    user_keyboard = build_inline_keyboard(draft.buttons)

    # 2. Dispatch Live Preview
    preview_msg: Optional[Message] = None
    try:
        if draft.message_type == "text":
            preview_msg = await bot.send_message(
                chat_id=chat_id,
                text=text_content or "<i>[Empty Text Post]</i>",
                parse_mode="HTML",
                reply_markup=user_keyboard,
                disable_web_page_preview=False
            )
        elif draft.message_type == "photo":
            preview_msg = await bot.send_photo(
                chat_id=chat_id,
                photo=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=user_keyboard
            )
        elif draft.message_type == "video":
            preview_msg = await bot.send_video(
                chat_id=chat_id,
                video=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=user_keyboard
            )
        elif draft.message_type == "document":
            preview_msg = await bot.send_document(
                chat_id=chat_id,
                document=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=user_keyboard
            )
        elif draft.message_type == "animation":
            preview_msg = await bot.send_animation(
                chat_id=chat_id,
                animation=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=user_keyboard
            )
    except TelegramError as e:
        logger.error("Failed to render preview message: %s", e)
        # Fallback to plain text with error notice
        preview_msg = await bot.send_message(
            chat_id=chat_id,
            text=f"⚠️ <b>Preview Formatting Error:</b> {e.message}\n\n<code>{text_content}</code>",
            parse_mode="HTML",
            reply_markup=user_keyboard
        )

    # 3. Send Control Panel
    control_text = format_admin_preview_header(
        message_type=draft.message_type,
        target_name=draft.target_chat_name,
        target_id=draft.target_chat_id,
        has_buttons=bool(draft.buttons),
        footer_enabled=draft.include_footer and bool(config.default_footer),
        warning=warning
    )
    control_markup = build_control_keyboard(draft, config)
    control_msg = await bot.send_message(
        chat_id=chat_id,
        text=control_text,
        parse_mode="HTML",
        reply_markup=control_markup
    )

    # 4. Update draft state with message IDs
    draft.preview_message_id = preview_msg.message_id if preview_msg else None
    draft.control_message_id = control_msg.message_id if control_msg else None
    draft.state = "staging"
    storage.save_draft(draft)
