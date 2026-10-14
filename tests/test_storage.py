import os
import tempfile
import pytest
from core.storage import DraftStorage, PostDraft


def test_draft_storage_isolation():
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = os.path.join(tmpdir, "test_drafts.json")
        storage = DraftStorage(persistence_file=json_path)

        admin1_id = 11111
        admin2_id = 22222

        # Create draft for Admin 1
        draft1 = PostDraft(
            user_id=admin1_id,
            chat_id=admin1_id,
            message_type="text",
            content_html="Post by Admin 1",
            target_chat_id="-1001"
        )
        storage.save_draft(draft1)

        # Create draft for Admin 2
        draft2 = PostDraft(
            user_id=admin2_id,
            chat_id=admin2_id,
            message_type="photo",
            file_id="photo_file_123",
            content_html="Photo by Admin 2",
            target_chat_id="-1002"
        )
        storage.save_draft(draft2)

        # Verify isolated retrieval
        d1 = storage.get_draft(admin1_id)
        d2 = storage.get_draft(admin2_id)

        assert d1 is not None
        assert d1.content_html == "Post by Admin 1"
        assert d1.message_type == "text"

        assert d2 is not None
        assert d2.content_html == "Photo by Admin 2"
        assert d2.message_type == "photo"

        # State updates
        storage.set_state(admin1_id, "waiting_buttons")
        assert storage.get_state(admin1_id) == "waiting_buttons"
        assert storage.get_state(admin2_id) == "staging"

        # Persistence reload test
        storage2 = DraftStorage(persistence_file=json_path)
        d1_reloaded = storage2.get_draft(admin1_id)
        assert d1_reloaded is not None
        assert d1_reloaded.content_html == "Post by Admin 1"
        assert d1_reloaded.state == "waiting_buttons"

        # Clearing draft
        storage.clear_draft(admin1_id)
        assert storage.get_draft(admin1_id) is None
        assert storage.get_draft(admin2_id) is not None
