# RAG evaluation

Use the development split for iteration. The corpus and golden queries are synthetic. Deterministic evaluation checks the harness and its reporting. Use a disposable PostgreSQL database with pgvector and an environment-provided Gemini key for live development evaluation. It meters upstream requests, and the legacy live evaluator reuses a dedicated evaluation tenant and refreshes that tenant's corpus.

## Compare configurations

```sh
uv run python -m evals.compare --top-k 3 5 --output evals/results/comparison.json
```

This runs both configurations on the same development dataset and writes a side-by-side JSON report with retrieval metrics, latency, reported cost and counts of failed questions. Pass `--mode live` explicitly for live comparison. Use `--reports first.json second.json` to compare existing reports. Dataset hash, corpus version, mode and question IDs must match. Cost stays a decimal string and is absent when the runner has no price result. An individual evaluation may use additional documented knobs in `python -m evals.evaluate_rag --help`.

## Human review

```sh
uv run python -m evals.review export --report evals/results/comparison-k3.json --output evals/results/review-sheet.json
uv run python -m evals.review import --report evals/results/comparison-k3.json --sheet evals/results/review-sheet.json --output evals/results/reviewed.json
```

Fill in the exported file's `reviewer` and `reviewed_on` as an ISO date. For each question, record `correctness` as `correct`, `partial`, `incorrect` or `not_applicable`. Record `citation_support` as `supported`, `mixed`, `unsupported` or `not_applicable`. Leave either field null if it was skipped and add a short optional note. Import validates the schema, question IDs and original report hash. It records reviewer, date and labels without copying the review context into the imported artifact. Structural citation validity checks whether cited references exist in the retrieved set. Citation support asks whether the source text actually backs the claim. Correctness compares the answer with the reference. These outcomes remain distinct.

Supply `--labels evals/results/reviewed.json` when comparing existing reports. The resulting summary counts each label and keeps human and judge results separate.

## Optional model judge

`uv run python -m evals.judge --report evals/results/comparison-k3.json --output evals/results/judged.json` explicitly sends review items to the named Gemini model using an environment-provided key. It records the model, prompt, date and validated labels. Use only approved evaluation material. Model judgments can be mistaken, correlated with the generation model, or sensitive to prompt wording. They supplement human review and are disabled unless this command is invoked.

## Frozen test results

Pending. The configuration has yet to be frozen and the live test split has not been run. Finalize the dataset hash, corpus version, commit, model, retrieval parameters and prompt configuration using development results. Record those in the frozen run manifest before a single test-split run. Preserve its results and refrain from tuning against them. The runner currently rejects live test evaluations until that release decision.

## Integration and retrieval performance

Run `uv run python -m evals.live_smoke` with `DATABASE_URL`, `REDIS_URL` and `GEMINI_API_KEY` exported explicitly. The smoke uses temporary tenant data rolled back on exit. Answered and no-context paths use live Gemini. Blocked generation, timeouts and errors use controlled stubs. The budget rejection uses the real reservation service. The manual GitHub Actions smoke uses a disposable database. This checkout has yet to complete a live run.

See [the benchmark report](../docs/VECTOR-BENCHMARK.md) for the pgvector setup and measured results. Generated evaluation artifacts remain in `evals/results/`.
