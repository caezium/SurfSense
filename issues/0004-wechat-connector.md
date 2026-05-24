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
