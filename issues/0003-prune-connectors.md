# Prune connector surface to quant-relevant only

Type: AFK

## What

SurfSense ships 27+ connectors (Slack, Notion, GitHub, Linear, ...). For the quant researcher beta, hide everything except: File Upload, WeChat (placeholder, real impl in 0004), and Notion (research notes).

This is UI-only at first — don't delete connector code, just gate the visibility behind an env flag `QUANT_BETA=true`.

## Acceptance

- `QUANT_BETA=true` in env hides all connectors except the three listed above from the connector list page and the source-add modal.
- A small `surfsense_web/app/lib/features.ts` (or equivalent) holds the allowlist.
- Build passes. The hidden connectors are NOT removed from the backend — researcher can re-enable them later by flipping the flag.

## Out of scope

- Deleting connector source code.
- Adding a feature flag UI (`QUANT_BETA` is env-only for now).
