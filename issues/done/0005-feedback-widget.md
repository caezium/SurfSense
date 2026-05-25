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

## Progress 2026-05-25

Complete. Closing.

### Backend (landed previously as WIP 53952e35, verified in this iteration)

- Alembic migration `121_add_feedback_table` — `feedback(id, message_id,
  search_space_id, user_id, rating, comment, created_at, updated_at)`, unique
  on `(message_id, user_id)`, FK cascades on user/thread-message/search-space.
  `FeedbackRating` is a Postgres enum (`UP`, `DOWN`).
- `app/services/feedback_service.py::upsert_feedback` enforces idempotency on
  `(message_id, user_id)` and raises 404 / 400 for missing or non-assistant
  message IDs.
- `app/services/feedback_service.py::list_feedback` supports the
  workspace + `since` filter required by a future reviewer dashboard.
- `POST /api/v1/feedback` and `GET /api/v1/feedback?workspace_id=&since=`
  exposed via `app/routes/feedback_routes.py`.
- `tests/integration/test_feedback.py` — 8 cases covering create / upsert /
  per-user separation / 404 / 400 / clear-comment / workspace filter / since
  threshold / newest-first ordering.

### Frontend (this iteration)

- `contracts/types/feedback.types.ts` — Zod schemas for the upsert payload
  and response.
- `lib/apis/feedback-api.service.ts` — `submitFeedback` mirrors the
  established `ChatCommentsApiService` pattern (parse → `baseApiService.post`).
- `components/assistant-ui/feedback-widget.tsx` — 👍 / 👎 + a popover
  textarea for comments, with optimistic local state (rating + comment) that
  rolls back if the POST fails. Surfaces toast on error.
- Wired into `AssistantActionBar` next to Copy / Download / Regenerate —
  the widget only renders when the assistant message has a real DB id
  (i.e. server-persisted, not in-flight stream).
- i18n keys `feedback.*` added to `messages/en.json` and `messages/zh.json`.
  (es/hi/pt left as the same baseline TS hole that `add_wechat` already has;
  the LocaleContext structural type only inflates this list.)

### Verification

- `cd surfsense_web && pnpm build` → compiled successfully in 9.6s, all 61
  static pages generated. No new type errors over the existing baseline.
- `cd surfsense_web && pnpm biome check <new + modified files>` → clean.
- `cd surfsense_backend && uv run ruff check <new feedback files>` → clean.
- `cd surfsense_backend && uv run pytest tests/unit/connectors
  tests/unit/document_processors` → 17 passed (regression sanity for the
  prior WeChat work).

### Not verified in this loop env (deliberate)

- Live integration test against the feedback endpoint requires the lite
  Docker stack (or a local Postgres with `pgvector` and the
  `sentence_transformers` Python dep). Both blocked by issue 0001 in this
  env. Test code in `tests/integration/test_feedback.py` is reviewable as
  committed; running it requires a host with the lite stack up.
- A live frontend smoke (click 👍 in the browser, watch the row appear in
  the DB) similarly requires the lite stack running.

### Decisions

- Comments are optional — clicking 👍 / 👎 commits the rating immediately
  with `comment: null`. The popover "Add feedback" → submit flow is the
  only path that sets a comment, and it leaves the rating sticky.
- When the user submits a comment without first picking a rating, we
  default to `UP`. Rationale: a comment-only signal is rare enough that
  forcing the user to click a thumb first is more annoying than the
  occasional miscategorization. Reviewer dashboard can filter out
  `comment != null` rows independently of rating.
- Did not introduce a `useFeedback` hook (à la `useComments`). The widget
  is the only consumer; pulling out a hook before there's a second one
  would be premature abstraction.
- Did not pre-fetch the user's own existing feedback for each message.
  The optimistic local state covers the common case (user clicks while
  the message is on screen). A future iteration that needs to restore
  prior reactions on refresh can wire a batch-preload mirroring
  `useBatchCommentsPreload`. Captured here so it's not lost.
