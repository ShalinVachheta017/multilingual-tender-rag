# PageProof 2.0 - What We Do Next

Last verified: 7 November 2026  
Current branch: `main` (the only branch; the old line is kept as tags `v1-before-refactor` and `archive/cleanup-qdrant-only`)

## Update 2026-12-07: everything runs through FastAPI (read this first)

- **One server, one web app.** `uvicorn src.api.main:app` serves the REST API and the web app at `/app/` (HTML, CSS, JS in `ui/web/`, no build step). Streamlit is removed.
- **Web app:** drag-and-drop upload (PDF, Word, Excel, GAEB X83) with progress and OCR for scans, a choice of where to search (tender library, my documents, both), streamed answers, source "index cards" with file, page and passage, an "open the page" button, and a speed and cache panel. Open it with `http://localhost:8000/app/#key=<RAGBOT_API_KEY>`.
- **Uploads** go to their own collection (`pageproof_uploads_bge-m3`) with their own keyword index, one worker thread, validation of type, header and size, and the answer cache is cleared on every change.
- **Caching:** an answer cache (LRU, 1 hour) whose key contains the question, the searched collections and their versions, the model, the prompt version and the retrieval settings, so an upload, a model switch or a changed setting never serves a stale answer. Ollama's own prompt cache is kept warm with `keep_alive` and one fixed `num_ctx` for every call (a different `num_ctx` makes Ollama reload the model); `evaluation/measure_prompt_cache.py` measures it.
- **Speed and load:** models load at server start (`/health` shows `models_loaded`); answers stream; at most `RAGBOT_MAX_CONCURRENT_ANSWERS` (2) run at once and the others queue, then get 503 "busy" after `RAGBOT_QUEUE_TIMEOUT_S`; `/api/v1/info` shows p50/p95 per stage, cache hit rate and the queue. `evaluation/load_test.py` measures p50/p95/p99 for 1, 2, 4, 8 users.
- **Robustness:** `evaluation/run_robustness.py` asks every question in 7 forms (lowercase, umlauts spelled out, typos, filler, uppercase, very long); the prompt tells the model that passage text is data, not instructions; the file endpoint cannot leave its folder; 39 unit tests.

Still to do in production terms: a Dockerfile and compose service for the API, HTTPS and a reverse proxy, per-user access to tenders, a Prometheus `/metrics` endpoint, and moving the reranker and the LLM to their own services if more than a handful of users must be served at once.

## Status at the end of 2026-12-06 (newest; read this first)

Built (not committed yet; see `git status`): pool fix, shared `answer()` with refusal gate, `run_eval.py --pipeline/--rerank/--dual-query/--pool/--tag`, `run_answers.py`, `make_results.py`, `check_regression.py`, Word/Excel/GAEB readers plus `copy_collection.py`, `RAGBOT_BM25_NGRAM`, API key/rate-limit/`/health` fixes, CI workflow, new README, old v1 evaluation archived to `docs/archive/`. 21 unit tests pass; ruff clean.

