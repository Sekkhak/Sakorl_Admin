# 📢 Telegram Post Publisher Bot

A production-ready Telegram utility bot designed to serve as an intermediary publishing tool for group and channel administrators. Standard Telegram user accounts cannot natively attach inline keyboard buttons (URL buttons) or apply structured rich-text formatting to group posts without specialized tools. This bot provides a private staging environment where authorized administrators can draft, inspect, preview, and automatically dispatch rich posts with custom inline buttons directly to target Telegram groups and channels.

---

## 📋 Features

- 🔒 **Strict Admin Whitelist (FR-1.1 & FR-1.2):** Only authorized admin IDs specified in configuration can access staging and dispatch posts. Unauthorized attempts are blocked and logged.
- 🎨 **Multi-Format Media Support (FR-2.1):** Supports text posts, single photos, videos, documents (PDF, zip, etc.), and animations (GIFs) with captions.
- ✨ **Rich Text Formatting (FR-2.2):** Preserves native HTML and Telegram formatting (bold, italic, spoiler, inline code, preformatted blocks, hyperlinks).
- 🔘 **Flexible Inline Button Builder (FR-2.3):** Easy-to-use structured syntax (`Text | URL`), supporting both single buttons and multi-column buttons (`&&` separator).
- 📑 **Global Layout & Footer Template (FR-2.4):** Optional configurable footer or branding signature that can be automatically appended or toggled on/off per post.
- 👁️ **Live Staging Preview (FR-3.1 & FR-3.2):** Real-time WYSIWYG preview in the admin's private chat showing exact post layout and inline buttons alongside an interactive control panel (`🚀 Publish Now`, `🔘 Set Buttons`, `📝 Edit Content`, `💬 Select Topic`, `🏷️ Toggle Footer`, `❌ Discard Draft`).
- 🚀 **Target Chat Routing & Direct Permalinks (FR-4.1 & FR-4.2):** Dispatches posts to configured target groups/channels and provides an instant confirmation message with a direct link to the published post.
- 📢 **Telegram Forum Topics & Broadcast (FR-4.3):** Full support for forum supergroups with topics! Route posts to specific topics or **broadcast simultaneously across ALL topics** with automatic rate-limit pacing and topic auto-discovery.
- 👥 **Multi-Admin Isolation:** State management supports multiple administrators concurrently drafting posts without conflicting.
- 🛡️ **Rate-Limiting & High Availability (FR-5.1 & FR-5.2):** Built with `AIORateLimiter` conforming to Telegram API limits (30 msgs/s global, 20 msgs/min per group) and automatic retry backoff.

---

## 🏗️ Architecture & Workflow

```text
[ Administrator (Private Chat) ]
          │
          │ 1. Sends raw text/media & button specs
          ▼
[ Telegram Post Publisher Bot ]
          │
          │ 2. Validates Admin User ID against whitelist
          │ 3. Formats HTML & builds Inline Keyboard
          │ 4. Replies with Live Draft Preview + Staging Control Keyboard
          ▼
[ Live Staging Preview ]
          │
          │ 5. Admin clicks "🚀 Publish Now"
          ▼
[ Destination Group / Channel ]
          └─► Post dispatched with media, formatted text, and clickable Inline Buttons
```

---

## ⚙️ Configuration Reference

Create a `.env` file from `.env.example`:

```bash
cp .env.example .env
```

