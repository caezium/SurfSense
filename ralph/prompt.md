# MISSION — SurfSense as a quant 研报 platform

This loop forks SurfSense (the existing open-source NotebookLM-alt knowledge platform) and customizes it into a quant research RAG beta. The hypothesis: SurfSense's mature connector + workspace model gets us to a usable beta faster than building from scratch.

End-state for "beta":
- A China A-share quant researcher can upload 研报 PDFs, query in Chinese, and get answers grounded in cited sources.
- Tables, figures, and equations extracted from PDFs are surfaced in answers.
- The connector surface is **pruned** to: file upload, WeChat 公众号 article scraper, optionally Notion. All other connectors are hidden or disabled in the UI.
- In-app thumbs-up/down + comment feedback on every answer, persisted.
- Runs in SurfSense's "lite" Docker stack (no heavy local ML) using API-based parsing (Docling cloud / Mathpix / LlamaCloud).

# CONTEXT FILES

Local issue files from `issues/` are provided at start of context. Parse them. Work AFK issues only. Skip HITL.

You've been passed the last few commits. Read them.

If all AFK tasks are complete, output `<promise>NO MORE TASKS</promise>`.

# TASK SELECTION

Priorities:

1. Get SurfSense running locally on the `lite-docker` branch with a real document indexed and queryable. Until this works, nothing else matters.
2. Critical bugfixes blocking that.
3. Tracer bullets for the customization: pruning connectors, adding WeChat ingest, adding feedback widget, Chinese-text quality fixes.
4. Polish, quick wins.
5. Refactors.

# EXPLORATION

SurfSense is a real codebase. Before adding features, read:

- `surfsense_backend/main.py`
- `surfsense_backend/Dockerfile.lite`
- `docker/docker-compose.lite.yml`
- The frontend chat page in `surfsense_web/app/`
- Whichever router handles document ingest
- Whichever connector defines the `add file` flow

Don't invent abstractions that already exist. SurfSense uses LiteLLM, LangGraph, DeepAgents — work WITH them, not around them.

# IMPLEMENTATION

For each feature task, follow TDD where realistic. For the connector pruning task, a UI-only change can be verified by `pnpm build` + a screenshot under `docs/screenshots/`.

When something fails because SurfSense's design doesn't fit the quant-researcher use case, **stop and write a `docs/fit-gaps/NNNN-<gap>.md`** describing the gap, options, and a recommendation. Then pick an option and proceed.

# FEEDBACK LOOPS

Before committing:

- `cd surfsense_backend && uv run pytest` (or whatever test command this branch uses)
- `cd surfsense_web && pnpm build` to catch type and build errors
- `docker compose -f docker/docker-compose.lite.yml up -d` + a curl smoke against the API

# COMMIT

Commit message must include:

1. Key decisions (and rejected alternatives)
2. Files changed
3. Blockers / next-iteration notes

Use a branch prefix `quant/` for changes so they're separable from upstream SurfSense work, e.g. `quant/prune-connectors`.

# THE ISSUE

If task complete, move to `issues/done/`. If partial, append a "## Progress YYYY-MM-DD" section with what's done, what's left, what's blocked.

# FINAL RULES

ONLY ONE TASK PER ITERATION.

Never push to `origin`. Never modify `.git/config` or remotes.

Document any architectural divergence from upstream SurfSense in `docs/quant-fork-notes.md` so the human can later decide whether to upstream the change or keep it forked.
