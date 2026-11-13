import logging
from telegram import Update
from telegram.ext import ContextTypes
from core.topics import topic_manager

logger = logging.getLogger(__name__)


async def handle_group_topic_discovery(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Passively observe group messages and service updates to dynamically discover
    and track forum topics in real time.
    """
    message = update.effective_message
    chat = update.effective_chat

    if not chat or chat.type not in ("group", "supergroup") or not message:
        return

    chat_id_str = str(chat.id)

    # 1. Topic Created Service Message
    if message.forum_topic_created:
        thread_id = message.message_thread_id or message.message_id
        topic_name = message.forum_topic_created.name
        topic_manager.record_topic(chat_id_str, thread_id, name=topic_name, is_closed=False)
        logger.info(
            "Auto-discovered newly created forum topic '%s' (#%d) in chat %s",
            topic_name, thread_id, chat_id_str
        )
        return

    # 2. Topic Edited Service Message
    if message.forum_topic_edited:
        thread_id = message.message_thread_id or message.message_id
        topic_name = message.forum_topic_edited.name
        if topic_name:
            topic_manager.record_topic(chat_id_str, thread_id, name=topic_name)
            logger.info(
                "Updated forum topic title to '%s' (#%d) in chat %s",
                topic_name, thread_id, chat_id_str
            )
        return

    # 3. Topic Closed / Reopened Service Messages
    if message.forum_topic_closed:
        thread_id = message.message_thread_id or message.message_id
        topic_manager.record_topic(chat_id_str, thread_id, is_closed=True)
        logger.info("Marked forum topic #%d as closed in chat %s", thread_id, chat_id_str)
        return

    if message.forum_topic_reopened:
        thread_id = message.message_thread_id or message.message_id
        topic_manager.record_topic(chat_id_str, thread_id, is_closed=False)
        logger.info("Marked forum topic #%d as reopened in chat %s", thread_id, chat_id_str)
        return

    # 4. Standard Message sent inside a Topic
    if message.message_thread_id:
        topic = topic_manager.get_topic(chat_id_str, message.message_thread_id)
        if not topic:
            # First time seeing this topic thread
            topic = topic_manager.record_topic(chat_id_str, message.message_thread_id)
            logger.info(
                "Auto-discovered forum topic thread #%d in chat %s via user activity",
                message.message_thread_id, chat_id_str
            )

