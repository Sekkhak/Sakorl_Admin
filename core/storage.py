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
    with atomic persistence to a local JSON file to survive restarts.
    """

    def __init__(self, persistence_file: str = "data/drafts.json"):
        self.persistence_file = persistence_file
        self._drafts: Dict[int, PostDraft] = {}
        self._load()

    def _load(self) -> None:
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

    def _save(self) -> None:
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

    def get_draft(self, user_id: int) -> Optional[PostDraft]:
        """Retrieve active draft for a specific admin."""
        return self._drafts.get(user_id)

    def save_draft(self, draft: PostDraft) -> None:
        """Save or update an admin's draft."""
        self._drafts[draft.user_id] = draft
        self._save()

    def clear_draft(self, user_id: int) -> Optional[PostDraft]:
        """Delete active draft for a specific admin."""
        draft = self._drafts.pop(user_id, None)
        if draft:
            self._save()
        return draft

    def set_state(self, user_id: int, state: str) -> None:
        """Update draft state (e.g. 'waiting_buttons', 'waiting_content')."""
        draft = self._drafts.get(user_id)
        if draft:
            draft.state = state
            self._save()

    def get_state(self, user_id: int) -> Optional[str]:
        """Return the current state of an admin's draft."""
        draft = self._drafts.get(user_id)
        return draft.state if draft else None


# Global singleton instance
storage = DraftStorage()
