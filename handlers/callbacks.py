import html
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import BotConfig
from core.storage import storage
from core.publisher import dispatch_post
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
    # 1. Action: Publish Now (FR-4.1 & FR-4.2)
    # -------------------------------------------------------------
    if data == "pub:publish":
        if not draft:
            await query.answer("No active draft found.", show_alert=True)
            return

        # Immediate feedback to prevent UI lag (< 1.5s requirement)
        await query.answer("🚀 Dispatching post to group...")

        # Update control message to show sending progress
        try:
            await query.edit_message_text(
                "⏳ <b>Publishing post to target...</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass

        sent_msg, link, err = await dispatch_post(
            bot=context.bot,
            draft=draft,
            default_footer=config.default_footer
        )

        if err:
            logger.error("Failed to publish post: %s", err)
            # Re-render control panel with error
            await query.message.reply_text(
                f"❌ <b>Publication Failed</b>\n\n{html.escape(err)}\n\n"
                "Please check bot permissions in the target chat and try again.",
                parse_mode="HTML"
            )
            await send_draft_staging(context.bot, chat.id, draft, config)
            return

        # Successfully published: remove draft from staging
        storage.clear_draft(user.id)

        # Build confirmation message with direct permalink (FR-4.2)
        confirm_lines = [
            "🎉 <b>Post Successfully Published!</b>",
            f"• <b>Destination:</b> <code>{html.escape(draft.target_chat_name)}</code> ({html.escape(draft.target_chat_id)})",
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
    # 6. Action: Cancel Edit (Return to Preview)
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
    # 7. Action: Discard Draft (FR-3.2)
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
