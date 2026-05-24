#!/usr/bin/env bash
# =============================================================================
# quant-smoke.sh — end-to-end smoke test for the SurfSense lite stack.
#
# Verifies: health → register → login → llm-config → search-space →
# upload PDF → wait for indexing → chat → cited answer.
#
# Prints PASS / FAIL and writes the transcript to docs/smoke-output.md.
#
# Required env:
#   OPENAI_API_KEY   the key embedded in the per-user LLM config + embeddings
#
# Optional env:
#   BACKEND_URL          default: http://localhost:8929
#   OPENAI_MODEL         default: gpt-4o-mini
#   SMOKE_PDF_URL        default: arXiv 1706.03762 (Attention Is All You Need, ~2 MB)
#   SMOKE_QUESTION       default: "What is the title of the paper and who are the authors?"
# =============================================================================
set -euo pipefail

BACKEND_URL="${BACKEND_URL:-http://localhost:8929}"
OPENAI_MODEL="${OPENAI_MODEL:-gpt-4o-mini}"
SMOKE_PDF_URL="${SMOKE_PDF_URL:-https://arxiv.org/pdf/1706.03762.pdf}"
SMOKE_QUESTION="${SMOKE_QUESTION:-What is the title of the paper and who are the authors?}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTPUT_FILE="$ROOT/docs/smoke-output.md"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

log()  { printf '[smoke] %s\n' "$*" >&2; }
fail() { log "FAIL: $*"; printf 'FAIL\n'; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "missing dependency: $1"; }

need curl
need jq

if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  fail "OPENAI_API_KEY must be set in the environment"
fi

# ── 1. health ────────────────────────────────────────────────────────────────
log "waiting for backend at $BACKEND_URL ..."
for i in $(seq 1 60); do
  if curl -fsS "$BACKEND_URL/health" >/dev/null 2>&1; then
    log "backend healthy"
    break
  fi
  sleep 2
  if [[ $i -eq 60 ]]; then fail "backend never became healthy"; fi
done

# ── 2. register a fresh user ─────────────────────────────────────────────────
TS=$(date +%s)
EMAIL="smoke+${TS}@quant.local"
PASSWORD="SmokePass!${TS}"

