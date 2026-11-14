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
    Maintains topics in-memory with atomic persistence to a local JSON file and MongoDB.
    Supports auto-discovery from Telegram updates as well as static config seeding.
    """

    def __init__(
        self,
        persistence_file: str = "data/topics.json",
        mongodb_uri: Optional[str] = None,
        db_name: str = "sakorl",
        collection_name: str = "topics",
    ):
        self.persistence_file = persistence_file
        self.db_name = db_name
        self.collection_name = collection_name
        # Mapping: str(chat_id) -> Dict[int, ForumTopic] (keyed by thread_id)
        self._topics: Dict[str, Dict[int, ForumTopic]] = {}
        self._mongo_client = None
        self._mongo_col = None

        uri = mongodb_uri
        if uri is None and "PYTEST_CURRENT_TEST" not in os.environ:
            uri = os.getenv("MONGODB_URI", "").strip() or None

        if uri:
            self.init_mongodb(uri, self.db_name, self.collection_name)

        self._load()

    def init_mongodb(self, uri: str, db_name: str = "sakorl", collection_name: str = "topics") -> bool:
        """Initialize or reconnect MongoDB client and reload state."""
        self.db_name = db_name
        self.collection_name = collection_name
        try:
            from pymongo import MongoClient
            client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
                socketTimeoutMS=5000,
            )
            client.admin.command("ping")
            self._mongo_client = client
            self._mongo_col = client[db_name][collection_name]
            logger.info("Connected to MongoDB collection '%s.%s'", db_name, collection_name)
            self._load()
            return True
        except Exception as e:
            logger.warning("Could not connect to MongoDB (%s); continuing with local file persistence", e)
            self._mongo_client = None
            self._mongo_col = None
            return False

    def _load(self) -> None:
        """Load topics from MongoDB if available, otherwise from disk."""
        if self._mongo_col is not None:
            try:
                count = 0
                for doc in self._mongo_col.find({}):
                    cid = doc.get("chat_id")
                    tid = doc.get("thread_id")
                    if cid is None or tid is None:
                        continue
                    clean_doc = {k: v for k, v in doc.items() if k != "_id"}
                    clean_doc["chat_id"] = str(cid)
                    clean_doc["thread_id"] = int(tid)
                    cid_str = str(cid)
                    if cid_str not in self._topics:
                        self._topics[cid_str] = {}
                    try:
                        self._topics[cid_str][int(tid)] = ForumTopic(**clean_doc)
                        count += 1
                    except Exception as e:
                        logger.warning("Failed to deserialize topic %s for chat %s from MongoDB: %s", tid, cid, e)
                logger.info("Loaded %d topic(s) from MongoDB (%s.%s)", count, self.db_name, self.collection_name)
                self._save_to_file()
                return
            except Exception as e:
                logger.error("Failed to load topics from MongoDB: %s. Falling back to local file", e)

        self._load_from_file()

    def _load_from_file(self) -> None:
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

    def _save_to_file(self) -> None:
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

    def _save(self) -> None:
        """Backward-compatible save method."""
        self._save_to_file()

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

        self._save_to_file()
        if self._mongo_col is not None:
            try:
                doc = topic.model_dump()
                doc["_id"] = f"{cid}:{thread_id}"
                doc["chat_id"] = cid
                self._mongo_col.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            except Exception as e:
                logger.error("Failed to save topic to MongoDB: %s", e)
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
            self._save_to_file()
            if self._mongo_col is not None:
                try:
                    self._mongo_col.delete_one({"_id": f"{cid}:{thread_id}"})
                except Exception as e:
                    logger.error("Failed to delete topic from MongoDB: %s", e)
            return True
        return False

    def clear_topics(self, chat_id: str | int) -> None:
        """Clear all tracked topics for a given chat."""
        cid = str(chat_id).strip()
        if cid in self._topics:
            del self._topics[cid]
            self._save_to_file()
            if self._mongo_col is not None:
                try:
                    self._mongo_col.delete_many({"chat_id": cid})
                except Exception as e:
                    logger.error("Failed to clear topics from MongoDB: %s", e)

    def seed_from_config(self, chat_id: str | int, topics_dict: Dict[int, str]) -> None:
        """Seed known topics from static configuration."""
        cid = str(chat_id).strip()
        if not cid:
            return
        for tid, tname in topics_dict.items():
            self.record_topic(cid, tid, name=tname)


# Global singleton instance
topic_manager = TopicManager()

