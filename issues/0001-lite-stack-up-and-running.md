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
