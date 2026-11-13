import html
from typing import Optional, Tuple

MAX_TEXT_LENGTH = 4096
MAX_CAPTION_LENGTH = 1024

BUTTON_DELIMITERS = [
    "---buttons---",
    "===buttons===",
    "---button---",
    "===button===",
    "\nbuttons:\n",
    "\nbuttons\n",
]


def extract_content_and_buttons(raw_text: str) -> Tuple[str, Optional[str]]:
    """
    Check if the user supplied post content and buttons separated by a delimiter.
    Example:
      Great news everyone! Check out our new update.
      ---buttons---
      Read More | https://example.com

    Returns:
      (content, buttons_str or None)
    """
    if not raw_text:
        return "", None

    lower_text = raw_text.lower()
    for delimiter in BUTTON_DELIMITERS:
        if delimiter in lower_text:
            # Case-insensitive split while preserving original casing
            idx = lower_text.find(delimiter)
            content = raw_text[:idx].strip()
            buttons_part = raw_text[idx + len(delimiter):].strip()
            return content, buttons_part

    return raw_text, None


def apply_layout(
    content: Optional[str],
    footer: Optional[str] = None,
    include_footer: bool = True,
    is_caption: bool = False
) -> Tuple[str, Optional[str]]:
    """
    Apply layout formatting (e.g. appending footer template) to content.

    Returns:
      (final_formatted_text, warning_or_error)
    """
    text = (content or "").strip()
    warning = None

    if include_footer and footer and footer.strip():
        # Cleanly append footer with appropriate line breaks
        footer_clean = footer.strip()
        if text:
            # If footer doesn't already start with a newline, add double newline
            if not footer_clean.startswith("\n"):
                text = f"{text}\n\n{footer_clean}"
            else:
                text = f"{text}{footer_clean}"
        else:
            text = footer_clean

    max_len = MAX_CAPTION_LENGTH if is_caption else MAX_TEXT_LENGTH
    if len(text) > max_len:
        warning = (
            f"Content length ({len(text)}) exceeds Telegram's limit of {max_len} characters "
            f"for {'captions' if is_caption else 'text messages'}."
        )

    return text, warning


def format_admin_preview_header(
    message_type: str,
    target_name: str,
    target_id: str,
    has_buttons: bool,
    footer_enabled: bool,
    warning: Optional[str] = None,
    topic_display: Optional[str] = None
) -> str:
    """Generate a clean metadata summary for the staging control panel."""
    type_icons = {
        "text": "📝 Text Post",
        "photo": "🖼️ Photo Post",
        "video": "🎥 Video Post",
        "document": "📁 Document Post",
        "animation": "🎞️ GIF/Animation Post",
        "audio": "🎵 Audio Post",
        "voice": "🎤 Voice Post"
    }

    icon = type_icons.get(message_type, "📄 Post")
    lines = [
        f"<b>🛠️ Post Staging Area</b>",
        f"• <b>Type:</b> {icon}",
        f"• <b>Target:</b> <code>{html.escape(target_name)}</code> ({html.escape(target_id)})",
    ]

    if topic_display:
        lines.append(f"• <b>Topic:</b> {topic_display}")

    lines.extend([
        f"• <b>Buttons:</b> {'✅ Attached' if has_buttons else '❌ None'}",
        f"• <b>Footer:</b> {'✅ Enabled' if footer_enabled else '❌ Disabled'}",
    ])

    if warning:
        lines.append(f"\n⚠️ <b>Warning:</b> {html.escape(warning)}")

    lines.append("\n<i>Click an action below to modify or publish this post.</i>")
    return "\n".join(lines)
