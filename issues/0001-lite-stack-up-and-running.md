# Get SurfSense lite Docker stack running locally with one indexed doc

Type: AFK

## What

End-to-end: clone-state → `docker compose -f docker/docker-compose.lite.yml up` → log in → upload a PDF → ask a question → get an answer.

## Acceptance

- `docs/quant-fork-notes.md` exists with the exact reproducible commands.
- A new file `scripts/quant-smoke.sh` runs the whole flow non-interactively (curl-based) and prints PASS/FAIL.
- Captured Q + A + citations in `docs/smoke-output.md`.
- Any environment variables or API keys required are listed in `docs/quant-fork-notes.md` (NEVER commit actual keys — use `.env.local.example` instead).
- If the lite stack is broken on this branch, the FIRST priority is fixing it. File a sub-issue for each fix needed.

## Notes

- Use the test PDF the smoke script picks (or download a sample Chinese A-share factor research report from a public URL — log the URL).
- Hosted LiteLLM endpoint or an OpenAI key is acceptable for the smoke test. Don't try to run local Llama models — this is the LITE stack.

## Progress 2026-05-24

Partially complete. Deliverables written, infra-layer of the lite stack verified
running locally; full end-to-end smoke not captured because the loop env has no
LLM provider key.

Done:
- `docs/quant-fork-notes.md` with exact reproducible commands, required env
  vars, and a "divergence from upstream" table.
- `docker/.env.local.example` — redacted env template for the smoke run.
- `scripts/quant-smoke.sh` — curl+jq end-to-end smoke (register → login →
  LLM config → search space → upload → poll READY → thread → SSE chat →
  PASS/FAIL). `bash -n` clean.
- Verified `docker compose -f docker/docker-compose.yml -f docker/docker-compose.lite.yml ... config` parses, and the infra layer (db, redis, searxng) reaches healthy.
- `docs/smoke-output.md` — placeholder that explains why the live transcript
  is missing and how to fill it.
- `docs/fit-gaps/0001-no-api-key-in-loop-env.md` — captures the gap and the
  options considered.

Left / blocked:
- Live end-to-end run with a real `OPENAI_API_KEY` (or equivalent). The smoke
  script will overwrite `docs/smoke-output.md` on first successful run.
- Consider a torch-free local embedding option so the lite stack is fully
  self-contained — separate issue suggested.
