"""Tests for session management."""

import pytest

from app.domain.session import Message, MessageRole, Session, SessionStatus
from app.repository.session import SessionRepository


class TestSession:
    """Tests for Session domain entity."""

    def test_session_creation(self):
        session = Session(title="Test Session")
        
        assert session.title == "Test Session"
        assert session.status == SessionStatus.ACTIVE
        assert session.message_count == 0

    def test_add_user_message(self):
        session = Session()
        message = session.add_user_message("Hello")
        
        assert session.message_count == 1
        assert message.role == MessageRole.USER
        assert message.text_content == "Hello"

    def test_add_assistant_message(self):
        session = Session()
        message = session.add_assistant_message("Hi there!")
        
        assert session.message_count == 1
        assert message.role == MessageRole.ASSISTANT
        assert message.text_content == "Hi there!"

    def test_add_system_message(self):
        session = Session()
        session.add_system_message("You are a helpful assistant.")
        
        assert session.message_count == 1
        assert session.messages[0].role == MessageRole.SYSTEM

    def test_system_message_goes_first(self):
        session = Session()
        session.add_user_message("Hello")
        session.add_system_message("System prompt")
        
        assert session.messages[0].role == MessageRole.SYSTEM
        assert session.messages[1].role == MessageRole.USER

    def test_to_openai_messages(self):
        session = Session(system_prompt="You are helpful.")
        session.add_user_message("Hello")
        session.add_assistant_message("Hi!")
        
        messages = session.to_openai_messages()
        
        assert len(messages) == 3
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert messages[2]["role"] == "assistant"


class TestMessage:
    """Tests for Message domain entity."""

    def test_message_from_text(self):
        message = Message.from_text(MessageRole.USER, "Hello world")
        
        assert message.role == MessageRole.USER
        assert message.text_content == "Hello world"

    def test_message_to_openai_format(self):
        message = Message.from_text(MessageRole.USER, "Test")
        
        result = message.to_openai_format()
        
        assert result["role"] == "user"
        assert result["content"] == "Test"


class TestSessionRepository:
    """Tests for SessionRepository."""

    @pytest.fixture
    async def repo(self):
        repo = SessionRepository()
        await repo.clear()
        return repo

    @pytest.mark.asyncio
    async def test_create_session(self, repo):
        session = await repo.create(title="New Session")
        
        assert session.title == "New Session"
        assert session.status == SessionStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_get_by_id(self, repo):
        created = await repo.create(title="Test")
        
        retrieved = await repo.get_by_id(created.id)
        
        assert retrieved is not None
        assert retrieved.id == created.id

    @pytest.mark.asyncio
    async def test_delete_session(self, repo):
        session = await repo.create(title="To Delete")
        
        deleted = await repo.delete(session.id)
        
        assert deleted is True
        assert await repo.get_by_id(session.id) is None

    @pytest.mark.asyncio
    async def test_add_message(self, repo):
        session = await repo.create()
        
        message = await repo.add_message(session.id, MessageRole.USER, "Hello")
        
        assert message is not None
        assert message.text_content == "Hello"
        
        updated = await repo.get_by_id(session.id)
        assert updated.message_count == 1

    @pytest.mark.asyncio
    async def test_lru_eviction(self):
        repo = SessionRepository(max_sessions=3)
        
        # Create 4 sessions
        for i in range(4):
            await repo.create(title=f"Session {i}")
        
        # Should only have 3
        count = await repo.count()
        assert count == 3
