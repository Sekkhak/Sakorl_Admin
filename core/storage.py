import json
import logging
import os
import time
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class PostDraft(BaseModel):
    user_id: int
    chat_id: int
    message_type: str = "text"  # 'text', 'photo', 'video', 'document', 'animation'
    file_id: Optional[str] = None
    content_html: str = ""
    buttons_raw: str = ""
    buttons: List[List[Dict[str, str]]] = Field(default_factory=list)
    target_chat_name: str = "Default"
    target_chat_id: str = ""
    target_topic_id: Optional[int] = None
    target_topic_name: Optional[str] = None
    send_to_all_topics: bool = False
    include_footer: bool = True
    preview_message_id: Optional[int] = None
    control_message_id: Optional[int] = None
    state: str = "staging"  # 'staging', 'waiting_buttons', 'waiting_content'
    created_at: float = Field(default_factory=time.time)


class DraftStorage:
    """
    Manages active post drafts for administrators.
    Maintains drafts in-memory for high performance (<1.5s response requirement)
    with atomic persistence to a local JSON file and MongoDB to survive restarts.
    """

    def __init__(
        self,
        persistence_file: str = "data/drafts.json",
        mongodb_uri: Optional[str] = None,
        db_name: str = "sakorl",
        collection_name: str = "drafts",
    ):
        self.persistence_file = persistence_file
        self.db_name = db_name
        self.collection_name = collection_name
        self._drafts: Dict[int, PostDraft] = {}
        self._mongo_client = None
        self._mongo_col = None

        uri = mongodb_uri
        if uri is None and "PYTEST_CURRENT_TEST" not in os.environ:
            uri = os.getenv("MONGODB_URI", "").strip() or None

        if uri:
            self.init_mongodb(uri, self.db_name, self.collection_name)

        self._load()

    def init_mongodb(self, uri: str, db_name: str = "sakorl", collection_name: str = "drafts") -> bool:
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
        """Load drafts from MongoDB if available, otherwise from disk."""
        if self._mongo_col is not None:
            try:
                count = 0
                for doc in self._mongo_col.find({}):
                    uid = doc.get("user_id") or doc.get("_id")
                    if uid is None:
                        continue
                    clean_doc = {k: v for k, v in doc.items() if k != "_id"}
                    clean_doc["user_id"] = int(uid)
                    try:
                        self._drafts[int(uid)] = PostDraft(**clean_doc)
                        count += 1
                    except Exception as e:
                        logger.warning("Failed to deserialize draft for user %s from MongoDB: %s", uid, e)
                logger.info("Loaded %d drafts from MongoDB (%s.%s)", count, self.db_name, self.collection_name)
                self._save_to_file()
                return
            except Exception as e:
                logger.error("Failed to load drafts from MongoDB: %s. Falling back to local file", e)

        self._load_from_file()

    def _load_from_file(self) -> None:
        """Load saved drafts from disk if file exists."""
        if not os.path.exists(self.persistence_file):
            return
        try:
            with open(self.persistence_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for uid_str, d_dict in data.items():
                    try:
                        self._drafts[int(uid_str)] = PostDraft(**d_dict)
                    except Exception as e:
                        logger.warning("Failed to deserialize draft for user %s: %s", uid_str, e)
            logger.info("Loaded %d drafts from %s", len(self._drafts), self.persistence_file)
        except Exception as e:
            logger.error("Failed to load drafts file %s: %s", self.persistence_file, e)

    def _save_to_file(self) -> None:
        """Save current drafts state to disk atomically."""
        try:
            os.makedirs(os.path.dirname(self.persistence_file), exist_ok=True)
            temp_file = f"{self.persistence_file}.tmp"
            data = {str(uid): draft.model_dump() for uid, draft in self._drafts.items()}
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(temp_file, self.persistence_file)
        except Exception as e:
            logger.error("Failed to persist drafts to disk: %s", e)

    def _save(self) -> None:
        """Backward-compatible save method."""
        self._save_to_file()

    def get_draft(self, user_id: int) -> Optional[PostDraft]:
        """Retrieve active draft for a specific admin."""
        return self._drafts.get(user_id)

    def save_draft(self, draft: PostDraft) -> None:
        """Save or update an admin's draft in memory, on disk, and in MongoDB."""
        self._drafts[draft.user_id] = draft
        self._save_to_file()
        if self._mongo_col is not None:
            try:
                doc = draft.model_dump()
                doc["_id"] = draft.user_id
                self._mongo_col.replace_one({"_id": draft.user_id}, doc, upsert=True)
            except Exception as e:
                logger.error("Failed to save draft to MongoDB: %s", e)

    def clear_draft(self, user_id: int) -> Optional[PostDraft]:
        """Delete active draft for a specific admin."""
        draft = self._drafts.pop(user_id, None)
        if draft:
            self._save_to_file()
            if self._mongo_col is not None:
                try:
                    self._mongo_col.delete_one({"_id": user_id})
                except Exception as e:
                    logger.error("Failed to delete draft from MongoDB: %s", e)
        return draft

    def set_state(self, user_id: int, state: str) -> None:
        """Update draft state (e.g. 'waiting_buttons', 'waiting_content')."""
        draft = self._drafts.get(user_id)
        if draft:
            draft.state = state
            self.save_draft(draft)

    def get_state(self, user_id: int) -> Optional[str]:
        """Return the current state of an admin's draft."""
        draft = self._drafts.get(user_id)
        return draft.state if draft else None


# Global singleton instance
storage = DraftStorage()
