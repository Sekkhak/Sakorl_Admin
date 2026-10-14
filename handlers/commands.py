import html
from telegram import Update
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import storage, PostDraft
from core.staging_ui import send_draft_staging


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command with role verification and quick-start instructions."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]

    if not config.is_admin(user.id):
        await update.message.reply_text(
            f"⛔ <b>Access Denied</b>\n\n"
            f"Your Telegram User ID is: <code>{user.id}</code>\n\n"
            f"This bot is restricted to whitelisted administrators only. "
            f"Please contact the owner to have your ID added to <code>ADMIN_IDS</code>.",
            parse_mode="HTML"
        )
        return

    welcome_text = (
        f"👋 <b>Welcome, {html.escape(user.first_name)}!</b>\n\n"
        "I am your <b>Telegram Post Publisher Bot</b>. I allow you to draft, format, "
        "attach custom inline buttons, preview, and dispatch rich posts directly to target groups & channels.\n\n"
        "🚀 <b>Quick Start:</b>\n"
        "1. Send me any <b>Text</b>, <b>Photo</b>, <b>Video</b>, or <b>Document</b>.\n"
        "2. Add buttons using structured format: <code>Text | URL</code>.\n"
        "3. Review the live preview and click <b>Publish Now</b>!\n\n"
        "📌 <b>Available Commands:</b>\n"
        "• /newpost - Start drafting a new post\n"
        "• /preview - View your current staged draft\n"
        "• /cancel - Discard active draft\n"
        "• /id - Check your Telegram ID & current chat ID\n"
        "• /help - Syntax guide and advanced options"
    )
    await update.message.reply_text(welcome_text, parse_mode="HTML")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Provide detailed documentation on formatting and button syntax."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]
    if not config.is_admin(user.id):
        return

    help_text = (
        "📖 <b>Telegram Post Publisher Bot Guide</b>\n\n"
        "<b>1. Supported Message Types:</b>\n"
        "• Text messages (with HTML or Telegram native formatting)\n"
        "• Photos, Videos, Documents, and Animations (GIFs) with captions\n\n"
        "<b>2. Structured Inline Buttons Syntax:</b>\n"
        "To attach URL buttons, use <code>Label | URL</code> syntax:\n"
        "<pre>"
        "Join Channel | https://t.me/example\n"
        "Visit Website | https://example.com"
        "</pre>\n"
        "<b>Multi-Column Buttons (same row):</b>\n"
        "Separate buttons on the same line using <code>&&</code>:\n"
        "<pre>"
        "Telegram | https://t.me/example && Website | https://example.com\n"
        "Help Desk | https://t.me/support"
        "</pre>\n\n"
        "<b>3. All-in-One Message Drafting:</b>\n"
        "You can send content and buttons together using <code>---buttons---</code> divider:\n"
        "<pre>"
        "🔥 Exciting updates are live!\n"
        "Check out our new release.\n"
        "---buttons---\n"
        "Read Docs | https://example.com/docs\n"
        "Download | https://example.com/download"
        "</pre>\n\n"
        "<b>4. Staging Controls:</b>\n"
        "• <b>Publish Now:</b> Immediately posts to the target group\n"
        "• <b>Set Buttons:</b> Add or replace inline keyboard buttons\n"
        "• <b>Edit Content:</b> Replace text or media while keeping buttons\n"
        "• <b>Toggle Footer:</b> Enable/disable default branding template\n"
        "• <b>Discard Draft:</b> Clear staged message"
    )
    await update.message.reply_text(help_text, parse_mode="HTML")


async def id_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Return user ID and chat ID (helpful for extracting group chat IDs)."""
    user = update.effective_user
    chat = update.effective_chat

    reply = [
        "🆔 <b>Telegram Identifier Information:</b>",
        f"• <b>Your User ID:</b> <code>{user.id}</code> ({html.escape(user.full_name or 'N/A')})",
        f"• <b>Current Chat ID:</b> <code>{chat.id}</code> ({html.escape(chat.title or chat.type)})",
        f"• <b>Chat Type:</b> <code>{chat.type}</code>"
    ]

    if update.message and update.message.reply_to_message:
        fwd_chat = update.message.reply_to_message.forward_from_chat
        if fwd_chat:
            reply.append(f"• <b>Forwarded Chat ID:</b> <code>{fwd_chat.id}</code> ({html.escape(fwd_chat.title or 'N/A')})")

    await update.message.reply_text("\n".join(reply), parse_mode="HTML")


async def newpost_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Prompt the admin to send new post content."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]
    if not config.is_admin(user.id):
        return

    # Clear previous draft if any
    storage.clear_draft(user.id)
    await update.message.reply_text(
        "📝 <b>Ready for a new post!</b>\n\n"
        "Please send the message you want to publish.\n"
        "It can be plain text, formatted HTML, a photo, a video, or a document.",
        parse_mode="HTML"
    )


async def preview_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Re-display the current staged draft preview and control panel."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]
    if not config.is_admin(user.id):
        return

    draft = storage.get_draft(user.id)
    if not draft:
        await update.message.reply_text(
            "ℹ️ You do not have an active draft.\n"
            "Send any text or media message to start creating a new post!",
            parse_mode="HTML"
        )
        return

    await send_draft_staging(context.bot, update.effective_chat.id, draft, config)


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Discard active draft."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]
    if not config.is_admin(user.id):
        return

    draft = storage.clear_draft(user.id)
    if draft:
        await update.message.reply_text("🗑️ Active draft discarded successfully.", parse_mode="HTML")
    else:
        await update.message.reply_text("ℹ️ No active draft found.", parse_mode="HTML")


async def clearbuttons_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove buttons from active draft."""
    user = update.effective_user
    config: BotConfig = context.bot_data["config"]
    if not config.is_admin(user.id):
        return

    draft = storage.get_draft(user.id)
    if not draft:
        await update.message.reply_text("ℹ️ No active draft found.", parse_mode="HTML")
        return

    draft.buttons = []
    draft.buttons_raw = ""
    storage.save_draft(draft)
    await update.message.reply_text("✅ Buttons removed from draft.", parse_mode="HTML")
    await send_draft_staging(context.bot, update.effective_chat.id, draft, config)
