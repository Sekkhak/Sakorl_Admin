import asyncio
import logging
from typing import List, Optional, Tuple
from telegram import Bot, Message
from telegram.error import TelegramError, Forbidden, BadRequest, NetworkError
from core.storage import PostDraft
from core.buttons import build_inline_keyboard
from core.formatter import apply_layout
from core.topics import ForumTopic

logger = logging.getLogger(__name__)


def generate_telegram_post_link(
    chat_id_or_username: str,
    message_id: int,
    chat_username: Optional[str] = None,
    topic_id: Optional[int] = None
) -> Optional[str]:
    """
    Generate a direct web/app hyperlink to a published Telegram message.
    Supports public channels (@username) and private supergroups/channels (-100...),
    with optional forum topic deep-linking.
    """
    topic_segment = f"/{topic_id}" if topic_id else ""

    if chat_username:
        return f"https://t.me/{chat_username.lstrip('@')}{topic_segment}/{message_id}"

    target_str = str(chat_id_or_username).strip()
    if target_str.startswith("@"):
        return f"https://t.me/{target_str.lstrip('@')}{topic_segment}/{message_id}"

    if target_str.startswith("-100"):
        # Private supergroup link: https://t.me/c/<id_without_-100>/<topic_id>/<message_id>
        channel_numeric_id = target_str[4:]
        return f"https://t.me/c/{channel_numeric_id}{topic_segment}/{message_id}"

    return None


async def dispatch_post(
    bot: Bot,
    draft: PostDraft,
    default_footer: str = "",
    topic_id: Optional[int] = None
) -> Tuple[Optional[Message], Optional[str], Optional[str]]:
    """
    Dispatch a draft post to the target group or channel, optionally into a specific topic.

    Returns:
      (published_message, post_link, error_message)
    """
    target = draft.target_chat_id
    if not target:
        return None, None, "Target chat ID is not configured."

    # Use explicit topic_id parameter if provided; otherwise fall back to draft.target_topic_id
    actual_topic_id = topic_id if topic_id is not None else draft.target_topic_id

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
                message_thread_id=actual_topic_id,
                text=text_content or " ",
                parse_mode="HTML",
                reply_markup=reply_markup,
                disable_web_page_preview=False
            )
        elif draft.message_type == "photo":
            sent_message = await bot.send_photo(
                chat_id=target,
                message_thread_id=actual_topic_id,
                photo=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "video":
            sent_message = await bot.send_video(
                chat_id=target,
                message_thread_id=actual_topic_id,
                video=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "document":
            sent_message = await bot.send_document(
                chat_id=target,
                message_thread_id=actual_topic_id,
                document=draft.file_id,
                caption=text_content or None,
                parse_mode="HTML",
                reply_markup=reply_markup
            )
        elif draft.message_type == "animation":
            sent_message = await bot.send_animation(
                chat_id=target,
                message_thread_id=actual_topic_id,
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
        link = generate_telegram_post_link(
            target,
            sent_message.message_id,
            chat_username=chat_username,
            topic_id=actual_topic_id
        )

        logger.info(
            "Successfully published draft for admin %d to target %s (topic: %s, message_id: %d)",
            draft.user_id, target, actual_topic_id, sent_message.message_id
        )
        return sent_message, link, None

    except Forbidden as e:
        logger.error("Forbidden error when publishing to %s: %s", target, e)
        return None, None, (
            f"Bot lacks permission to post in target chat ({target}).\n"
            "Ensure the bot is added as an administrator with 'Post Messages' or 'Send Messages' rights."
        )
    except BadRequest as e:
        logger.error("Bad request when publishing to %s (topic: %s): %s", target, actual_topic_id, e)
        err_lower = e.message.lower()
        if "chat not found" in err_lower:
            return None, None, (
                f"Target chat ({target}) was not found.\n"
                "Verify that the chat ID is correct and the bot has joined the group/channel."
            )
        if "message thread not found" in err_lower or "thread not found" in err_lower:
            return None, None, (
                f"Topic thread (#{actual_topic_id}) was not found in chat ({target}). "
                "The topic might have been closed, deleted, or hidden."
            )
        return None, None, f"Telegram API Error: {e.message}"
    except TelegramError as e:
        logger.error("Telegram error when publishing to %s: %s", target, e)
        return None, None, f"Failed to dispatch post: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error when publishing post: %s", e)
        return None, None, f"Unexpected error: {str(e)}"


async def dispatch_post_all_topics(
    bot: Bot,
    draft: PostDraft,
    topics: List[ForumTopic],
    default_footer: str = "",
    delay_between_topics: float = 0.5
) -> Tuple[List[Tuple[ForumTopic, Message, Optional[str]]], List[Tuple[ForumTopic, str]], Optional[str]]:
    """
    Broadcast a draft post across all specified forum topics with rate-limit pacing.

    Returns:
      (successful_posts, failed_posts, fatal_error)
      - successful_posts: List of (ForumTopic, Message, post_link)
      - failed_posts: List of (ForumTopic, error_message)
      - fatal_error: String error if dispatch could not start at all
    """
    if not draft.target_chat_id:
        return [], [], "Target chat ID is not configured."

    if not topics:
        return [], [], (
            f"No topics found or configured for target chat ({draft.target_chat_id}).\n"
            "Add topics using /topics add <id> <name> or set TARGET_TOPICS in .env."
        )

    successful_posts: List[Tuple[ForumTopic, Message, Optional[str]]] = []
    failed_posts: List[Tuple[ForumTopic, str]] = []

    for index, topic in enumerate(topics):
        sent_msg, link, err = await dispatch_post(
            bot=bot,
            draft=draft,
            default_footer=default_footer,
            topic_id=topic.thread_id
        )

        if err:
            logger.warning(
                "Failed to send to topic '%s' (#%d): %s",
                topic.name, topic.thread_id, err
            )
            failed_posts.append((topic, err))
        else:
            successful_posts.append((topic, sent_msg, link))

        # Pace messages to honor Telegram API rate limits (20 msgs/min per chat)
        if index < len(topics) - 1 and delay_between_topics > 0:
            await asyncio.sleep(delay_between_topics)

    return successful_posts, failed_posts, None
