import html
from telegram import Update
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import storage, PostDraft
from core.staging_ui import send_draft_staging
from core.topics import topic_manager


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
        "attach custom inline buttons, preview, and dispatch rich posts directly to target groups, "
        "channels, and <b>Forum Topics</b> (including broadcasting to all topics at once).\n\n"
        "🚀 <b>Quick Start:</b>\n"
        "1. Send me any <b>Text</b>, <b>Photo</b>, <b>Video</b>, or <b>Document</b>.\n"
        "2. Add buttons using structured format: <code>Text | URL</code>.\n"
        "3. Select your target group or <b>Topic</b> (or <b>ALL Topics</b>).\n"
        "4. Review the live preview and click <b>Publish Now</b>!\n\n"
        "📌 <b>Available Commands:</b>\n"
        "• /newpost - Start drafting a new post\n"
        "• /preview - View your current staged draft\n"
        "• /cancel - Discard active draft\n"
        "• /topics - View and manage forum topics for publishing\n"
        "• /id - Check your Telegram ID, group ID & Topic ID\n"
        "• /help - Syntax guide and advanced options"
    )
    await update.message.reply_text(welcome_text, parse_mode="HTML")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Provide detailed documentation on formatting, button syntax, and forum topics."""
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
        "<b>4. Telegram Forum Topics & Broadcasting:</b>\n"
        "• <b>Single Topic:</b> Direct posts to a specific topic (e.g. Announcements, Chat).\n"
        "• <b>Broadcast to All Topics:</b> Select <b>Topic: ALL</b> in the staging panel to post "
        "your message across all forum topics simultaneously.\n"
        "• <b>Auto-Discovery:</b> The bot automatically tracks topics as messages and topic events occur in the group.\n"
        "• <b>Topic Management Commands:</b>\n"
        "  - <code>/topics</code> : View all tracked topics\n"
        "  - <code>/topics add &lt;id&gt; [name]</code> : Manually register a topic\n"
        "  - <code>/topics remove &lt;id&gt;</code> : Remove a topic from list\n"
        "  - <code>/topics clear</code> : Clear all tracked topics for the chat\n\n"
        "<b>5. Staging Controls:</b>\n"
        "• <b>Publish Now:</b> Posts to target group/topic(s)\n"
        "• <b>Set Buttons:</b> Add or replace inline keyboard buttons\n"
        "• <b>Edit Content:</b> Replace text or media while keeping buttons\n"
        "• <b>Topic Selector:</b> Choose Default, specific topic, or ALL topics\n"
        "• <b>Toggle Footer:</b> Enable/disable default branding template\n"
        "• <b>Discard Draft:</b> Clear staged message"
    )
    await update.message.reply_text(help_text, parse_mode="HTML")


async def id_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Return user ID, chat ID, and topic ID (helpful for extracting forum topic thread IDs)."""
    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message

    reply = [
        "🆔 <b>Telegram Identifier Information:</b>",
        f"• <b>Your User ID:</b> <code>{user.id}</code> ({html.escape(user.full_name or 'N/A')})",
        f"• <b>Current Chat ID:</b> <code>{chat.id}</code> ({html.escape(chat.title or chat.type)})",
        f"• <b>Chat Type:</b> <code>{chat.type}</code>"
    ]

    if getattr(chat, "is_forum", False):
        reply.append("• <b>Is Forum Supergroup:</b> <code>Yes</code>")

    # Check topic thread ID
    if message:
        thread_id = getattr(message, "message_thread_id", None)
        if thread_id:
            topic = topic_manager.get_topic(chat.id, thread_id)
            topic_name = f" ({html.escape(topic.name)})" if topic and topic.name else ""
            reply.append(f"• <b>Topic ID (thread_id):</b> <code>{thread_id}</code>{topic_name}")

    if message and message.reply_to_message:
        fwd_chat = message.reply_to_message.forward_from_chat
        if fwd_chat:
            reply.append(f"• <b>Forwarded Chat ID:</b> <code>{fwd_chat.id}</code> ({html.escape(fwd_chat.title or 'N/A')})")

    await update.message.reply_text("\n".join(reply), parse_mode="HTML")


