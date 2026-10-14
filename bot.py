import logging
import sys
from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    AIORateLimiter,
    filters,
)
from config import load_config, BotConfig
from handlers.commands import (
    start_command,
    help_command,
    id_command,
    newpost_command,
    preview_command,
    cancel_command,
    clearbuttons_command,
)
from handlers.drafts import handle_incoming_message
from handlers.callbacks import handle_callback_query

# Configure structured logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("PostPublisherBot")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log errors caused by updates and handle network interruptions."""
    logger.error("Exception while handling an update: %s", context.error, exc_info=context.error)

    if isinstance(update, Update) and update.effective_chat and update.effective_chat.type == "private":
        try:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="⚠️ <i>An internal error occurred while processing your request. Please check logs.</i>",
                parse_mode="HTML"
            )
        except Exception:
            pass


def create_bot_application(config: BotConfig) -> Application:
    """Build and configure the Telegram application instance."""
    # AIORateLimiter handles Telegram API rate limits automatically (FR-5.2)
    rate_limiter = AIORateLimiter(
        overall_max_rate=30,
        overall_time_period=1.0,
        group_max_rate=20,
        group_time_period=60.0,
        max_retries=3
    )

    app = (
        ApplicationBuilder()
        .token(config.bot_token)
        .rate_limiter(rate_limiter)
        .build()
    )

    # Store config in bot_data for easy access across handlers
    app.bot_data["config"] = config

    # Register Command Handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("id", id_command))
    app.add_handler(CommandHandler("chatid", id_command))
    app.add_handler(CommandHandler("newpost", newpost_command))
    app.add_handler(CommandHandler("preview", preview_command))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CommandHandler("clearbuttons", clearbuttons_command))

    # Register Staging Action Callbacks
    app.add_handler(CallbackQueryHandler(handle_callback_query))

    # Register Draft Message Handler (Private chat only, ignores commands)
    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & (~filters.COMMAND),
            handle_incoming_message
        )
    )

    # Register Global Error Handler
    app.add_error_handler(error_handler)

    return app


def main() -> None:
    """Main execution entry point."""
    logger.info("Initializing Telegram Post Publisher Bot...")
    config = load_config()

    if not config.bot_token:
        logger.error(
            "CRITICAL: BOT_TOKEN is missing! Please configure BOT_TOKEN in your .env file.\n"
            "Example: BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
        )
        sys.exit(1)

    if not config.admin_ids:
        logger.warning(
            "WARNING: No ADMIN_IDS configured in .env! "
            "All private interactions will be blocked until an admin ID is whitelisted."
        )
    else:
        logger.info("Configured %d authorized administrator ID(s): %s", len(config.admin_ids), config.admin_ids)

    if not config.target_chat_id and not config.target_chats:
        logger.warning(
            "WARNING: TARGET_CHAT_ID is not configured in .env! "
            "The bot will not be able to publish posts until a destination chat is set."
        )
    else:
        logger.info("Target destinations loaded: %s", config.target_chats)

    application = create_bot_application(config)

    logger.info("Starting bot polling loop...")
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
