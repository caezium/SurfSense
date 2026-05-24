# Fit-gap 0001 — ralph loop env has no LLM provider key

## Gap

Issue `0001-lite-stack-up-and-running.md` requires capturing a real
question + answer + citations in `docs/smoke-output.md`. The smoke script
runs end-to-end against the lite Docker stack and needs at least one
LLM/embedding provider key (e.g. `OPENAI_API_KEY`).

The loop agent's environment on this iteration had **no** provider keys
exported. The lite image's bundled embedding default
(`sentence-transformers/all-MiniLM-L6-v2`) is also unsuitable because the
lite image deliberately strips torch.

## Options considered

1. **Mock the LLM and embeddings.** Rejected — the acceptance criteria
   specifically ask for a real Q+A+citations transcript. A mocked run would
   not exercise the agent retriever or citation path.
2. **Skip the smoke and write only the script + notes.** Partially accepted
   — script and notes are in, infra-layer up was verified, but the
   `docs/smoke-output.md` file is left as a placeholder pointing here.
3. **Switch the lite image to use a local embedding model that doesn't need
   torch (e.g. ONNX-runtime MiniLM).** Out of scope for this iteration; a
   non-trivial design change to chonkie's AutoEmbeddings call. Worth
   considering as its own issue.

## Recommendation

Pick option 2 for this iteration. Next iteration of the loop (or a human)
should rerun `./scripts/quant-smoke.sh` with `OPENAI_API_KEY` set and
commit the resulting `docs/smoke-output.md` overwrite. The script writes
the transcript itself, so no further code is needed.

If the lite stack should be fully self-contained without any external LLM,
file a separate issue to swap in a torch-free embedding backend.
