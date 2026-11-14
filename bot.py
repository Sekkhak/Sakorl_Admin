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
from core.storage import storage
from core.topics import topic_manager
from handlers.commands import (
    start_command,
    help_command,
    id_command,
    newpost_command,
    preview_command,
    cancel_command,
    clearbuttons_command,
    topics_command,
)
from handlers.drafts import handle_incoming_message
from handlers.callbacks import handle_callback_query
from handlers.topics import handle_group_topic_discovery

import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

# Configure structured logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("PostPublisherBot")


class HealthCheckHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler to satisfy Render's port binding health checks."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        # Suppress routine HTTP access logs
        return


def start_health_check_server() -> None:
    """
    Start a lightweight HTTP server if the PORT environment variable is present.
    Cloud platforms like Render (Web Service) require the service to bind to $PORT
    to pass port scanning and keep the deployment live.
    """
    port_str = os.getenv("PORT")
    if not port_str:
        return

    try:
        port = int(port_str)
        server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        logger.info("Health check server listening on 0.0.0.0:%d (Render Web Service mode)", port)
    except Exception as e:
        logger.warning("Could not start health check server on port %s: %s", port_str, e)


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

    # Initialize MongoDB persistent storage if configured
    if config.mongodb_uri:
        storage.init_mongodb(config.mongodb_uri, db_name=config.mongodb_db_name)
        topic_manager.init_mongodb(config.mongodb_uri, db_name=config.mongodb_db_name)

    # Seed preconfigured topics if provided
    if config.target_topics:
        target_chat = config.target_chat_id or (
            next(iter(config.target_chats.values())) if config.target_chats else None
        )
        if target_chat:
            topic_manager.seed_from_config(target_chat, config.target_topics)
            logger.info("Seeded %d preconfigured topic(s) for chat %s", len(config.target_topics), target_chat)

    # Register Command Handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("id", id_command))
    app.add_handler(CommandHandler("chatid", id_command))
    app.add_handler(CommandHandler("topics", topics_command))
    app.add_handler(CommandHandler("newpost", newpost_command))
    app.add_handler(CommandHandler("preview", preview_command))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CommandHandler("clearbuttons", clearbuttons_command))

    # Register Staging Action Callbacks
    app.add_handler(CallbackQueryHandler(handle_callback_query))

    # Register Topic Auto-Discovery Handler (Monitors group messages & forum events)
    app.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            handle_group_topic_discovery
        )
    )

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

    # Start health check server if PORT environment variable is present (for Render/Railway/Cloud)
    start_health_check_server()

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
