# In-app feedback widget on Q&A answers

Type: AFK

## What

Add 👍 / 👎 / "Comment" controls under every assistant answer in the chat UI. Persist to a new `feedback` table.

## Acceptance

- Backend migration adds `feedback(id, message_id, workspace_id, user_id, rating, comment, created_at)`.
- POST `/api/feedback`, idempotent on `(message_id, user_id)`.
- GET `/api/feedback?workspace_id=...&since=...` returns rows for a future reviewer dashboard.
- Frontend: optimistic UI under each assistant message.
- Tests cover the upsert + the read endpoint.

## Out of scope

- Reviewer dashboard UI.
- Aggregations / analytics.
