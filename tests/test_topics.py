import os
import pytest
from config import parse_target_topics
from core.topics import TopicManager, ForumTopic


def test_parse_target_topics():
    # Name:ID format
    res1 = parse_target_topics("General:1, Announcements:42, Community:88")
    assert res1 == {1: "General", 42: "Announcements", 88: "Community"}

    # ID:Name format
    res2 = parse_target_topics("1:General, 42:Announcements, 88:Community")
    assert res2 == {1: "General", 42: "Announcements", 88: "Community"}

    # Numeric IDs only
    res3 = parse_target_topics("1, 42, 88")
    assert res3 == {1: "General", 42: "Topic #42", 88: "Topic #88"}

    # Semicolons and spaces
    res4 = parse_target_topics("Updates:15; Chat:99")
    assert res4 == {15: "Updates", 99: "Chat"}

    # Empty
    assert parse_target_topics("") == {}


def test_topic_manager_crud(tmp_path):
    persistence_file = str(tmp_path / "test_topics.json")
    mgr = TopicManager(persistence_file=persistence_file)

    # 1. Record topic
    t1 = mgr.record_topic("-100123", 1, "General")
    assert t1.thread_id == 1
    assert t1.name == "General"

    t2 = mgr.record_topic("-100123", 42, "Announcements")
    assert t2.thread_id == 42
    assert t2.name == "Announcements"

    # 2. Get topics
    all_topics = mgr.get_topics("-100123")
    assert len(all_topics) == 2
    assert [t.thread_id for t in all_topics] == [1, 42]

    # 3. Update existing topic name
    updated_t2 = mgr.record_topic("-100123", 42, "News & Announcements")
    assert updated_t2.name == "News & Announcements"
    assert mgr.get_topic("-100123", 42).name == "News & Announcements"

    # 4. Persistence check: Reload from disk
    new_mgr = TopicManager(persistence_file=persistence_file)
    reloaded_topics = new_mgr.get_topics("-100123")
    assert len(reloaded_topics) == 2
    assert reloaded_topics[1].name == "News & Announcements"

    # 5. Delete topic
    assert mgr.delete_topic("-100123", 42) is True
    assert len(mgr.get_topics("-100123")) == 1
    assert mgr.get_topic("-100123", 42) is None

    # 6. Clear topics
    mgr.clear_topics("-100123")
    assert len(mgr.get_topics("-100123")) == 0


def test_topic_manager_closed_topics(tmp_path):
    mgr = TopicManager(persistence_file=str(tmp_path / "topics.json"))
    mgr.record_topic("-100999", 1, "Open Topic", is_closed=False)
    mgr.record_topic("-100999", 2, "Closed Topic", is_closed=True)

    assert len(mgr.get_topics("-100999", include_closed=True)) == 2
    active_only = mgr.get_topics("-100999", include_closed=False)
    assert len(active_only) == 1
    assert active_only[0].thread_id == 1


def test_topic_manager_seed_from_config(tmp_path):
    mgr = TopicManager(persistence_file=str(tmp_path / "topics.json"))
    mgr.seed_from_config("-100555", {1: "General", 10: "Dev"})

    topics = mgr.get_topics("-100555")
    assert len(topics) == 2
    assert topics[0].name == "General"
    assert topics[1].name == "Dev"


def test_topic_manager_mongodb(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    mock_col = MagicMock()
    mock_col.find.return_value = [
        {"_id": "-100777:5", "chat_id": "-100777", "thread_id": 5, "name": "From Mongo", "is_closed": False}
    ]

    mock_client = MagicMock()
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col

    monkeypatch.setattr("pymongo.MongoClient", lambda *a, **kw: mock_client)

    mgr = TopicManager(persistence_file=str(tmp_path / "topics.json"), mongodb_uri="mongodb://fake:27017")
    topics = mgr.get_topics("-100777")
    assert len(topics) == 1
    assert topics[0].name == "From Mongo"

    mgr.record_topic("-100777", 6, "New Topic")
    assert mock_col.replace_one.called

    mgr.delete_topic("-100777", 6)
    assert mock_col.delete_one.called


