import html
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import storage
from core.topics import topic_manager
from core.publisher import dispatch_post, dispatch_post_all_topics
from core.staging_ui import send_draft_staging

logger = logging.getLogger(__name__)


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle all administrative inline button callbacks from the staging control panel."""
    query = update.callback_query
    if not query:
        return

    user = update.effective_user
    chat = update.effective_chat
    config: BotConfig = context.bot_data["config"]

    # Verify authorization
    if not user or not config.is_admin(user.id):
        await query.answer("⛔ Unauthorized administrator.", show_alert=True)
        return

    data = query.data or ""
    draft = storage.get_draft(user.id)

    # -------------------------------------------------------------
    # 1. Action: Publish Now (Supports single topic & ALL topics)
    # -------------------------------------------------------------
    if data == "pub:publish":
        if not draft:
            await query.answer("No active draft found.", show_alert=True)
            return

        # Immediate feedback to prevent UI lag (< 1.5s requirement)
        await query.answer("🚀 Dispatching post...")

        # Update control message to show sending progress
        try:
            await query.edit_message_text(
                "⏳ <b>Publishing post to target...</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass

        # Case A: Broadcast across ALL forum topics
        if draft.send_to_all_topics:
            known_topics = topic_manager.get_topics(draft.target_chat_id, include_closed=False)
            if not known_topics:
                await query.message.reply_text(
                    f"❌ <b>Publication Failed: No Topics Found</b>\n\n"
                    f"There are no active forum topics tracked for chat <code>{html.escape(draft.target_chat_id)}</code>.\n"
                    "• Use <code>/topics add &lt;id&gt; [name]</code> to register topics manually, or\n"
                    "• Configure <code>TARGET_TOPICS</code> in your <code>.env</code> file.",
                    parse_mode="HTML"
                )
                await send_draft_staging(context.bot, chat.id, draft, config)
                return

            successes, failures, fatal_err = await dispatch_post_all_topics(
                bot=context.bot,
                draft=draft,
                topics=known_topics,
                default_footer=config.default_footer
            )

            if fatal_err:
                logger.error("Failed to broadcast post: %s", fatal_err)
                await query.message.reply_text(
                    f"❌ <b>Publication Failed</b>\n\n{html.escape(fatal_err)}\n\n"
                    "Please check bot permissions in the target chat and try again.",
                    parse_mode="HTML"
                )
                await send_draft_staging(context.bot, chat.id, draft, config)
                return

            if not successes:
                fail_summary = "\n".join([f"• #{t.thread_id} ({t.name}): {e}" for t, e in failures])
                logger.error("Broadcast failed to all topics: %s", fail_summary)
                await query.message.reply_text(
                    f"❌ <b>Broadcast Failed to All Topics:</b>\n\n{html.escape(fail_summary)}",
                    parse_mode="HTML"
                )
                await send_draft_staging(context.bot, chat.id, draft, config)
                return

            # Successfully broadcast to all or some topics
            storage.clear_draft(user.id)
            confirm_lines = [
                "🎉 <b>Post Successfully Broadcast to Topics!</b>",
                f"• <b>Destination:</b> <code>{html.escape(draft.target_chat_name)}</code> ({html.escape(draft.target_chat_id)})",
                f"• <b>Delivered:</b> {len(successes)} of {len(known_topics)} topic(s)\n"
            ]
            keyboard = []
            for topic, msg, link in successes:
                t_label = f"💬 #{topic.thread_id} ({topic.name})"
                if link:
                    confirm_lines.append(f"• {html.escape(t_label)}: <a href=\"{link}\">View Post</a>")
                    if len(keyboard) < 4:
                        keyboard.append([InlineKeyboardButton(f"🔗 View in {topic.name[:18]}", url=link)])
                else:
                    confirm_lines.append(f"• {html.escape(t_label)}: Delivered (ID: <code>{msg.message_id}</code>)")

            if failures:
                confirm_lines.append("\n⚠️ <b>Some topics could not be reached:</b>")
                for topic, err_msg in failures:
                    confirm_lines.append(f"• #{topic.thread_id} ({html.escape(topic.name)}): <i>{html.escape(err_msg)}</i>")

            confirm_lines.append("\n<i>Send any text or media message to start drafting your next post!</i>")

            await query.edit_message_text(
                text="\n".join(confirm_lines),
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None,
                disable_web_page_preview=False
            )
            return

        # Case B: Standard Single Target / Specific Topic Dispatch
        sent_msg, link, err = await dispatch_post(
            bot=context.bot,
            draft=draft,
            default_footer=config.default_footer,
            topic_id=draft.target_topic_id
        )

        if err:
            logger.error("Failed to publish post: %s", err)
            await query.message.reply_text(
                f"❌ <b>Publication Failed</b>\n\n{html.escape(err)}\n\n"
                "Please check bot permissions in the target chat/topic and try again.",
                parse_mode="HTML"
            )
            await send_draft_staging(context.bot, chat.id, draft, config)
            return

        # Successfully published: remove draft from staging
        storage.clear_draft(user.id)

        topic_desc = ""
        if draft.target_topic_id:
            topic_desc = f" (Topic: #{draft.target_topic_id}"
            if draft.target_topic_name:
                topic_desc += f" - {html.escape(draft.target_topic_name)}"
            topic_desc += ")"

        confirm_lines = [
            "🎉 <b>Post Successfully Published!</b>",
            f"• <b>Destination:</b> <code>{html.escape(draft.target_chat_name)}</code> ({html.escape(draft.target_chat_id)}){topic_desc}",
            f"• <b>Message ID:</b> <code>{sent_msg.message_id}</code>"
        ]

        keyboard = []
        if link:
            confirm_lines.append(f"• <b>Direct Link:</b> <a href=\"{link}\">View Published Post</a>")
            keyboard.append([InlineKeyboardButton("🔗 View in Group / Channel", url=link)])

        confirm_lines.append("\n<i>Send any text or media message to start drafting your next post!</i>")

        await query.edit_message_text(
            text="\n".join(confirm_lines),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None,
            disable_web_page_preview=False
        )
        return

    # -------------------------------------------------------------
    # 2. Action: Edit Buttons (FR-3.2)
    # -------------------------------------------------------------
    if data == "pub:edit_buttons":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        await query.answer()
        draft.state = "waiting_buttons"
        storage.save_draft(draft)

        prompt_text = (
            "🔘 <b>Set Inline Buttons</b>\n\n"
            "Please send your button definitions in <code>Text | URL</code> syntax.\n\n"
            "<b>Single button per row:</b>\n"
            "<code>Join Channel | https://t.me/example</code>\n"
            "<code>Visit Website | https://example.com</code>\n\n"
            "<b>Multiple buttons on one row:</b>\n"
            "<code>Support | https://t.me/support && FAQ | https://example.com/faq</code>\n\n"
            "<i>Tip: Send /clearbuttons to delete existing buttons.</i>"
        )
        cancel_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back to Preview", callback_data="pub:cancel_edit")]
        ])
        await query.message.reply_text(prompt_text, parse_mode="HTML", reply_markup=cancel_kb)
        return

    # -------------------------------------------------------------
    # 3. Action: Edit Content (FR-3.2)
    # -------------------------------------------------------------
    if data == "pub:edit_content":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        await query.answer()
        draft.state = "waiting_content"
        storage.save_draft(draft)

        prompt_text = (
            "📝 <b>Edit Post Content</b>\n\n"
            "Send the new text, photo, video, or document message.\n"
            "Your existing button configuration and target destination will be preserved."
        )
        cancel_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back to Preview", callback_data="pub:cancel_edit")]
        ])
        await query.message.reply_text(prompt_text, parse_mode="HTML", reply_markup=cancel_kb)
        return

    # -------------------------------------------------------------
    # 4. Action: Toggle Footer (FR-2.4)
    # -------------------------------------------------------------
    if data == "pub:toggle_footer":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        draft.include_footer = not draft.include_footer
        storage.save_draft(draft)
        status = "enabled" if draft.include_footer else "disabled"
        await query.answer(f"Footer {status}!")
        await send_draft_staging(context.bot, chat.id, draft, config)
        return

    # -------------------------------------------------------------
    # 5. Action: Select Target Chat Destination (FR-4.1)
    # -------------------------------------------------------------
    if data == "pub:choose_target":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        await query.answer()
        target_buttons = []
        for name, cid in config.target_chats.items():
            mark = " ✅" if name == draft.target_chat_name else ""
            target_buttons.append([
                InlineKeyboardButton(f"{name}{mark}", callback_data=f"pub:set_target:{name}")
            ])
        target_buttons.append([InlineKeyboardButton("🔙 Back to Preview", callback_data="pub:cancel_edit")])

        await query.edit_message_text(
            "🎯 <b>Select Destination Group / Channel:</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(target_buttons)
        )
        return

    if data.startswith("pub:set_target:"):
        target_name = data.split(":", 2)[2]
        if target_name in config.target_chats and draft:
            draft.target_chat_name = target_name
            draft.target_chat_id = config.target_chats[target_name]
            storage.save_draft(draft)
            await query.answer(f"Target set to {target_name}!")
            await send_draft_staging(context.bot, chat.id, draft, config)
        else:
            await query.answer("Target not found.", show_alert=True)
        return

    # -------------------------------------------------------------
    # 6. Action: Select Topic / Send to ALL Topics
    # -------------------------------------------------------------
    if data == "pub:choose_topic":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        await query.answer()
        topics = topic_manager.get_topics(draft.target_chat_id)

        topic_buttons = [
            [
                InlineKeyboardButton(
                    f"📢 Broadcast to ALL Topics{' ✅' if draft.send_to_all_topics else ''}",
                    callback_data="pub:set_topic:all"
                )
            ],
            [
                InlineKeyboardButton(
                    f"📌 General / Default{' ✅' if (not draft.send_to_all_topics and draft.target_topic_id is None) else ''}",
                    callback_data="pub:set_topic:none"
                )
            ]
        ]

        # Add buttons for tracked topics
        for t in topics:
            mark = " ✅" if (not draft.send_to_all_topics and draft.target_topic_id == t.thread_id) else ""
            status = " (Closed)" if t.is_closed else ""
            topic_buttons.append([
                InlineKeyboardButton(
                    f"💬 #{t.thread_id}: {t.name}{status}{mark}",
                    callback_data=f"pub:set_topic:{t.thread_id}"
                )
            ])

        topic_buttons.append([
            InlineKeyboardButton("➕ Enter Topic ID Manually", callback_data="pub:manual_topic")
        ])
        topic_buttons.append([
            InlineKeyboardButton("🔙 Back to Preview", callback_data="pub:cancel_edit")
        ])

        await query.edit_message_text(
            f"💬 <b>Select Forum Topic Destination:</b>\n"
            f"• <b>Target Chat:</b> <code>{html.escape(draft.target_chat_name)}</code> ({html.escape(draft.target_chat_id)})\n"
            f"• <b>Tracked Topics:</b> {len(topics)}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(topic_buttons)
        )
        return

    if data == "pub:set_topic:all":
        if draft:
            draft.send_to_all_topics = True
            draft.target_topic_id = None
            draft.target_topic_name = "ALL"
            storage.save_draft(draft)
            await query.answer("Destination set to ALL Topics!")
            await send_draft_staging(context.bot, chat.id, draft, config)
        return

    if data == "pub:set_topic:none":
        if draft:
            draft.send_to_all_topics = False
            draft.target_topic_id = None
            draft.target_topic_name = None
            storage.save_draft(draft)
            await query.answer("Topic reset to General/Default.")
            await send_draft_staging(context.bot, chat.id, draft, config)
        return

    if data.startswith("pub:set_topic:"):
        tid_str = data.split(":", 2)[2]
        if tid_str.isdigit() and draft:
            tid = int(tid_str)
            topic = topic_manager.get_topic(draft.target_chat_id, tid)
            draft.send_to_all_topics = False
            draft.target_topic_id = tid
            draft.target_topic_name = topic.name if topic else f"Topic #{tid}"
            storage.save_draft(draft)
            await query.answer(f"Topic set to {draft.target_topic_name}!")
            await send_draft_staging(context.bot, chat.id, draft, config)
        return

    if data == "pub:manual_topic":
        if not draft:
            await query.answer("No active draft.", show_alert=True)
            return

        await query.answer()
        draft.state = "waiting_topic"
        storage.save_draft(draft)

        prompt_text = (
            "💬 <b>Enter Topic ID</b>\n\n"
            "Please send the topic ID (thread ID) as a number, optionally followed by a name:\n\n"
            "<b>Examples:</b>\n"
            "<code>42</code>\n"
            "<code>42 Announcements</code>\n\n"
            "<i>Tip: Right click a topic in Telegram and select 'Copy Link' to find its ID.</i>"
        )
        cancel_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back to Preview", callback_data="pub:cancel_edit")]
        ])
        await query.message.reply_text(prompt_text, parse_mode="HTML", reply_markup=cancel_kb)
        return

    # -------------------------------------------------------------
    # 7. Action: Cancel Edit (Return to Preview)
    # -------------------------------------------------------------
    if data == "pub:cancel_edit":
        if draft:
            draft.state = "staging"
            storage.save_draft(draft)
            await query.answer()
            await send_draft_staging(context.bot, chat.id, draft, config)
        else:
            await query.answer("No draft active.", show_alert=True)
        return

    # -------------------------------------------------------------
    # 8. Action: Discard Draft (FR-3.2)
    # -------------------------------------------------------------
    if data == "pub:cancel":
        await query.answer("Draft discarded.")
        storage.clear_draft(user.id)
        if draft and draft.preview_message_id:
            try:
                await context.bot.delete_message(chat_id=chat.id, message_id=draft.preview_message_id)
            except Exception:
                pass
        await query.edit_message_text(
            "🗑️ <b>Draft Discarded</b>\n\n"
            "Send any text or media message anytime to start a new post.",
            parse_mode="HTML"
        )
        return

    await query.answer()