| Variable | Required | Description | Example |
| :--- | :---: | :--- | :--- |
| `BOT_TOKEN` | **Yes** | Telegram Bot API token from [@BotFather](https://t.me/BotFather) | `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ` |
| `ADMIN_IDS` | **Yes** | Comma-separated Telegram User IDs of authorized admins | `123456789,987654321` |
| `TARGET_CHAT_ID` | **Yes** | Destination group/channel ID (`-100...` or `@channelname`) | `-1001234567890` |
| `TARGET_CHATS` | No | Optional multiple named destinations | `Main:-1001234567890,News:-1009876543210` |
| `TARGET_TOPICS` | No | Preconfigured forum topic definitions (`Name:ID` or IDs) | `General:1,Announcements:42,Chat:88` |
| `DEFAULT_TOPIC_ID` | No | Optional default topic ID preselected on new drafts | `1` |
| `DEFAULT_FOOTER` | No | Global template/footer appended to posts (HTML supported) | `\n\n📢 <i>Follow @MyChannel for updates!</i>` |
| `APPEND_FOOTER_BY_DEFAULT` | No | Whether the footer is enabled by default (`true`/`false`) | `true` |

---

## 🚀 Setup & Deployment

### Prerequisites
1. **Create Bot:** Message [@BotFather](https://t.me/BotFather) on Telegram, use `/newbot`, and copy your `BOT_TOKEN`.
2. **Find Your Admin User ID:**
   - Run the bot and send `/id` in private chat, or use [@userinfobot](https://t.me/userinfobot).
3. **Add Bot to Target Group/Channel:**
   - Add your bot to the destination group or channel.
   - **Grant Administrator Permissions:** Ensure the bot has **"Send Messages"** and **"Embed Links"** (and **"Post Messages"** if a channel).
4. **Find Target Chat ID:**
   - Add the bot to your group and type `/id` in the group chat, or forward a message from the group/channel to the bot with `/id`. Group supergroup IDs start with `-100...`.

---

### Method 1: Local / VPS (Python 3.11+)

1. **Clone & enter directory:**
   ```bash
   cd Telegram_Bot
   ```

2. **Create and activate virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   nano .env  # Fill in BOT_TOKEN, ADMIN_IDS, and TARGET_CHAT_ID
   ```

5. **Run the bot:**
   ```bash
   python bot.py
   ```

---

### Method 2: Docker & Docker Compose (Recommended for 99.9% Uptime)

1. **Configure `.env` file:**
   ```bash
   cp .env.example .env
   nano .env
   ```

2. **Start container in background:**
   ```bash
   docker compose up -d --build
   ```

3. **Check logs:**
   ```bash
   docker compose logs -f
   ```

4. **Stop container:**
   ```bash
   docker compose down
   ```

---

## 📝 How to Use the Bot

### 1. Simple Post Drafting
In your private chat with the bot, send your post content:
- **Plain text or formatted text** (supports bold, italics, links, code blocks)
- **A photo, video, document, or GIF** with an optional caption

The bot immediately creates a staged draft and responds with:
1. **A live preview** showing exactly how the post and attached buttons will look.
2. **The Staging Control Panel** with administrative action buttons.

---

### 2. Adding Inline Buttons

Click **`🔘 Set Buttons`** in the control panel or type buttons directly in structured format:

#### Standard (One button per row):
```text
Join Community | https://t.me/example
Visit Website | https://example.com
```

#### Multi-Column (Multiple buttons in the same row):
Use `&&` to put buttons side-by-side:
```text
Official Website | https://example.com && Support | https://t.me/support
Documentation | https://docs.example.com
```

> **Supported URL Schemes:** `https://`, `http://`, and Telegram deep links (`tg://`).

---

### 3. All-in-One Drafting (Content + Buttons)
You can send post content and inline buttons together in a single message using the `---buttons---` divider:

```text
🔥 <b>Exciting Announcement!</b>

We have just released version 2.0 with major performance improvements and new features.

---buttons---
Read Changelog | https://example.com/changelog
Download Now | https://example.com/download && Join Discussion | https://t.me/community
```

---

### 4. Telegram Forum Topics & Broadcasting

The bot provides first-class support for forum supergroups with topics:

- **Broadcasting to ALL Topics:** In the staging control panel, click **`💬 Topic`** and select **`📢 Broadcast to ALL Topics`**. The bot automatically iterates through all known topics and publishes the post with safety delays to honor Telegram's rate limits.
- **Auto-Discovery:** Whenever topics are created or messages are sent inside topics in the group, the bot automatically detects and registers their topic IDs and names.
- **Manual Management:** Use `/topics add <thread_id> [name]` or `/topics remove <thread_id>` to manage topics manually.
- **Direct Permalinks:** Published messages in topics generate deep links directly opening that specific topic (`https://t.me/c/<chat_id>/<topic_id>/<message_id>`).

---

### 5. Bot Commands Reference

| Command | Description |
| :--- | :--- |
| `/start` | Welcome message, admin verification, and instructions |
| `/newpost` | Resets current staging and prepares for a new post |
| `/preview` | Re-sends the active draft preview and control panel |
| `/topics` | List, add, remove, or clear tracked forum topics |
| `/clearbuttons` | Removes all inline buttons from the active draft |
| `/cancel` | Discards the active draft |
| `/id` or `/chatid` | Displays User ID, group ID, and Topic ID (if in a topic) |
| `/help` | Detailed syntax, topic guide, and formatting options |

---

## 🧪 Running Unit Tests

The test suite validates button parsing, URL validation, layout formatting, draft storage isolation, and Telegram handler callbacks:

```bash
pytest -v
```

Output:
```text
tests/test_access.py::test_parse_admin_ids PASSED
tests/test_access.py::test_parse_target_chats PASSED
tests/test_access.py::test_admin_whitelist_check PASSED
tests/test_access.py::test_generate_telegram_post_link PASSED
tests/test_buttons.py::test_validate_url PASSED
tests/test_buttons.py::test_parse_simple_buttons PASSED
tests/test_buttons.py::test_parse_multi_column_buttons PASSED
tests/test_buttons.py::test_parse_auto_prepend_https PASSED
tests/test_buttons.py::test_parse_invalid_format PASSED
tests/test_buttons.py::test_parse_empty_text PASSED
tests/test_buttons.py::test_parse_empty_url PASSED
tests/test_buttons.py::test_build_inline_keyboard PASSED
tests/test_buttons.py::test_buttons_to_raw_text PASSED
tests/test_formatter.py::test_extract_content_and_buttons_with_delimiter PASSED
tests/test_formatter.py::test_extract_content_without_delimiter PASSED
tests/test_formatter.py::test_apply_layout_with_footer PASSED
tests/test_formatter.py::test_apply_layout_footer_disabled PASSED
tests/test_formatter.py::test_apply_layout_length_warning PASSED
tests/test_formatter.py::test_format_admin_preview_header PASSED
tests/test_handlers.py::test_start_command_unauthorized PASSED
tests/test_handlers.py::test_start_command_authorized_admin PASSED
tests/test_handlers.py::test_id_command PASSED
tests/test_handlers.py::test_staging_draft_from_text_message PASSED
tests/test_handlers.py::test_callback_cancel_draft PASSED
tests/test_storage.py::test_draft_storage_isolation PASSED
======================== 25 passed in 0.32s =========================
```

---

## 📄 License
MIT License. Free for personal and commercial use.