Smoke test (6 Dec, real API and UI on `tender_bge-m3_v1`): `/health` reports the collection and 32,370 points; a wrong key gives 401; `/search` works; a German question answered correctly ("Bindefrist endet am 03.06.2023"); a nonsense question was refused; the UI answers with sources. Found and fixed: the UI answered any question containing a tender id with the metadata row, so the id route was removed (the pipeline now filters to that tender and adds its facts to the prompt). Open: the English version of the same question got a vague answer without a citation (small model; test a prompt in the question's language and the larger models in `run_answers.py`); the first answer after start takes about 45 s (model loading).

Waiting on the user: verify the dev questions (`verify_questions.py --split dev`). All numbers stay provisional until then.

After verification, run in this order (each writes a result file; then `python evaluation/make_results.py`):
1. `run_eval.py --split dev` (hybrid baseline), then `--pipeline --rerank off --dual-query off --tag base`, then one change at a time: `--rerank on`, `--dual-query on`, `--pool 25/50`.
2. `compare_embedders.py --prefix tender --version _v1 --dataset evaluation/datasets/g_de_en_48.json --split dev`.
3. Compound words: `$env:RAGBOT_BM25_NGRAM=5; python scripts/deployment/build_bm25_index.py`, then re-run the best pipeline setting with the same variable set.
4. `run_answers.py --split dev` for qwen2.5:1.5b and gemma3:4b (`--model`); calibrate `RAGBOT_MIN_RERANK_SCORE` on the unanswerable questions.
5. Formats: `$env:RAGBOT_QDRANT_COLLECTION="tender_bge-m3_v2"` and repeat the best setting; compare with `_v1`.
6. Test split once, at the end. Then Video B from `docs/results_numbers.json`, tag `v2.0`, rename the repo (ask before pushing).

## Plan 2026-12-06

State checked on 6 Dec: GitHub history is clean (0 co-author lines, old lines kept as tags); local `main` is 1 docs commit ahead; unit tests 11/11 pass; 0 of 48 questions verified; Qdrant and Ollama were not running; venv is `.venv312`.

Problems found in review (all still open):
1. `evaluation/run_eval.py` calls `search_hybrid` directly, so reranker, dual-query and the final cut are never measured. Make it call `retrieve_candidates` with flags.
2. Candidate pool equals the final count: `retrieve_candidates` uses `limit or cfg.top_k` (16; the API passes 5), so `topk_candidate=100` is never used and the reranker sees too few candidates.
3. Dual-query translates English questions with the 1.5B model: untested cost and quality.
4. API key default `dev-key-12345`, rate limit keyed by API key, `/health` always healthy.
5. Stale: `evaluation/EVALUATION_REPORT.md` (v1 numbers), the 516-line README, empty `evaluation/metrics/` and `reports/`, no CI, untracked `.dashboard/` and `.smapleproject.md`.
6. Only PDFs are chunked (`prepare_chunks.py` reads `*.pdf`). Not indexed: 164 .docx, 109 GAEB files (.x83/.d83/.p83/.d81, the bills of quantities, in 73 of 105 tenders), 16 .xlsx/.xlsm, 7 .rtf, 1 .7z not extracted. Check whether the 5.4 GB `data/` or old commits ever reached GitHub (`.git` is 3.8 GB) before sharing the link.

Four tasks (about 6 to 8 working days, plus 2 to 3 for the reliability pack and videos; at 6 h/week this is about 8 weeks, so cut scope if time is short):
- **Task 1, trustworthy ruler:** start Qdrant and Ollama; verify the 32 dev questions (drop or fix q11, q12, q15, q22, q24); `run_eval.py` uses the real pipeline; fix the pool bug; slice reports (language, OCR vs native, exact-ID vs semantic); save the baseline.
- **Task 2, retrieval experiments, one change at a time:** embedder comparison, reranker on/off, pool 25/50/100, dual-query on/off, chunk context header. Keep one results table. Open the 16 test questions once, at the end.
- **Task 3, honest answers (reliability pack):** one shared pipeline and prompt for API and UI; compare qwen2.5:1.5b, granite4.1:3b, gemma3:4b on about 20 dev questions; abstention test (false-refusal rate); citation check (cited file and page contain the answer); failure-stage log (source/OCR, retrieval, ranking, context, generation); every result file stores config, collection, model versions and git commit; latency p50/p95 per stage; fix API key and `/health`.
- **Task 4, package:** README of 150 to 200 lines; `docs/RESULTS.md` (results table with n and split, 3 worked examples including one refusal, 2 failures with cause, known limits, a findings table); small CI gate (unit tests plus a 10-question retrieval check); archive the old EVALUATION_REPORT; tag `v2.0`; rename the remote. Ask before pushing.

Stretch, after 2.0: index `.docx` and `.xlsx` (small), then GAEB `.x83` (XML) and `.d83`; highlight the cited passage in the UI; Langfuse or Phoenix trace; small LLM-as-judge.

Impact evidence to publish (measured only): before/after table; findings table (what was wrong, how it was found, size of the effect, fix, result); coverage (share of verified questions whose evidence is in an indexed format); time to answer (stopwatch by hand vs system on about 10 questions); cost (0 EUR API, runs offline).

Weaknesses and how each is fixed (fix and measure; do not just list them):

| Weakness | Fix | Measured by |
|---|---|---|
| BM25 does not split German compounds (Baustelleneinrichtung vs Baustelle) | Option `RAGBOT_BM25_NGRAM=5`: long words also indexed as character 5-grams; then try a decompounder library (verify the package first) and a German stemmer | exact-ID and single-fact slices + 6 to 8 hand-written compound-word questions |
| Small evaluation set (48) | Add 10 to 12 hand-written questions from real failures; report a bootstrap confidence interval; test split stays sealed | interval width |
| One person verifies the questions | A second person checks 10 questions | agreement rate |
| Only PDFs indexed | Read .docx, .xlsx and GAEB .x83 too (collection `_v2`) | coverage and recall, `_v1` vs `_v2` |
| Noisy OCR on scans and site plans | OCR engine comparison; skip pages whose OCR text is mostly noise | `scanned_page` slice |
| Small local answer models | Compare qwen2.5:1.5b, granite4.1:3b, gemma3:4b; tune the one prompt; larger context budget | `run_answers.py`: correct, cited, refused when it should |
| Prompt sees only about 2 chunks (`MAX_CONTEXT_CHARS` 3000) | Configurable context budget plus larger Ollama context window | failure stage "context" |
| UI never answered from search hits (threshold 0.35 on an RRF score of about 0.03) and had its own prompt | One shared `answer()` in `src/core/qa.py` for API and UI; refusal decided on the reranker score | abstention test |
| Prototype security | No default API key; rate limit per client; `/health` checks Qdrant | API tests |

Videos (made only after real numbers exist; numbers come from a generated sheet, never typed by hand): Video A, 30 s, plain language for everyone; Video B, 60 to 90 s, technical. Do not claim formats that are not indexed.

## Update 2026-11-11 (the sections below were written on 7 November)

Done since then, all committed on `main`:

- Environment: Python 3.12 in `.venv312` (Smart App Control blocked unsigned binaries in the 3.14 environment).
- Qdrant server and client are both 1.20; search uses `query_points`.
- Embedder is configurable. Default is `BAAI/bge-m3`; Jina v3 works through `RAGBOT_EMBED_*` variables (needs `sentence-transformers<5` and `einops`).
- Corpus from zero: `data/extract_v1/<tender_id>/...` (105 tenders, 1,692 PDFs, 12,824 pages, 7.7% need OCR). Unzip refuses `../` paths and no longer lets tenders overwrite each other.
- Tender metadata is now attached to every chunk (the `DTAD-ID` column was never matched before).
- Mini corpus (5 tenders, 946 chunks) in collection `mini_bge-m3`; 10 draft questions in `evaluation/datasets/mini_questions.json`; `python evaluation/run_eval.py` (it replaced run_mini_eval.py) gives the first retrieval numbers (BGE-M3 hybrid, no reranker: tender recall@5 1.00, page-level recall@5 0.80, page-level recall@1 0.00).

Still open from the lists below: API key default, candidate pool equals final count, UI and API still have separate prompts, `data/extract` (old flat corpus) can be deleted, chunk size (chunks are about 1,400 characters, not 1,000: the overlap is added on top), noisy OCR of site plans.

State at the end of 2026-11-11 (work paused here, everything committed, nothing pushed):

- Full corpus prepared once: `data/chunks/chunks_s1000_o400.jsonl` (1,692 PDFs, 32,370 chunks, 983 OCR pages, 560 s with 12 workers).
- Three full collections, 32,370 points each, same ids, keyword files built: `tender_bge-m3_v1`, `tender_qwen3-0.6b_v1`, `tender_jina-v3_v1`.
- 48-question set (24 base questions, German + English, 32 dev / 16 test): `evaluation/datasets/g_de_en_48.json`. NOT VERIFIED yet. Model-written questions are of mixed quality; some are flagged with `review_hint`.
- Bugs found and fixed today: tender metadata never attached, identical files in different tenders overwrote each other (1,537 chunks), tender-id queries leaking other tenders, emoji crashing redirected runs, CUDA out-of-memory stopping long builds (now resumable and retried).

## To do next (written at the end of 2026-11-11, start here)

0. **Finish the GitHub clean-up (blocked by the safety check, needs the user's own terminal).** The Claude co-author lines were removed from all 36 commit messages locally (file contents identical, backup in `D:\Projects\ragbot-before-rewrite.bundle`). GitHub still has the old history. Run in the project folder:
   `git push --force-with-lease=main:4d7adfbfea558306c82e072c682940b42d4468be origin main` and then `git push --force origin v1-before-refactor archive/cleanup-qdrant-only`. After that, delete other clones and clone again. Do not add attribution lines to future commits.
1. **Verify the dev questions** (16 pairs, about 20 to 30 minutes): `python evaluation/verify_questions.py --dataset evaluation/datasets/g_de_en_48.json --split dev`. Drop (`d`) or correct (`c`) the flagged model-written ones: q11, q12, q15, q22, q24. Verify the 8 test pairs last and do not tune on them.
2. **Phase C, first experiment** (three embedders, German and English reported separately): `python evaluation/compare_embedders.py --prefix tender --version _v1 --dataset evaluation/datasets/g_de_en_48.json --split dev`. Then the one-change-at-a-time list: keyword vs vector vs hybrid, reranker, candidate pool 25/50/100, chunk size, translation on/off, metadata filter, noisy-OCR filter, OCR engines.
3. **Smoke-test what was not re-run since the refactor:** the API (`/search`, `/chat`) and the Streamlit app against `tender_bge-m3_v1`; make them use one shared pipeline and prompt.
4. **Rewrite the README** after Phase C, in one sitting (about 150 to 200 lines, English with a one-line German summary):
   1. title and one sentence (private, local, German and English);
   2. the problem in three lines;
   3. a screenshot or short GIF of one German and one English question with answer, file and page;
   4. one offline/online diagram (the SVGs are in `docs/img/`);
   5. a results table with only measured numbers (recall by embedder and language, with the number of questions), or "in progress";
   6. what is different (private, bilingual, OCR on scans, fixed evaluation set, bugs found and fixed);
   7. quick start in the real run order (Python 3.12, `docker compose up -d`, ingest, prepare_chunks, build_collections, app);
   8. short project tree; roadmap as a link to this file; troubleshooting that is real (Qdrant version match, Smart App Control blocking packages, Tesseract `deu`, CUDA out of memory);
   9. author, licence, link to WORK_LOG.md.
   Cut: the repeated overview sections, outdated status and metrics, long emoji feature lists, resume summary, acknowledgments.
5. **Smaller items:** reword the two job-market rows in `docs/TENDER_RAG_REFERENCE.md` that mention "Anthropic" and "Claude Code" if wanted; the local `.git` is 3.8 GB because early commits hold large files (clean the history before sharing the link widely); rename the remote from `ragbot-core` to the new repo name; GPU OCR comparison; the Advanced RAG 2.0 backlog below (faster answers, layered caching, retrieval, answers, reliability).

Earlier list, kept for reference:

Next (in this order):

1. Verify the dev questions: `python evaluation/verify_questions.py --dataset evaluation/datasets/g_de_en_48.json --split dev`.
2. Phase C, first experiment: `python evaluation/compare_embedders.py --prefix tender --version _v1 --dataset evaluation/datasets/g_de_en_48.json --split dev` (add `--verified-only` support when scoring; the flag exists in run_eval.py).
3. Then the experiment list: keyword vs vector vs hybrid, reranker, candidate pool, chunk size, translation, OCR engines, filters.
4. Before pushing to GitHub: merge `origin/main` (4 README commits from 9 Nov), ask first.

## Advanced RAG 2.0 backlog (decided 2026-11-11)

The "about 30%" in the status refers to the Gate 0 to 5 checklist below only. The advanced version is bigger. Order: measure first, then change one thing at a time, always on the same questions.

**A. Faster answers (measure each stage before touching anything)**
- Time every stage per question: query embedding, keyword search, vector search, reranker, prompt build, first token, full answer. Report p50 and p95, cold and warm.
- Filter before searching (region, category, tender id): fewer candidates means less vector and reranker work.
- Rerank a bounded pool (for example 50) in GPU batches; keep the Ollama model loaded (`keep_alive`); stream the answer; run retrieval and translation at the same time.
- Smaller or quantized answer model if the 48-question score allows it.
- ANN tuning and vector quantization only if the corpus grows far beyond 32k chunks (it is tiny for Qdrant today).

**B. Caching, in layers (Gate 4 has the safety rules)**
1. Query-embedding cache (exists, in memory) and retrieval cache keyed by query + filters + collection version + reranker version.
2. Answer cache keyed by question + evidence digest + prompt version + model digest + language.
3. Semantic cache last: a small Qdrant collection of past questions. Entry stores language, corpus version, model and prompt version, evidence digest, creation time (TTL). Separate thresholds per question type, tuned on the dev set. Report hit rate AND wrong-hit rate (a vendor's "95% accuracy" is only the share of correct hits, not how often the cache is used).
   - Never cache: tender ids, dates and deadlines, amounts, counts, filtered or access-controlled requests.
   - German and English: a multilingual embedder puts a German question close to its English twin. Cache the retrieved evidence across languages, but generate the answer per language; do not serve a German answer to an English question.
   - Invalidate by corpus version, so a re-indexed tender never serves an old answer.
   - Test with our German/English question pairs and with deliberately different questions that look alike.

**C. Better retrieval**: reranker on/off and weight, candidate pool, chunk size and heading-aware chunks, a short context header on every chunk (title + tender id), parent/child chunks, German compound-word handling for keyword search, BGE-M3 sparse and multi-vector output, learned fusion, query rewriting, DOCX/XLSX/GAEB indexing, table extraction, OCR engine comparison (Tesseract, EasyOCR, docTR), dropping noisy OCR chunks of site plans, metadata routing.

**D. Better answers**: one shared prompt for UI and API, structured answers with citations and refusal, minimum-score cutoff, grounding check (every claim appears in a retrieved chunk), prompt-injection tests, comparing qwen2.5:1.5b / granite4.1:3b / gemma3:4b, a judge (DeepEval or RAGAS) calibrated on 20 to 50 answers you label.

**E. Reliability and MLOps**: tracing (Phoenix or Langfuse), evaluation regression gate in CI, required API key, timeouts and retries, Qdrant snapshots and collection aliases, full Docker compose stack, load test at 1, 5 and 20 users, a model and corpus version register.

**F. Later**: the MultiDoc Evidence Agent (Project 2), only after the above.

Sources for the caching and latency notes: practitioner guides on semantic caching pitfalls (fixed thresholds fail across intents, stale cached answers, per-language partitioning) and a 2026 paper on freshness-aware semantic caching that also uses BGE-M3; general 2026 RAG latency guides (measure per stage, filter first, batch the reranker). The guides are partly vendor material, so every claim above is a hypothesis to test here.

Older next step (superseded): verify the 10 questions, compare BGE-M3 / Qwen3-Embedding-0.6B / Jina v3 on the mini corpus, then build the full index with the winner.

Parked for later (decided 2026-11-11):

- OCR speed and engine: Tesseract is CPU only (about 2.2 s per scanned page, 983 pages is about 36 minutes). Add `RAGBOT_OCR_ENGINE=tesseract|easyocr|doctr`, run Tesseract on 8 to 12 worker processes, and benchmark GPU OCR (EasyOCR, docTR) on about 12 sample pages (seconds per page, German umlaut errors, GPU memory). Run OCR before embedding so the GPU memory is free.
- Overlap CPU and GPU work: read and OCR the next PDFs while the GPU embeds the current ones.
- Splitting the vector database into partitions: not needed at this size (see the answer in the chat of 2026-11-11). Revisit only if the corpus grows past about 1 million chunks.

## Current conclusion

The repository is a useful local prototype, but it is **not currently working end to end** and is not ready for a quality baseline yet.

Verified state:

- Python source compilation passes.
- `pip check` passes.
- The two genuine offline unit tests pass.
- Ollama `0.40.15` is available with `qwen2.5:1.5b`.
- Streamlit starts and the metadata route can find DTAD-ID `20046891`.
- Qdrant starts, but it contains **zero collections**.
- The configured collection `tender_docs_jina-v3_d1024_fresh` does not exist.
- Authenticated API search returns HTTP 500 because the collection is missing.
- A normal RAG question crashes the Streamlit app for the same reason.
- The existing BM25 pickle has no matching dense collection and must not be treated as a valid baseline.
- The Jina embedding model is not present in the local Hugging Face cache.
- Qdrant server `1.9.2` and Python client `1.20.0` are incompatible versions.
- The full pytest suite fails during collection because live model/service work happens at import time.
- Ruff reports 14 findings, mostly in the old evaluation and test scripts.
- The answer model passed a basic grounded fact, refusal, and prompt-injection smoke test, but omitted requested citations.
- Cold answer generation took about 41 seconds; warm requests took about 0.1 to 0.15 seconds.
- The API's first authenticated search spent about 118 seconds on cold imports before failing.

Critical defects reproduced with temporary fixtures:

1. A ZIP member containing `../` can write outside the extraction directory.
2. The same internal filename from two tenders is written to one shared path, so the second tender overwrites the first.
3. The API still accepts the fallback key `dev-key-12345` when no key is configured.
4. API health routes report healthy even when retrieval cannot run.
5. The metadata route can return dirty values such as `Vergabestelle: nan`.

No application source was changed during verification. The existing uncommitted edit in `src/core/config.py` remains untouched.

## Safety rule

**Do not run ingestion or rebuild the configured collection until `data/raw` has been copied to a separate backup location and its ZIP hashes have been verified.**

Do not use `--mode fresh` against a real or baseline collection. Every experiment gets a new collection name and an explicit version.

## Gate 0 - Protect data and restore a runnable baseline

- [ ] Choose an external backup location for `data/raw` (about 1.39 GB).
- [ ] Copy all 112 tender packages to that location.
- [ ] Generate and verify SHA-256 hashes for every raw ZIP in source and backup.
- [ ] Create a clean Python 3.12 environment.
- [ ] Pin compatible Qdrant server and client versions.
- [ ] Download and pin Jina v3 at the repository's configured revision.
- [ ] Move live smoke scripts out of pytest collection or mark them as integration tests.
- [ ] Make offline `pytest` deterministic and independent of Qdrant, Ollama, and Hugging Face.
- [ ] Add real readiness checks for the Qdrant collection, BM25, embedder, reranker, and Ollama.
- [ ] Build a new isolated dense collection named `baseline_v0` from the existing `data/extract` folder.
- [ ] Build a matching versioned BM25 index from `baseline_v0`; do not reuse the old pickle.
- [ ] Confirm the API and Streamlit can answer the same five smoke-test questions without crashing.

### Gate 0 exit condition

The current L0 corpus is searchable through both API and UI, services fail clearly when a dependency is missing, offline tests pass, and no raw data or existing collection was modified.

## Gate 1 - Build the evaluation dataset

Create `G-DE`, a 48-question German/English gold set:

- 32 development questions.
- 16 sealed test questions from held-out tenders.
- Exact ID, metadata, and aggregation.
- Single-document facts.
- English questions over German evidence.
- Multi-document comparisons.
- OCR/scanned-page facts.
- Tables and quantities.
- Amendments, versions, and conflicts.
- Unanswerable traps.

Each record must contain:

```text
question
language
category
expected_answer
required_tender_ids
required_files
required_pages
answerable
expected_refusal
corpus_level
```

Measure retrieval with deterministic metrics:

- Recall@5 and Recall@10.
- MRR@10.
- nDCG@10.
- Exact-ID accuracy.
- Complete-evidence recall for questions needing multiple documents.

Do not use an LLM judge as the ground truth for retrieval.

## Gate 2 - Fix corpus integrity and retrieval

First record the L0 baseline on the current extracted corpus. Then fix one defect at a time and record its effect.

- [ ] Reject ZIP traversal, oversized archives, excessive nesting, and unsafe members.
- [ ] Extract every package under its own tender directory.
- [ ] Put `dtad_id` and source lineage in every chunk payload.
- [ ] Change the exact-ID filter from payload field `id` to `dtad_id`.
- [ ] Remove stale chunks when files change or disappear.
- [ ] Index DOCX and XLSX; evaluate GAEB separately.
- [ ] Send a real candidate pool to fusion/reranking, then apply the final result limit.
- [ ] Preserve and expose the RRF score instead of mixing dense, BM25, and reranker score scales.
- [ ] Replace the 3,000-character context cut with a token-aware evidence budget.
- [ ] Unify UI and API retrieval, prompt, refusal, and citation behavior.

Build a corrected `baseline_v1` collection after per-tender extraction. Report L0 versus L1 separately so the impact of corpus repair is measurable.

Experiments:

1. BM25 only.
2. Dense only.
3. Hybrid RRF.
4. Hybrid plus reranker.
5. Direct multilingual retrieval versus English-to-German translation.
6. Candidate pools of 25, 50, and 100.
7. Proper Jina retrieval tasks versus the current prefixes.
8. PDF-only versus PDF + DOCX + XLSX.

## Gate 3 - Evaluate answers and prompts

Use three layers:

1. **Deterministic checks:** output language, citation format, valid source/page IDs, exact dates/numbers, and fixed refusal strings.
2. **Manual claim review:** factual correctness, unsupported claims, citation support, conflicts, and false refusals.
3. **Framework metrics:** Ragas-style faithfulness, context precision, context recall, answer relevance, and answer correctness as supporting signals.

Run prompt/model experiments against the same retrieved evidence:

- Temperature 0.
- 3, 5, and 8 evidence passages.
- Conversation history on and off.
- German and English answer/refusal cases.
- Exact number and date cases.
- Contradictory passages.
- Malicious instructions planted inside retrieved documents.

Target a structured answer contract:

```json
{
  "answer": "...",
  "citations": [
    {"source": "...", "page": 4}
  ],
  "refused": false,
  "refusal_reason": null
}
```

Recommended observability/evaluation starting point: Phoenix with OpenTelemetry, datasets, experiments, and trace annotations. Consider Langfuse later if prompt-management UI becomes a stronger requirement.

## Gate 4 - Add caching after correctness

Caching must be measured against the gold set so it does not preserve stale or unsafe answers.

1. **Resource cache:** one embedder, reranker, Qdrant client, and Ollama client per process.
2. **Embedding cache key:** normalized query + embedding revision + retrieval task.
3. **Retrieval cache key:** query + filters + ACL identity + collection/index version + search mode + candidate count + reranker version.
4. **Answer cache key:** question + retrieved-evidence digest + prompt version + model digest + generation options + language.

Semantic caching is optional and comes last. It must be disabled for:

- Tender IDs.
- Dates and deadlines.
- Money and quantities.
- Counts and lists.
- Metadata-filtered requests.
- ACL-sensitive requests.

Calibrate semantic-cache thresholds on a dedicated gold split. Recalibrate when the embedding model, corpus, or query distribution changes. Report cold and warm latency separately.

## Gate 5 - Enterprise reliability

- [ ] Remove the default API key and require an explicit secret.
- [ ] Inject access-control filters server-side; never trust model-based authorization.
- [ ] Escape all Streamlit chat content instead of rendering user text as raw HTML.
- [ ] Add timeouts, bounded retries, circuit breakers, and degraded sources-only responses.
- [ ] Add prompt-injection and data-exfiltration fixtures.
- [ ] Trace prompt, model, embedder, reranker, collection, chunking, and cache versions.
- [ ] Run Locust at 1, 5, and 20 concurrent users.
- [ ] Record p50/p95 first-token and full-answer latency, throughput, errors, and GPU memory.
- [ ] Add Qdrant snapshots, versioned collections, alias switching, and rollback instructions.
- [ ] Add CI for lint, offline unit tests, API contract tests, integration smoke tests, and an evaluation regression gate.

## Completion definition

PageProof 2.0 is complete when:

- A fresh clone has a documented, reproducible startup path.
- Safe ingestion preserves every tender and its lineage.
- Retrieval quality is reported on the fixed dev set and one sealed test run.
- Answers are correct, cited, and refuse unsupported questions consistently.
- UI and API use the same pipeline.
- Caches are version-aware and ACL-safe.
- Failures are traceable and degrade safely.
- The tested operating envelope is documented.
- README claims match generated evaluation reports exactly.

Only after these gates should the separate MultiDoc Evidence Agent project begin.

## Immediate next action

Choose the backup destination for `data/raw`. Once the backup and hash verification are complete, create the clean Python 3.12 environment and build the isolated `baseline_v0` collection.
