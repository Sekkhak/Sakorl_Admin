import re
from typing import List, Dict, Tuple, Optional
from urllib.parse import urlparse
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

ALLOWED_SCHEMES = {"http", "https", "tg"}


def validate_url(url: str) -> bool:
    """
    Validate that the URL is syntactically sound and has an allowed scheme.
    Permits http, https, and tg:// protocols.
    """
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme.lower() not in ALLOWED_SCHEMES:
            return False
        # For http/https, netloc must exist (e.g. domain.com)
        if parsed.scheme.lower() in {"http", "https"}:
            if not parsed.netloc or "." not in parsed.netloc:
                return False
        # For tg:// links, either netloc or path must exist
        if parsed.scheme.lower() == "tg":
            if not parsed.netloc and not parsed.path:
                return False
        return True
    except Exception:
        return False


def parse_inline_buttons(raw_input: str) -> Tuple[Optional[List[List[Dict[str, str]]]], Optional[str]]:
    """
    Parse a structured button text format into a 2D list of button dicts.

    Syntax rules:
      - Each non-empty line represents a row of buttons.
      - Buttons on the same row can be separated by '&&' (or ' | ' if row delimiter is used).
      - Within a button spec, the label and URL are separated by '|'.
      
    Example:
      Join Channel | https://t.me/example
      Website | https://example.com && Support | https://t.me/mysupport

    Returns:
      (button_rows, None) on success
      (None, error_message) on failure
    """
    if not raw_input or not raw_input.strip():
        return [], None

    rows: List[List[Dict[str, str]]] = []
    lines = [line.strip() for line in raw_input.strip().split("\n") if line.strip()]

    for line_num, line in enumerate(lines, start=1):
        # Check for multiple buttons on the same line separated by '&&'
        if "&&" in line:
            raw_buttons = [b.strip() for b in line.split("&&") if b.strip()]
        else:
            raw_buttons = [line]

        current_row: List[Dict[str, str]] = []
        for btn_spec in raw_buttons:
            if "|" not in btn_spec:
                return None, (
                    f"Line {line_num}: Invalid button format: '{btn_spec}'.\n"
                    "Expected: <code>Button Text | https://example.com</code>"
                )

            parts = btn_spec.rsplit("|", 1)
            btn_text = parts[0].strip()
            btn_url = parts[1].strip()

            if not btn_text:
                return None, f"Line {line_num}: Button text cannot be empty."

            if not btn_url:
                return None, f"Line {line_num}: URL for button '{btn_text}' cannot be empty."

            # Automatically prepend https:// if missing scheme and resembles a domain
            if not btn_url.startswith(("http://", "https://", "tg://")):
                if "." in btn_url and not btn_url.startswith("/"):
                    btn_url = "https://" + btn_url

            if not validate_url(btn_url):
                return None, (
                    f"Line {line_num}: Invalid URL '{btn_url}' for button '{btn_text}'.\n"
                    "URLs must be valid web addresses (http/https) or Telegram links (tg://)."
                )

            current_row.append({"text": btn_text, "url": btn_url})

        if current_row:
            rows.append(current_row)

    return rows, None


def build_inline_keyboard(rows: List[List[Dict[str, str]]]) -> Optional[InlineKeyboardMarkup]:
    """Convert parsed button rows into a telegram InlineKeyboardMarkup."""
    if not rows:
        return None

    keyboard = []
    for row in rows:
        button_row = [
            InlineKeyboardButton(text=btn["text"], url=btn["url"])
            for btn in row
        ]
        keyboard.append(button_row)

    return InlineKeyboardMarkup(keyboard)


def buttons_to_raw_text(rows: List[List[Dict[str, str]]]) -> str:
    """Convert button rows back into raw structured text for editing."""
    if not rows:
        return ""

    lines = []
    for row in rows:
        btn_strs = [f"{btn['text']} | {btn['url']}" for btn in row]
        lines.append(" && ".join(btn_strs))

    return "\n".join(lines)
