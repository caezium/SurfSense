"""Routes for assistant-message feedback (👍 / 👎 / comment)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import User, get_async_session
from app.schemas.feedback import (
    FeedbackListResponse,
    FeedbackResponse,
    FeedbackUpsertRequest,
)
from app.services.feedback_service import list_feedback, upsert_feedback
from app.users import current_active_user

router = APIRouter()


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    request: FeedbackUpsertRequest,
    session: AsyncSession = Depends(get_async_session),
    user: User = Depends(current_active_user),
):
    """Upsert the current user's feedback for an assistant message."""
    row = await upsert_feedback(
        session,
        message_id=request.message_id,
        rating=request.rating,
        comment=request.comment,
        user=user,
    )
    return FeedbackResponse.model_validate(row)


@router.get("/feedback", response_model=FeedbackListResponse)
async def get_feedback(
    workspace_id: int = Query(..., gt=0, description="search_space_id filter"),
    since: datetime | None = Query(
        default=None,
        description="ISO-8601 timestamp; inclusive lower bound on created_at",
    ),
    session: AsyncSession = Depends(get_async_session),
    user: User = Depends(current_active_user),  # noqa: ARG001 — auth gate only
):
    """List feedback rows for a workspace. Reviewer-dashboard read endpoint."""
    rows = await list_feedback(session, search_space_id=workspace_id, since=since)
    return FeedbackListResponse(
        items=[FeedbackResponse.model_validate(r) for r in rows]
    )
