import functools
import logging
from typing import Callable, Any
from telegram import Update
from telegram.ext import filters, ContextTypes

logger = logging.getLogger(__name__)


class AdminFilter(filters.BaseFilter):
    """Filter that allows updates only from whitelisted admin user IDs."""

    def __init__(self, admin_ids: list[int]):
        super().__init__()
        self.admin_ids = set(admin_ids)

    def filter(self, message) -> bool:
        user = message.from_user
        if not user:
            return False
        return user.id in self.admin_ids


def require_admin(admin_ids: list[int]) -> Callable:
    """
    Decorator for handlers to ensure only whitelisted admins can execute them.
    If an unauthorized user attempts to trigger the handler, it logs a warning
    and sends a notification informing them of access denial.
    """
    admin_set = set(admin_ids)

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs) -> Any:
            user = update.effective_user
            if not user or user.id not in admin_set:
                user_desc = f"{user.id} (@{user.username})" if user else "Unknown"
                logger.warning("Unauthorized access attempt blocked from user: %s", user_desc)

                # Send feedback only in private chats to avoid spamming public groups
                if update.effective_chat and update.effective_chat.type == "private":
                    if update.callback_query:
                        await update.callback_query.answer("⛔ Access Denied: Unauthorized administrator.", show_alert=True)
                    elif update.effective_message:
                        await update.effective_message.reply_text(
                            "⛔ <b>Access Denied</b>\n\n"
                            "Your Telegram ID (<code>{user_id}</code>) is not authorized to use this publisher bot.\n"
                            "Please contact the bot administrator to request access.".format(
                                user_id=user.id if user else "N/A"
                            ),
                            parse_mode="HTML"
                        )
                return None
            return await func(update, context, *args, **kwargs)

        return wrapper

    return decorator