async def topics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """View and manage tracked forum topics for the target or current chat."""
    user = update.effective_user
    chat = update.effective_chat
    config: BotConfig = context.bot_data["config"]

    if not config.is_admin(user.id):
        return

    # Determine target chat ID
    target_chat_id = None
    target_name = "Target Chat"

    if chat.type in ("group", "supergroup"):
        target_chat_id = str(chat.id)
        target_name = chat.title or str(chat.id)
    else:
        # In private chat: check active draft or default target chat
        draft = storage.get_draft(user.id)
        if draft and draft.target_chat_id:
            target_chat_id = draft.target_chat_id
            target_name = draft.target_chat_name
        elif config.target_chat_id:
            target_chat_id = config.target_chat_id
            target_name = "Default"

    if not target_chat_id:
        await update.message.reply_text(
            "⚠️ No target chat is configured or detected. Please set <code>TARGET_CHAT_ID</code> in .env.",
            parse_mode="HTML"
        )
        return

    args = context.args or []

    # Subcommand: /topics add <thread_id> [name]
    if args and args[0].lower() == "add":
        if len(args) < 2 or not args[1].isdigit():
            await update.message.reply_text(
                "❌ <b>Usage:</b> <code>/topics add &lt;thread_id&gt; [name]</code>\n"
                "Example: <code>/topics add 42 Announcements</code>",
                parse_mode="HTML"
            )
            return
        tid = int(args[1])
        tname = " ".join(args[2:]).strip() if len(args) > 2 else f"Topic #{tid}"
        topic = topic_manager.record_topic(target_chat_id, tid, name=tname)
        await update.message.reply_text(
            f"✅ Topic recorded: <b>{html.escape(topic.name)}</b> (ID: <code>{topic.thread_id}</code>) "
            f"for chat <code>{target_chat_id}</code>",
            parse_mode="HTML"
        )
        return

    # Subcommand: /topics remove <thread_id>
    if args and args[0].lower() in ("remove", "delete"):
        if len(args) < 2 or not args[1].isdigit():
            await update.message.reply_text(
                "❌ <b>Usage:</b> <code>/topics remove &lt;thread_id&gt;</code>",
                parse_mode="HTML"
            )
            return
        tid = int(args[1])
        removed = topic_manager.delete_topic(target_chat_id, tid)
        if removed:
            await update.message.reply_text(
                f"🗑️ Topic <code>#{tid}</code> removed from chat <code>{target_chat_id}</code>.",
                parse_mode="HTML"
            )
        else:
            await update.message.reply_text(
                f"ℹ️ Topic <code>#{tid}</code> was not found for chat <code>{target_chat_id}</code>.",
                parse_mode="HTML"
            )
        return

    # Subcommand: /topics clear
    if args and args[0].lower() == "clear":
        topic_manager.clear_topics(target_chat_id)
        await update.message.reply_text(
            f"🗑️ Cleared all tracked topics for chat <code>{target_chat_id}</code>.",
            parse_mode="HTML"
        )
        return

    # Default action: list tracked topics
    topics = topic_manager.get_topics(target_chat_id)
    lines = [
        f"📌 <b>Tracked Forum Topics for {html.escape(target_name)}</b>",
        f"• <b>Chat ID:</b> <code>{target_chat_id}</code>",
        f"• <b>Total Topics:</b> {len(topics)}\n"
    ]

    if topics:
        for t in topics:
            status = " [Closed]" if t.is_closed else ""
            lines.append(f"• <b>#{t.thread_id}:</b> {html.escape(t.name)}{status}")
    else:
        lines.append(
            "<i>No topics tracked yet. Topics are auto-discovered when messages are sent in the group, "
            "or you can add them manually with /topics add.</i>"
        )

    lines.extend([
        "\n<b>Available Commands:</b>",
        "• <code>/topics add &lt;id&gt; [name]</code>",
        "• <code>/topics remove &lt;id&gt;</code>",
        "• <code>/topics clear</code>"
    ])

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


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
