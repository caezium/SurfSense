"""Pydantic schemas for assistant-message feedback."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db import FeedbackRating


class FeedbackUpsertRequest(BaseModel):
    """POST body. Idempotent on (message_id, user_id)."""

    message_id: int = Field(..., gt=0)
    rating: FeedbackRating
    comment: str | None = Field(default=None, max_length=5000)


class FeedbackResponse(BaseModel):
    id: int
    message_id: int
    search_space_id: int
    user_id: UUID
    rating: FeedbackRating
    comment: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FeedbackListResponse(BaseModel):
    items: list[FeedbackResponse]
