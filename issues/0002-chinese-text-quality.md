# Chinese-text ingest + retrieval quality pass

Type: AFK

## What

After 0001 is green, evaluate ingest + retrieval quality on a real Chinese 研报 PDF and fix the most damaging issues.

## Approach

1. Pick ONE Chinese 研报 PDF. Ingest it.
2. Inspect the resulting chunks in the DB. Check:
   - CJK characters preserved (no mojibake).
   - Chunks aren't split mid-sentence at CJK word boundaries.
   - PDF tables aren't smashed into single-line garbage strings.
3. Ask 5 representative Chinese questions covering: factor definition, equation, table lookup, conclusion, methodology.
4. Score each answer 1-5 on (a) groundedness (b) citation accuracy (c) completeness.
5. Identify the SINGLE biggest quality issue. Fix it.

## Acceptance

- `docs/quality-eval-001.md` with the 5 questions, scores, and the issue identified.
- A code change that addresses ONE root cause (chunking strategy, embedding model choice, or Chinese tokenization).
- Re-run the same 5 questions, document the delta in `docs/quality-eval-001.md`.

## Out of scope

- Solving every quality issue. Pick the worst one. The next iteration's issue (`0006-...`) can pick the next-worst.
- Fine-tuning models. Stay with off-the-shelf.
