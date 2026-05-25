"""Integration tests for the assistant-message feedback endpoint (issue 0005).

Covers the two acceptance criteria from the issue:
- POST is idempotent on (message_id, user_id) — second submission updates the
  same row instead of creating a new one.
- GET filters by workspace_id and respects the optional `since` lower bound.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import (
    Feedback,
    FeedbackRating,
    NewChatMessage,
    NewChatMessageRole,
    NewChatThread,
    SearchSpace,
    User,
)
from app.services.feedback_service import list_feedback, upsert_feedback

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def db_thread(
    db_session: AsyncSession, db_search_space: SearchSpace, db_user: User
) -> NewChatThread:
    thread = NewChatThread(
        title="Test Thread",
        search_space_id=db_search_space.id,
        created_by_id=db_user.id,
    )
    db_session.add(thread)
    await db_session.flush()
    return thread


@pytest_asyncio.fixture
async def db_assistant_message(
    db_session: AsyncSession, db_thread: NewChatThread
) -> NewChatMessage:
    msg = NewChatMessage(
        role=NewChatMessageRole.ASSISTANT,
        content={"type": "text", "text": "test answer"},
        thread_id=db_thread.id,
    )
    db_session.add(msg)
    await db_session.flush()
    return msg


@pytest_asyncio.fixture
async def db_user_message(
    db_session: AsyncSession, db_thread: NewChatThread, db_user: User
) -> NewChatMessage:
    msg = NewChatMessage(
        role=NewChatMessageRole.USER,
        content={"type": "text", "text": "what is this"},
        thread_id=db_thread.id,
        author_id=db_user.id,
    )
    db_session.add(msg)
    await db_session.flush()
    return msg


@pytest_asyncio.fixture
async def db_user_b(db_session: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        email="other@surfsense.net",
        hashed_password="hashed",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


async def _count_feedback(session: AsyncSession, message_id: int) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Feedback)
        .where(Feedback.message_id == message_id)
    )
    return result.scalar_one()


# ---------------------------------------------------------------------------
# Upsert
# ---------------------------------------------------------------------------


class TestUpsertFeedback:
    async def test_creates_row_on_first_submission(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_search_space: SearchSpace,
        db_user: User,
    ):
        row = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment="grounded answer",
            user=db_user,
        )

        assert row.id is not None
        assert row.message_id == db_assistant_message.id
        assert row.user_id == db_user.id
        assert row.search_space_id == db_search_space.id
        assert row.rating == FeedbackRating.UP
        assert row.comment == "grounded answer"
        assert await _count_feedback(db_session, db_assistant_message.id) == 1

    async def test_second_submission_same_user_updates_row(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_user: User,
    ):
        first = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment="looks good",
            user=db_user,
        )
        second = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.DOWN,
            comment="actually wrong on the bps figure",
            user=db_user,
        )

        assert first.id == second.id, "upsert must reuse the same row"
        assert second.rating == FeedbackRating.DOWN
        assert second.comment == "actually wrong on the bps figure"
        assert await _count_feedback(db_session, db_assistant_message.id) == 1

    async def test_different_users_create_separate_rows(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_user: User,
        db_user_b: User,
    ):
        await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment=None,
            user=db_user,
        )
        await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.DOWN,
            comment=None,
            user=db_user_b,
        )

        assert await _count_feedback(db_session, db_assistant_message.id) == 2

    async def test_404_when_message_missing(
        self, db_session: AsyncSession, db_user: User
    ):
        with pytest.raises(HTTPException) as excinfo:
            await upsert_feedback(
                db_session,
                message_id=99999,
                rating=FeedbackRating.UP,
                comment=None,
                user=db_user,
            )
        assert excinfo.value.status_code == 404

    async def test_400_when_message_is_not_assistant(
        self,
        db_session: AsyncSession,
        db_user_message: NewChatMessage,
        db_user: User,
    ):
        with pytest.raises(HTTPException) as excinfo:
            await upsert_feedback(
                db_session,
                message_id=db_user_message.id,
                rating=FeedbackRating.UP,
                comment=None,
                user=db_user,
            )
        assert excinfo.value.status_code == 400

    async def test_comment_can_be_cleared_on_update(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_user: User,
    ):
        await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment="initial note",
            user=db_user,
        )
        cleared = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment=None,
            user=db_user,
        )
        assert cleared.comment is None


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------


class TestListFeedback:
    async def test_returns_only_rows_in_workspace(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_search_space: SearchSpace,
        db_user: User,
        db_user_b: User,
    ):
        # In-workspace row from db_user
        await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment=None,
            user=db_user,
        )
        # In-workspace row from db_user_b
        await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.DOWN,
            comment="cited wrong table",
            user=db_user_b,
        )

        # Out-of-workspace row: new search space + thread + message in it
        other_space = SearchSpace(name="Other Space", user_id=db_user.id)
        db_session.add(other_space)
        await db_session.flush()
        other_thread = NewChatThread(
            title="Other thread",
            search_space_id=other_space.id,
            created_by_id=db_user.id,
        )
        db_session.add(other_thread)
        await db_session.flush()
        other_msg = NewChatMessage(
            role=NewChatMessageRole.ASSISTANT,
            content={"type": "text", "text": "other"},
            thread_id=other_thread.id,
        )
        db_session.add(other_msg)
        await db_session.flush()
        await upsert_feedback(
            db_session,
            message_id=other_msg.id,
            rating=FeedbackRating.UP,
            comment=None,
            user=db_user,
        )

        rows = await list_feedback(db_session, search_space_id=db_search_space.id)
        assert len(rows) == 2
        assert all(r.search_space_id == db_search_space.id for r in rows)

    async def test_since_lower_bound_filters_older_rows(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_search_space: SearchSpace,
        db_user: User,
        db_user_b: User,
    ):
        old = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment="old",
            user=db_user,
        )
        new = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.DOWN,
            comment="new",
            user=db_user_b,
        )

        # Force a deterministic ordering: backdate `old`.
        old.created_at = new.created_at - timedelta(hours=2)
        await db_session.flush()

        threshold = new.created_at - timedelta(minutes=1)
        rows = await list_feedback(
            db_session, search_space_id=db_search_space.id, since=threshold
        )
        assert [r.id for r in rows] == [new.id]

    async def test_orders_newest_first(
        self,
        db_session: AsyncSession,
        db_assistant_message: NewChatMessage,
        db_search_space: SearchSpace,
        db_user: User,
        db_user_b: User,
    ):
        first = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.UP,
            comment=None,
            user=db_user,
        )
        second = await upsert_feedback(
            db_session,
            message_id=db_assistant_message.id,
            rating=FeedbackRating.DOWN,
            comment=None,
            user=db_user_b,
        )
        # Make sure second is strictly after first regardless of clock resolution.
        first.created_at = datetime.now(UTC) - timedelta(seconds=10)
        second.created_at = datetime.now(UTC)
        await db_session.flush()

        rows = await list_feedback(db_session, search_space_id=db_search_space.id)
        assert [r.id for r in rows] == [second.id, first.id]
