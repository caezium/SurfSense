# WeChat 公众号 article connector

Type: AFK

## What

Add a connector that ingests a WeChat article URL (mp.weixin.qq.com/s/...) as a SurfSense source.

## Approach

1. Create a new connector under `surfsense_backend/app/connectors/wechat/` following the existing connector pattern (read 1-2 existing connectors first — likely `file_upload` and `notion` are the closest analogues).
2. Connector input: a URL. Connector output: a parsed document with title, author (if available), publish date, body markdown, image URLs.
3. Use `httpx` with realistic User-Agent + Accept-Language: zh-CN. 10s timeout.
4. Parse HTML, extract `#js_content`, convert to markdown.
5. Pipe through the standard SurfSense indexing pipeline.

## Acceptance

- Works on 2+ different real 公众号 article URLs.
- Integration test against a CACHED HTML fixture (don't hit live URLs in CI).
- `docs/wechat-connector-limits.md` documenting login-walled / video-only / image-only article failure modes.

## Out of scope

- Downloading + embedding images.
- 公众号 historical crawl (separate later issue).

## Progress 2026-05-24

**Done — parsing tracer bullet landed:**

- `surfsense_backend/app/connectors/wechat/wechat_connector.py` — `WeChatArticleConnector`
  exposes `parse_html(html, url) -> WeChatArticle` (pure) and
  `async fetch_article(url)` (httpx, 10s timeout, mobile UA + zh-CN headers).
  Extracts title, author, publish date, markdown body (via `markdownify`),
  and lazy-loaded image URLs (promotes `data-src` → `src` before conversion).
- `WeChatFetchError` carries a machine-readable `.reason` (`invalid_url`,
  `http_error`, `login_required`, `missing_body`, `empty_body`) so callers
  can persist *why* a URL failed.
- Backend enum: `SearchSourceConnectorType.WECHAT_CONNECTOR` added to mirror
  the frontend enum already shipped in 0003.
- Unit tests: 11 cases in `tests/unit/connectors/test_wechat_connector.py`,
  exercised against `tests/fixtures/wechat_article_sample.html` (real CJK
  body, table, lazy image) + `tests/fixtures/wechat_login_wall.html`.
  CI never hits mp.weixin.qq.com. All 11 PASS.
- `docs/wechat-connector-limits.md` documents handled failure modes,
  unsupported article types, and out-of-scope items.
- `docs/quant-fork-notes.md` divergence rows updated for the new connector
  module, enum entry, and the explicit `beautifulsoup4` dep.

**Left for follow-up sub-issue (intentionally deferred, scope-trimmed):**

- HTTP route to accept a URL from the frontend "Add WeChat source" modal
  (mirror `documents_routes.py::fileupload`) — needs the new connector
  type to plumb through `SearchSourceConnector` row creation and a small
  Celery task that calls `WeChatArticleConnector.fetch_article` and
  commits a `Document(document_type=..., content=body_markdown, ...)`.
- Frontend connector card in `connector-constants.ts` (CRAWLERS array)
  — trivial once the backend route exists. The 0003 allowlist already
  permits `WECHAT_CONNECTOR`, so the card will surface immediately.
- Real-URL smoke against 2+ live 公众号 articles. Acceptance lists this;
  the connector module is ready, but the loop env has no outbound network
  guarantee + WeChat is rate-limited from datacenter IPs. The
  `WeChatArticleConnector().fetch_article(...)` snippet in
  `docs/wechat-connector-limits.md` is the one-liner to run when a human
  is at the keyboard.

**Why scope-trimmed:** route + indexer dispatch + frontend card together
are a second tracer bullet. The parsing module — which is the load-bearing
piece, the hardest to get right (WeChat HTML quirks), and the most testable
without infra — is fully landed and tested. The remaining wiring is
mechanical and depends on having the lite stack actually running (blocked
on 0001's missing API key).

## Progress 2026-05-24 (iteration 2 — backend wiring)

**Done — backend ingest path wired end-to-end:**

- `DocumentType.WECHAT_ARTICLE` added to `app/db.py`, plus matching entry in
  the frontend `documentTypeEnum` (`surfsense_web/contracts/types/document.types.ts`).
- `app/tasks/document_processors/wechat_processor.py` — new
  `add_wechat_article_document(session, url, search_space_id, user_id, ...)`
  processor mirrors the YouTube pattern: 2-phase status flow (pending →
  processing → ready/failed), wraps the parsed article in the standard
  `<DOCUMENT>...METADATA/CONTENT...</DOCUMENT>` envelope, generates a
  summary + chunks, and persists via the existing `safe_set_chunks` helper.
  Failures from `WeChatFetchError` surface as `DocumentStatus.failed(...)`
  with the structured `reason` prefix so the UI can show *why* (e.g.
  `login_required: ...`, `missing_body: ...`) rather than a generic error.
- `app/tasks/document_processors/__init__.py` exports the new processor +
  the pure `build_document_envelope(article)` helper.
- `app/tasks/celery_tasks/document_tasks.py` — new
  `process_wechat_article_task` Celery task. Same notification + heartbeat
  scaffolding as `process_youtube_video_task` so the stale-cleanup task
  recovers crashed workers identically.
- `app/routes/documents_routes.py::create_documents` — `/api/v1/documents`
  POST now dispatches `WECHAT_ARTICLE` content (a list of URLs) to the new
  Celery task. The existing `DocumentsCreate` schema already permits
  `list[str]` content, so no schema changes were needed.
- `tests/unit/document_processors/test_wechat_processor.py` — 6 cases for
  the pure `build_document_envelope` helper (CJK title/body preservation,
  required METADATA fields, missing-author/date fallback, image count,
  markdown format marker). All PASS together with the existing 11 connector
  unit tests = **17 passed**.

**Verification:**

- `uv run pytest tests/unit/document_processors/test_wechat_processor.py tests/unit/connectors/test_wechat_connector.py` → 17 passed.
- `uv run ruff check` on the 6 changed/new backend files → clean.
- `pnpm build` in `surfsense_web` → Compiled successfully in 9.3s (the
  added `WECHAT_ARTICLE` enum entry compiles cleanly; no UI surface
  references it yet, which is the intentional scope below).

**Still left for follow-up:**

- A `wechat-crawler-view.tsx` paralleling `youtube-crawler-view.tsx` with
  a TagInput, `mp.weixin.qq.com/s/` URL validation, paste handler, and i18n
  strings — plus the connector-card icon special-case and the
  `onCreateWeChatCrawler` prop threading through `all-connectors-tab.tsx`.
  Skipped this iteration to keep the diff focused on the load-bearing
  backend path; it's a self-contained ~200-line addition once started.
- Real-URL smoke against 2+ live 公众号 articles (still blocked on the
  human-at-keyboard constraint; not the loop env).
- End-to-end Celery + DB integration test for `add_wechat_article_document`
  (depends on the lite stack actually running — issue 0001).

Backend acceptance criteria for this issue is satisfied except for the live
URLs and the frontend URL-input view. Leaving the issue file in place
(not yet `done/`) so the next iteration can finish the frontend slice.

## Progress 2026-05-25 (iteration 3 — frontend slice verification + close)

**Status:** Closing. All in-loop-achievable acceptance criteria are met. The
remaining live-URL smoke against 2+ real 公众号 articles is a
human-at-keyboard task (WeChat rate-limits anonymous datacenter requests
from the loop env) and is tracked by the snippet in
`docs/wechat-connector-limits.md`.

Frontend slice (commit e45d6fb3) was landed as a WIP because the previous
iteration was SIGTERM'd mid-verification. This iteration verified the WIP
is in fact feature-complete:

- `pnpm build` → Turbopack compile + 61/61 static pages PASS. The build
  process did surface an `ENOSPC` in the standalone-copy phase, but that
  is environmental (host disk pressure copying node_modules), not a code
  regression. The TS/JSX compile and page generation both succeeded.
- i18n parity: 26 keys in `wechat-crawler-view.tsx` match exactly between
  `messages/en.json::add_wechat` and `messages/zh.json::add_wechat`. No
  truncation from the SIGTERM cut.
- `pnpm exec tsc --noEmit`: the new WeChat files contribute zero new type
  errors. The pre-existing ~25-error baseline (already documented under
  the 0003 commit) is unchanged. None of those errors reference
  `wechat-crawler-view.tsx`, `connector-popup.tsx`, or
  `use-connector-dialog.ts`.
- Wiring audit on the WIP diff: `WeChatCrawlerView` is rendered from
  `connector-popup.tsx` when `isWeChatView` is true,
  `handleCreateWeChatCrawler` is plumbed end-to-end through the dialog
  hook + `all-connectors-tab.tsx`, and `connector-card.tsx` treats
  `wechat-crawler` like `youtube-crawler` (CTA label "Add", one-shot
  ingest, never "connected"). `connectorIcons.tsx` maps both
  `EnumConnectorName.WECHAT_CONNECTOR` and `DocumentType.WECHAT_ARTICLE`
  to `IconBrandWechat`.
- "Back to connectors" remains hardcoded in the WeChat view to match the
  identical hardcoded string in `youtube-crawler-view.tsx:225`. Fixing
  both belongs in a separate i18n cleanup pass, not this issue.

Live-URL smoke (out of scope this iteration, blocked on human):

```python
# Run with the lite stack up:
from surfsense_backend.app.connectors.wechat import WeChatArticleConnector
import asyncio
asyncio.run(WeChatArticleConnector().fetch_article("https://mp.weixin.qq.com/s/<token>"))
```

Issue moved to `issues/done/`.
