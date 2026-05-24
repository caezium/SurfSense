# Quant-beta connector gate — verification note

> Honest disclosure: a live UI screenshot was **not** captured in this iteration.
> The loop env has no working backend (issue 0001 is still blocked on a missing
> LLM provider key), so a real dev-server screenshot grounded in the running app
> wasn't feasible. The behaviour was instead verified by reading the changed
> code paths and running `pnpm build`.

## What the user will see with `NEXT_PUBLIC_QUANT_BETA=true`

Connector dialog (`ConnectorIndicator`) → **All Connectors** tab:

- "File Storage Integrations" section: **hidden entirely** (no allowlisted entry).
- "More Integrations" section: shows **only the Notion card**.
  WeChat will appear here once issue 0004 lands a `WECHAT_CONNECTOR` entry in
  `connector-constants.ts` — the enum is already in place
  (`EnumConnectorName.WECHAT_CONNECTOR`) and the allowlist already includes it.

File-upload UI (`document-upload-popup.tsx`) is a **separate dialog** outside
the connector popup, so it is unaffected by the flag and remains available.

The **Active Connectors** tab is intentionally **not** gated — if a user
already connected (e.g.) GitHub before the flag was flipped on, those existing
sources stay visible/manageable. The gate only hides the *catalog* of new
connectors a user can add.

## What the user will see with `NEXT_PUBLIC_QUANT_BETA=false` (or unset)

Identical to upstream SurfSense — every connector remains visible. The
filter is a no-op when the flag is off.

## Allowlist source of truth

`surfsense_web/lib/features.ts`:

```ts
export const QUANT_BETA_ALLOWED_CONNECTORS: ReadonlySet<string> = new Set([
  EnumConnectorName.NOTION_CONNECTOR,
  EnumConnectorName.WECHAT_CONNECTOR,
]);
```

## Build verification

```
$ pnpm build
✓ Compiled successfully in 11.8s
✓ Generating static pages using 13 workers (61/61) in 610.1ms
```

`tsc --noEmit` was also run. The pre-existing baseline shows ~25 type errors
in unrelated files (markdown-viewer, model-selector, LocaleContext, etc.);
**no new errors were introduced** in any of the four files touched here
(`lib/env-config.ts`, `lib/features.ts`, `contracts/enums/connector.ts`,
`components/assistant-ui/connector-popup/tabs/all-connectors-tab.tsx`).

## How to capture a real screenshot (for the next human iteration)

1. `cd surfsense_web && NEXT_PUBLIC_QUANT_BETA=true pnpm dev`
2. Bring up the lite stack (see `docs/quant-fork-notes.md`).
3. Log in, open the connector popup from the sidebar.
4. Save the screenshot here as `quant-beta-connectors-on.png`.
5. Restart with the flag unset to capture `quant-beta-connectors-off.png`.
