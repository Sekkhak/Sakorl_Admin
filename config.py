import os
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class TargetChat(BaseModel):
    name: str
    chat_id: str


class BotConfig(BaseModel):
    bot_token: str
    admin_ids: List[int] = Field(default_factory=list)
    target_chat_id: Optional[str] = None
    target_chats: Dict[str, str] = Field(default_factory=dict)
    default_footer: str = ""
    append_footer_by_default: bool = False
    target_topics: Dict[int, str] = Field(default_factory=dict)
    default_topic_id: Optional[int] = None
    mongodb_uri: Optional[str] = None
    mongodb_db_name: str = "sakorl"

    def is_admin(self, user_id: int) -> bool:
        """Check if a given user ID is in the admin whitelist."""
        return user_id in self.admin_ids


def parse_admin_ids(raw_ids: str) -> List[int]:
    """Parse comma or space separated admin IDs."""
    if not raw_ids:
        return []
    ids = []
    for item in raw_ids.replace(";", ",").split(","):
        cleaned = item.strip()
        if cleaned:
            try:
                ids.append(int(cleaned))
            except ValueError:
                pass
    return ids


def parse_target_chats(raw_targets: str, default_chat_id: Optional[str] = None) -> Dict[str, str]:
    """
    Parse target chats from environment.
    Format can be:
      - Simple chat_id: "-100123456789" -> {"Default": "-100123456789"}
      - Named list: "Main:-100123456,Announcements:-100987654"
    """
    targets: Dict[str, str] = {}
    if default_chat_id:
        targets["Default"] = default_chat_id.strip()

    if raw_targets:
        for pair in raw_targets.split(","):
            pair = pair.strip()
            if not pair:
                continue
            if ":" in pair:
                name, chat_id = pair.split(":", 1)
                targets[name.strip()] = chat_id.strip()
            else:
                targets[pair] = pair

    return targets


def parse_target_topics(raw_topics: str) -> Dict[int, str]:
    """
    Parse preconfigured forum topic definitions from environment.
    Supports flexible syntax:
      - "General:1, Announcements:42, Updates:88" (Name:ID)
      - "1:General, 42:Announcements, 88:Updates" (ID:Name)
      - "1, 42, 88" (IDs only)
    """
    topics: Dict[int, str] = {}
    if not raw_topics:
        return topics

    for item in raw_topics.replace(";", ",").split(","):
        cleaned = item.strip()
        if not cleaned:
            continue

        if ":" in cleaned:
            part_a, part_b = cleaned.split(":", 1)
            part_a, part_b = part_a.strip(), part_b.strip()

            # Check if part_b is numeric (Name:ID format)
            if part_b.isdigit():
                topics[int(part_b)] = part_a
            # Check if part_a is numeric (ID:Name format)
            elif part_a.isdigit():
                topics[int(part_a)] = part_b
            else:
                try:
                    tid = int(part_b)
                    topics[tid] = part_a
                except ValueError:
                    pass
        elif cleaned.isdigit():
            tid = int(cleaned)
            name = "General" if tid == 1 else f"Topic #{tid}"
            topics[tid] = name

    return topics


def load_config() -> BotConfig:
    """Load and validate bot configuration from environment variables."""
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        # We don't raise an immediate crash here to allow tests and utility runs,
        # but the main bot runner will validate this.
        bot_token = ""

    raw_admin_ids = os.getenv("ADMIN_IDS", "")
    admin_ids = parse_admin_ids(raw_admin_ids)

    default_target_chat_id = os.getenv("TARGET_CHAT_ID", "").strip() or None
    raw_target_chats = os.getenv("TARGET_CHATS", "")
    target_chats = parse_target_chats(raw_target_chats, default_target_chat_id)

    default_footer = os.getenv("DEFAULT_FOOTER", "")
    append_footer_by_default = os.getenv("APPEND_FOOTER_BY_DEFAULT", "false").lower() in ("true", "1", "yes")

    raw_target_topics = os.getenv("TARGET_TOPICS", "")
    target_topics = parse_target_topics(raw_target_topics)

    raw_default_topic_id = os.getenv("DEFAULT_TOPIC_ID", "").strip()
    default_topic_id = int(raw_default_topic_id) if raw_default_topic_id.isdigit() else None

    mongodb_uri = os.getenv("MONGODB_URI", "").strip() or None
    mongodb_db_name = os.getenv("MONGODB_DB_NAME", "sakorl").strip() or "sakorl"

    return BotConfig(
        bot_token=bot_token,
        admin_ids=admin_ids,
        target_chat_id=default_target_chat_id,
        target_chats=target_chats,
        default_footer=default_footer,
        append_footer_by_default=append_footer_by_default,
        target_topics=target_topics,
        default_topic_id=default_topic_id,
        mongodb_uri=mongodb_uri,
        mongodb_db_name=mongodb_db_name,
    )
