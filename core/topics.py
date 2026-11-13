import json
import logging
import os
import time
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ForumTopic(BaseModel):
    thread_id: int
    name: str = ""
    chat_id: str = ""
    is_closed: bool = False
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class TopicManager:
    """
    Manages known forum topics for groups and supergroups.
    Maintains topics in-memory with atomic persistence to a local JSON file.
    Supports auto-discovery from Telegram updates as well as static config seeding.
    """

    def __init__(self, persistence_file: str = "data/topics.json"):
        self.persistence_file = persistence_file
        # Mapping: str(chat_id) -> Dict[int, ForumTopic] (keyed by thread_id)
        self._topics: Dict[str, Dict[int, ForumTopic]] = {}
        self._load()

    def _load(self) -> None:
        """Load stored topics from disk if the file exists."""
        if not os.path.exists(self.persistence_file):
            return
        try:
            with open(self.persistence_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for chat_id_str, topic_dict in data.items():
                    self._topics[chat_id_str] = {}
                    for thread_id_str, topic_data in topic_dict.items():
                        try:
                            self._topics[chat_id_str][int(thread_id_str)] = ForumTopic(**topic_data)
                        except Exception as e:
                            logger.warning(
                                "Failed to deserialize topic %s for chat %s: %s",
                                thread_id_str, chat_id_str, e
                            )
            logger.info("Loaded topics for %d chat(s) from %s", len(self._topics), self.persistence_file)
        except Exception as e:
            logger.error("Failed to load topics file %s: %s", self.persistence_file, e)

    def _save(self) -> None:
        """Atomically persist current topics state to disk."""
        try:
            os.makedirs(os.path.dirname(self.persistence_file), exist_ok=True)
            temp_file = f"{self.persistence_file}.tmp"
            data = {
                chat_id_str: {
                    str(tid): topic.model_dump()
                    for tid, topic in topics_by_id.items()
                }
                for chat_id_str, topics_by_id in self._topics.items()
            }
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(temp_file, self.persistence_file)
        except Exception as e:
            logger.error("Failed to persist topics to disk: %s", e)

    def record_topic(
        self,
        chat_id: str | int,
        thread_id: int,
        name: Optional[str] = None,
        is_closed: Optional[bool] = None
    ) -> ForumTopic:
        """
        Record or update a topic for a specific chat.
        If the topic already exists, updates its name and last updated timestamp.
        """
        cid = str(chat_id).strip()
        if cid not in self._topics:
            self._topics[cid] = {}

        now = time.time()
        existing = self._topics[cid].get(thread_id)

        if existing:
            if name:
                existing.name = name.strip()
            if is_closed is not None:
                existing.is_closed = is_closed
            existing.updated_at = now
            topic = existing
        else:
            default_name = name.strip() if name else (
                "General" if thread_id == 1 else f"Topic #{thread_id}"
            )
            topic = ForumTopic(
                thread_id=thread_id,
                name=default_name,
                chat_id=cid,
                is_closed=bool(is_closed),
                created_at=now,
                updated_at=now
            )
            self._topics[cid][thread_id] = topic

        self._save()
        return topic

    def get_topics(self, chat_id: str | int, include_closed: bool = True) -> List[ForumTopic]:
        """Return all tracked topics for a chat sorted by thread_id."""
        cid = str(chat_id).strip()
        chat_topics = self._topics.get(cid, {})
        topics = list(chat_topics.values())
        if not include_closed:
            topics = [t for t in topics if not t.is_closed]
        return sorted(topics, key=lambda t: t.thread_id)

    def get_topic(self, chat_id: str | int, thread_id: int) -> Optional[ForumTopic]:
        """Retrieve a specific topic by thread ID."""
        cid = str(chat_id).strip()
        return self._topics.get(cid, {}).get(thread_id)

    def delete_topic(self, chat_id: str | int, thread_id: int) -> bool:
        """Remove a topic from tracking."""
        cid = str(chat_id).strip()
        if cid in self._topics and thread_id in self._topics[cid]:
            del self._topics[cid][thread_id]
            self._save()
            return True
        return False

    def clear_topics(self, chat_id: str | int) -> None:
        """Clear all tracked topics for a given chat."""
        cid = str(chat_id).strip()
        if cid in self._topics:
            del self._topics[cid]
            self._save()

    def seed_from_config(self, chat_id: str | int, topics_dict: Dict[int, str]) -> None:
        """Seed known topics from static configuration."""
        cid = str(chat_id).strip()
        if not cid:
            return
        for tid, tname in topics_dict.items():
            self.record_topic(cid, tid, name=tname)


# Global singleton instance
topic_manager = TopicManager()

