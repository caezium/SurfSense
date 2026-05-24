# Smoke output (pending API key)

The `scripts/quant-smoke.sh` script is written and syntactically validated,
and the lite Docker compose has been verified to parse and bring up its
infra layer (db, redis, searxng — all `healthy`) on this machine.

**A full end-to-end smoke run has not yet been recorded** because the loop
agent's environment did not have `OPENAI_API_KEY` (or an equivalent LiteLLM
provider key) available. The smoke script exits early with a clear error
in that case.

## What was verified on `quant/ralph-loop`

- `docker compose -f docker/docker-compose.yml -f docker/docker-compose.lite.yml --env-file docker/.env config` → OK
- `docker compose ... up -d db redis searxng` → all three containers reach
  `(healthy)` within ~30 seconds.
- `scripts/quant-smoke.sh` passes `bash -n` syntax check.

## What still needs a human pass

Run, with the key set in the host env:

```bash
export OPENAI_API_KEY=sk-...
docker compose -f docker/docker-compose.yml -f docker/docker-compose.lite.yml \
  --env-file docker/.env up -d --build
./scripts/quant-smoke.sh
```

The script will overwrite this file with the captured Q + A + citations from
the live run, and exit with code 0 on PASS. See
`docs/fit-gaps/0001-no-api-key-in-loop-env.md` for the full context.