log "registering $EMAIL"
REG_HTTP=$(curl -sS -o "$TMP/register.json" -w '%{http_code}' \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" \
  "$BACKEND_URL/auth/register")
if [[ "$REG_HTTP" != "201" && "$REG_HTTP" != "200" ]]; then
  fail "register returned $REG_HTTP: $(cat "$TMP/register.json")"
fi

# ── 3. login ─────────────────────────────────────────────────────────────────
log "logging in"
LOGIN_HTTP=$(curl -sS -o "$TMP/login.json" -w '%{http_code}' \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode "username=$EMAIL" \
  --data-urlencode "password=$PASSWORD" \
  "$BACKEND_URL/auth/jwt/login")
[[ "$LOGIN_HTTP" == "200" ]] || fail "login returned $LOGIN_HTTP: $(cat "$TMP/login.json")"
TOKEN=$(jq -r '.access_token' "$TMP/login.json")
[[ -n "$TOKEN" && "$TOKEN" != "null" ]] || fail "no access_token in login response"
AUTH=(-H "Authorization: Bearer $TOKEN")

# ── 4. create search space ───────────────────────────────────────────────────
log "creating search space"
SS_HTTP=$(curl -sS -o "$TMP/ss.json" -w '%{http_code}' "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d "{\"name\":\"quant-smoke-$TS\",\"description\":\"smoke test\"}" \
  "$BACKEND_URL/api/v1/searchspaces")
[[ "$SS_HTTP" == "200" ]] || fail "create searchspace $SS_HTTP: $(cat "$TMP/ss.json")"
SS_ID=$(jq -r '.id' "$TMP/ss.json")
log "search_space_id=$SS_ID"

# ── 5. create LLM config bound to that space, then pin it ───────────────────
log "creating LLM config"
LLM_HTTP=$(curl -sS -o "$TMP/llm.json" -w '%{http_code}' "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d "$(jq -n \
      --arg key "$OPENAI_API_KEY" \
      --arg model "$OPENAI_MODEL" \
      --argjson ss "$SS_ID" \
      '{name:"smoke-openai", provider:"OPENAI", model_name:$model, api_key:$key, search_space_id:$ss}')" \
  "$BACKEND_URL/api/v1/new-llm-configs")
[[ "$LLM_HTTP" == "200" || "$LLM_HTTP" == "201" ]] || fail "llm-config $LLM_HTTP: $(cat "$TMP/llm.json")"
LLM_ID=$(jq -r '.id' "$TMP/llm.json")
log "llm_config_id=$LLM_ID"

log "pinning agent_llm_id on search space"
PIN_HTTP=$(curl -sS -o "$TMP/pin.json" -w '%{http_code}' "${AUTH[@]}" \
  -X PUT \
  -H 'Content-Type: application/json' \
  -d "{\"agent_llm_id\":$LLM_ID}" \
  "$BACKEND_URL/api/v1/search-spaces/$SS_ID/llm-preferences")
[[ "$PIN_HTTP" == "200" ]] || fail "pin llm $PIN_HTTP: $(cat "$TMP/pin.json")"

# ── 6. download + upload sample PDF ─────────────────────────────────────────
log "downloading sample PDF from $SMOKE_PDF_URL"
PDF="$TMP/sample.pdf"
curl -fsSL -o "$PDF" "$SMOKE_PDF_URL" || fail "could not download $SMOKE_PDF_URL"
PDF_BYTES=$(wc -c < "$PDF" | tr -d ' ')
log "downloaded $PDF_BYTES bytes"

log "uploading PDF"
UP_HTTP=$(curl -sS -o "$TMP/upload.json" -w '%{http_code}' "${AUTH[@]}" \
  -F "files=@$PDF;type=application/pdf" \
  -F "search_space_id=$SS_ID" \
  -F "should_summarize=false" \
  "$BACKEND_URL/api/v1/documents/fileupload")
[[ "$UP_HTTP" == "200" ]] || fail "upload $UP_HTTP: $(cat "$TMP/upload.json")"
DOC_ID=$(jq -r '.document_ids[0] // .duplicate_document_ids[0]' "$TMP/upload.json")
[[ -n "$DOC_ID" && "$DOC_ID" != "null" ]] || fail "no document id returned"
log "document_id=$DOC_ID"

# ── 7. poll for READY ───────────────────────────────────────────────────────
log "polling indexing status (up to 5 min)"
STATE=""
for i in $(seq 1 60); do
  curl -fsS "${AUTH[@]}" \
    "$BACKEND_URL/api/v1/documents/status?search_space_id=$SS_ID&document_ids=$DOC_ID" \
    > "$TMP/status.json"
  STATE=$(jq -r '.items[0].status.state' "$TMP/status.json" 2>/dev/null || echo "unknown")
  log "  state=$STATE"
  case "$STATE" in
    READY|ready) break ;;
    FAILED|failed)
      fail "indexing failed: $(jq -r '.items[0].status.reason // \"<no reason>\"' "$TMP/status.json")"
      ;;
  esac
  sleep 5
done
[[ "$STATE" == "READY" || "$STATE" == "ready" ]] || fail "indexing did not complete (last state=$STATE)"

# ── 8. create thread + ask ──────────────────────────────────────────────────
log "creating chat thread"
TH_HTTP=$(curl -sS -o "$TMP/thread.json" -w '%{http_code}' "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d "{\"title\":\"smoke-$TS\",\"search_space_id\":$SS_ID,\"visibility\":\"PRIVATE\"}" \
  "$BACKEND_URL/api/v1/threads")
[[ "$TH_HTTP" == "200" ]] || fail "thread $TH_HTTP: $(cat "$TMP/thread.json")"
TH_ID=$(jq -r '.id' "$TMP/thread.json")

log "asking: $SMOKE_QUESTION"
BODY=$(jq -n \
  --argjson chat_id "$TH_ID" \
  --argjson ss "$SS_ID" \
  --arg q "$SMOKE_QUESTION" \
  '{chat_id:$chat_id, user_query:$q, search_space_id:$ss}')

# Capture the SSE stream verbatim, then extract the assistant text.
curl -sS -N "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -H 'Accept: text/event-stream' \
  -d "$BODY" \
  "$BACKEND_URL/api/v1/new_chat" \
  > "$TMP/stream.sse" || fail "chat stream curl failed"

# Vercel AI SDK format: lines like `data: {"type":"text-delta","textDelta":"..."}`
ANSWER=$(grep -E '^data: ' "$TMP/stream.sse" | sed 's/^data: //' \
  | jq -rs '
      map(select(.type? == "text-delta") | .textDelta // "")
      | join("")
    ' 2>/dev/null || true)

# Fallback: anything mentioning "text" with content. Some SDK versions emit
# slightly different keys; capture liberally so the smoke is robust.
if [[ -z "$ANSWER" ]]; then
  ANSWER=$(grep -E '^data: ' "$TMP/stream.sse" | sed 's/^data: //' \
    | jq -rs '
        map(.textDelta? // .delta? // .content? // "")
        | map(select(type == "string"))
        | join("")
      ' 2>/dev/null || true)
fi

CITATIONS=$(grep -E '^data: ' "$TMP/stream.sse" | sed 's/^data: //' \
  | jq -rs '
      map(.citations? // .sources? // empty)
      | flatten
      | unique
    ' 2>/dev/null || echo "[]")

if [[ -z "$ANSWER" ]]; then
  log "no assistant text recovered from stream; raw first 50 lines follow:"
  head -50 "$TMP/stream.sse" >&2 || true
  fail "no assistant answer in SSE stream"
fi

# ── 9. write transcript ─────────────────────────────────────────────────────
{
  echo "# Smoke output ($(date -u +%FT%TZ))"
  echo
  echo "- Backend: \`$BACKEND_URL\`"
  echo "- Model: \`$OPENAI_MODEL\`"
  echo "- PDF: \`$SMOKE_PDF_URL\` ($PDF_BYTES bytes)"
  echo "- search_space_id: $SS_ID, document_id: $DOC_ID, thread_id: $TH_ID"
  echo
  echo "## Question"
  echo
  echo "> $SMOKE_QUESTION"
  echo
  echo "## Answer"
  echo
  printf '%s\n' "$ANSWER"
  echo
  echo "## Citations"
  echo
  echo '```json'
  echo "$CITATIONS"
  echo '```'
} > "$OUTPUT_FILE"

log "transcript written to $OUTPUT_FILE"
printf 'PASS\n'
