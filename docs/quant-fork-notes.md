# Quant fork notes — running SurfSense lite

Branch: `quant/ralph-loop` (off `lite-docker`).

This document captures the reproducible commands for spinning up the **lite**
Docker stack and running an end-to-end smoke test: register → upload PDF →
ask a question → get a cited answer. Anything that diverges from upstream
SurfSense is recorded here so we can decide later whether to upstream it.

## Prerequisites

- Docker 25+ with Compose v2
- `curl` and `jq` on the host (used by `scripts/quant-smoke.sh`)
- An OpenAI API key (for embeddings + chat). Cohere keys also work for
  embeddings; replace where indicated below.

## Required env vars

Copy `docker/.env.example` → `docker/.env`, then set:

```dotenv
SECRET_KEY=<openssl rand -base64 32>
AUTH_TYPE=LOCAL
REGISTRATION_ENABLED=TRUE

# Lite stack must use an API-based embedding model — the bundled
# sentence-transformers requires torch, which is NOT in the lite image.
EMBEDDING_MODEL=openai://text-embedding-3-small

# Lite stack should NOT use local Docling parsing (heavy ML deps).
ETL_SERVICE=LLAMACLOUD     # or UNSTRUCTURED, or DOCLING via remote service

# Disable local TTS/STT/rerankers
TTS_SERVICE=openai/tts-1
STT_SERVICE=openai/whisper-1
RERANKERS_ENABLED=FALSE

# Provider keys consumed by chonkie/LiteLLM at runtime
OPENAI_API_KEY=sk-...
# Optional: LLAMA_CLOUD_API_KEY=llx-...   (if ETL_SERVICE=LLAMACLOUD)
```

Keys are read from the host environment by `docker-compose` and forwarded via
`.env`. **Never commit real keys** — `docker/.env` is git-ignored. A redacted
template lives at `docker/.env.local.example` (see below).

## Bring the lite stack up

```bash
# from repo root
docker compose \
  -f docker/docker-compose.yml \
  -f docker/docker-compose.lite.yml \
  --env-file docker/.env \
  up -d --build
```

This builds `surfsense-backend-lite:latest` from `surfsense_backend/Dockerfile.lite`
with `INSTALL_LOCAL_MODELS=false`, producing a ~2-3 GB image instead of ~16 GB.

Wait for `backend` to be healthy:

```bash
docker compose -f docker/docker-compose.yml -f docker/docker-compose.lite.yml ps
curl -fsS http://localhost:8929/health
```

Frontend is on `http://localhost:3929`.

## Smoke test

```bash
export OPENAI_API_KEY=sk-...
./scripts/quant-smoke.sh
```

The script:
1. Hits `/health` until the API is up.
2. Registers a fresh test user (`smoke+<timestamp>@quant.local`).
3. Logs in to get a JWT.
4. Creates a personal LLM config pointing at OpenAI.
5. Creates a search space and pins its `agent_llm_id` to the new config.
6. Downloads a tiny sample PDF (logged URL inside the script).
7. Uploads it via `/api/v1/documents/fileupload`.
8. Polls `/api/v1/documents/status` until the doc is `READY`.
9. Creates a chat thread and POSTs a question to `/api/v1/new_chat`.
10. Parses the SSE stream, captures the assistant answer + citations.
11. Prints `PASS` or `FAIL` and writes the transcript to `docs/smoke-output.md`.

Exit code is 0 on PASS, non-zero on any failure.

## Divergence from upstream

Tracked here so a future merge can decide what to keep:

| Area | Divergence | Reason |
|------|------------|--------|
| `docker/.env.example` | Adds `.env.local.example` redacted template | Quant smoke test needs reproducible env without committing keys |
| `scripts/quant-smoke.sh` | New | Issue 0001 acceptance |
| `docs/smoke-output.md` | New | Captures Q+A+citations for the smoke run |
| `EMBEDDING_MODEL` default | We recommend `openai://text-embedding-3-small` for lite | Default `sentence-transformers/all-MiniLM-L6-v2` needs torch, not in lite image |
| `surfsense_web/lib/features.ts` + `NEXT_PUBLIC_QUANT_BETA` | New env-gated allowlist hides every connector except Notion + WeChat from the catalog/source-add modal when `true` | Issue 0003 — beta researchers should not be distracted by 27+ unsupported sources |
| `EnumConnectorName.WECHAT_CONNECTOR` | New enum entry (no UI/data wired yet) | Forward-declared so issue 0004 (WeChat connector) can wire data without touching enums |
| `SearchSourceConnectorType.WECHAT_CONNECTOR` | Backend enum entry mirroring frontend | Issue 0004 — backend needs to recognize the connector type for future indexer dispatch |
| `surfsense_backend/app/connectors/wechat/` | New connector module (URL → parsed article: title, author, date, markdown body, image URLs) with cached-HTML unit tests | Issue 0004 — single-URL 公众号 ingest. Route + indexer dispatch wiring is a deliberate follow-up |
| `beautifulsoup4` added as direct dep | Was transitive via firecrawl/markdownify; now imported explicitly by the WeChat connector | Avoid relying on transitive availability for first-party code |
| `DocumentType.WECHAT_ARTICLE` + `process_wechat_article_task` Celery task + `/documents` POST branch + `add_wechat_article_document` processor | New backend wiring routes a WeChat URL through the standard 2-phase document flow (pending → processing → ready/failed) | Issue 0004 follow-up — completes the ingest path so the frontend can POST a 公众号 URL to `/api/v1/documents` and get a queryable document, mirroring the YouTube pattern |
| `documentTypeEnum` adds `WECHAT_ARTICLE` (frontend) | Lets the existing `createDocumentMutationAtom` accept WeChat URLs as a document_type | Issue 0004 follow-up — backend now accepts it; a dedicated `wechat-crawler` URL-input view is still pending (parallels `youtube-crawler-view.tsx`) |
| `surfsense_web/Dockerfile` + `docker-entrypoint.js` | Added `NEXT_PUBLIC_QUANT_BETA` placeholder + runtime substitution | Keeps a single image runtime-reconfigurable between beta and full mode |
| `feedback` table + `Feedback` SQLAlchemy model + `FeedbackRating` enum (`UP` / `DOWN`) | New persistence for 👍/👎/comment on assistant messages. Unique on `(message_id, user_id)`; FK cascades on user + thread message + search space | Issue 0005 — beta reviewers need a way to log signal on every answer without a separate tool |
| `POST /api/v1/feedback` + `GET /api/v1/feedback?workspace_id=&since=` | Upsert + workspace-scoped list endpoints | Issue 0005 acceptance; POST is idempotent on `(message_id, user_id)` so the optimistic UI can fire on every click |
| `surfsense_web/components/assistant-ui/feedback-widget.tsx` + wire-in via `AssistantActionBar` | 👍 / 👎 + popover comment under each assistant message; optimistic local state with rollback on POST failure | Issue 0005 frontend slice |
| Alembic `121_add_feedback_table` | New migration introducing the table + `feedback_rating` Postgres enum | Migrations run before app boot in the lite stack |

## Known gaps surfaced while running 0001

If anything in the flow breaks because SurfSense's design doesn't fit the
quant-researcher use case, a corresponding `docs/fit-gaps/NNNN-*.md` will be
added. None at the time of this commit beyond the one tracked under
0001-no-api-key-available (cannot run a full smoke pass in the current env;
script is written and validated to compose level).
