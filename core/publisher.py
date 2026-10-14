import logging
from typing import Optional, Tuple
from telegram import Bot, Message
from telegram.error import TelegramError, Forbidden, BadRequest, NetworkError
from core.storage import PostDraft
from core.buttons import build_inline_keyboard
from core.formatter import apply_layout

logger = logging.getLogger(__name__)


def generate_telegram_post_link(chat_id_or_username: str, message_id: int, chat_username: Optional[str] = None) -> Optional[str]:
    """
    Generate a direct web/app hyperlink to a published Telegram message.
    Supports public channels (@username) and private supergroups/channels (-100...).
    """
    if chat_username:
        return f"https://t.me/{chat_username.lstrip('@')}/{message_id}"

    target_str = str(chat_id_or_username).strip()
    if target_str.startswith("@"):
        return f"https://t.me/{target_str.lstrip('@')}/{message_id}"

    if target_str.startswith("-100"):
        # Private supergroup/channel link format: https://t.me/c/<id_without_-100>/<message_id>
        channel_numeric_id = target_str[4:]
        return f"https://t.me/c/{channel_numeric_id}/{message_id}"

    return None


async def dispatch_post(
    bot: Bot,
    draft: PostDraft,
    default_footer: str = ""
) -> Tuple[Optional[Message], Optional[str], Optional[str]]:
    """
    Dispatch a draft post to the target group or channel.

    Returns:
      (published_message, post_link, error_message)
    """
    target = draft.target_chat_id
    if not target:
        return None, None, "Target chat ID is not configured."

    # Prepare layout text/caption
    is_caption = draft.message_type != "text"
    text_content, warning = apply_layout(
        content=draft.content_html,
        footer=default_footer,
        include_footer=draft.include_footer,
        is_caption=is_caption
    )

    # Prepare inline keyboard
    reply_markup = build_inline_keyboard(draft.buttons)

    try:
        sent_message: Optional[Message] = None

        if draft.message_type == "text":
            sent_message = await bot.send_message(
                chat_id=target,
                text=text_content or " ",
                parse_mode="HTML",
                reply_markup=reply_markup,
                disable_web_page_preview=False
            )
        elif draft.message_type == "photo":
            sent_message = await bot.send_photo(
                chat_id=target,
                photo=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "video":
            sent_message = await bot.send_video(
                chat_id=target,
                video=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "document":
            sent_message = await bot.send_document(
                chat_id=target,
                document=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "animation":
            sent_message = await bot.send_animation(
                chat_id=target,
                animation=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        else:
            return None, None, f"Unsupported message type: '{draft.message_type}'"

        if not sent_message:
            return None, None, "Failed to send message: empty response from Telegram API."

        # Generate link
        chat_username = sent_message.chat.username if sent_message.chat else None
        link = generate_telegram_post_link(target, sent_message.message_id, chat_username)

        logger.info(
            "Successfully published draft for admin %d to target %s (message_id: %d)",
            draft.user_id, target, sent_message.message_id
        )
        return sent_message, link, None

    except Forbidden as e:
        logger.error("Forbidden error when publishing to %s: %s", target, e)
        return None, None, (
            f"Bot lacks permission to post in target chat ({target}).\n"
            "Ensure the bot is added as an administrator with 'Post Messages' or 'Send Messages' rights."
        )
    except BadRequest as e:
        logger.error("Bad request when publishing to %s: %s", target, e)
        if "chat not found" in e.message.lower():
            return None, None, (
                f"Target chat ({target}) was not found.\n"
                "Verify that the chat ID is correct and the bot has joined the group/channel."
            )
        return None, None, f"Telegram API Error: {e.message}"
    except TelegramError as e:
        logger.error("Telegram error when publishing to %s: %s", target, e)
        return None, None, f"Failed to dispatch post: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error when publishing post: %s", e)
        return None, None, f"Unexpected error: {str(e)}"
