"""Service layer for assistant-message feedback."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import (
    Feedback,
    FeedbackRating,
    NewChatMessage,
    NewChatMessageRole,
    User,
)


async def upsert_feedback(
    session: AsyncSession,
    *,
    message_id: int,
    rating: FeedbackRating,
    comment: str | None,
    user: User,
) -> Feedback:
    """
    Insert or update the current user's feedback for a single assistant message.

    Idempotent on (message_id, user_id) per issue 0005. Returns the persisted
    row. Raises 404 if the message doesn't exist, 400 if it isn't an assistant
    message.
    """
    result = await session.execute(
        select(NewChatMessage)
        .options(selectinload(NewChatMessage.thread))
        .filter(NewChatMessage.id == message_id)
    )
    message = result.scalars().first()

    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")

    if message.role != NewChatMessageRole.ASSISTANT:
        raise HTTPException(
            status_code=400,
            detail="Feedback can only be left on assistant responses",
        )

    search_space_id = message.thread.search_space_id

    existing_result = await session.execute(
        select(Feedback).filter(
            Feedback.message_id == message_id,
            Feedback.user_id == user.id,
        )
    )
    existing = existing_result.scalars().first()

    if existing is None:
        row = Feedback(
            message_id=message_id,
            search_space_id=search_space_id,
            user_id=user.id,
            rating=rating,
            comment=comment,
        )
        session.add(row)
    else:
        existing.rating = rating
        existing.comment = comment
        # onupdate handles updated_at on flush, but set explicitly so the
        # returned row carries the new timestamp even before commit.
        existing.updated_at = datetime.now(UTC)
        row = existing

    await session.commit()
    await session.refresh(row)
    return row


async def list_feedback(
    session: AsyncSession,
    *,
    search_space_id: int,
    since: datetime | None = None,
) -> list[Feedback]:
    """
    Return feedback rows for the given workspace, newest first.

    `since` is an inclusive lower bound on created_at — useful for incremental
    pulls from a future reviewer dashboard.
    """
    stmt = select(Feedback).filter(Feedback.search_space_id == search_space_id)
    if since is not None:
        stmt = stmt.filter(Feedback.created_at >= since)
    stmt = stmt.order_by(Feedback.created_at.desc())

    result = await session.execute(stmt)
    return list(result.scalars().all())
