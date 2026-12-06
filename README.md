# PageProof: multilingual document Q&A with the source page

Ask a question in German or English about hundreds of tender documents (PDFs, scans, Word, Excel and GAEB bills of quantities). The system finds the right page, answers with a citation such as `[Vergabeunterlagen.pdf:p4]`, and says *"not found in the documents"* when the evidence is not there. Everything runs on one laptop: no cloud API, no document leaves the machine.

*Kurz auf Deutsch: Fragen auf Deutsch oder Englisch zu Vergabeunterlagen stellen und eine Antwort mit Quelle und Seite bekommen, komplett lokal.*

[![PageProof in 30 seconds: ask in German or English, get the answer with file and page (click to play)](docs/media/pageproof_30s_poster.jpg)](docs/media/pageproof_30s.mp4)

*30-second overview (click the picture to play). A 90-second technical walkthrough with the evaluation charts follows in [Results](#results).*

---

## For recruiters, in one minute

| Question | Answer |
|---|---|
| What problem? | Public tenders (calls for bids) come with hundreds of pages in mixed formats. Finding one requirement, deadline or quantity by hand takes a long time. |
| What does it do? | Reads every document (OCR for scans), searches by meaning and by exact words, re-ranks the best pages, and answers with file and page, or refuses. |
| How do I know it works? | A fixed bilingual question set (German/English pairs, dev split and sealed test split) and scripts that measure retrieval, answers, citations, refusals and latency. See [docs/RESULTS.md](docs/RESULTS.md). |
| What is private? | Documents, embeddings, the vector database and the language model all run locally. |
| What did I build? | The ingestion and OCR pipeline, page-aware chunking, the hybrid retrieval and reranking pipeline, the FastAPI service, the Streamlit app, the evaluation set and every evaluation script. Models (BGE-M3, bge-reranker-v2-m3, Qwen2.5) and Qdrant are used as they are. |

**Stack:** Python 3.12 · Qdrant 1.20 · BGE-M3 embeddings (Jina v3 and Qwen3-0.6B compared) · BM25 + Reciprocal Rank Fusion · bge-reranker-v2-m3 cross-encoder · Ollama (qwen2.5:1.5b, granite4.1:3b, gemma3:4b compared) · Tesseract OCR · FastAPI · Streamlit · pytest · GitHub Actions

---

## How it works

![Offline pipeline](docs/img/pipeline_offline.svg)

**Offline, once:**

1. **Ingest:** unzip each tender into its own folder (safe unzip, no path escapes, no overwrites between tenders).
2. **Read:** PDF text with PyMuPDF, Tesseract OCR (German) for scanned pages; Word, Excel and GAEB `.x83` bills of quantities are read as text too.
3. **Chunk:** page-aware chunks, so every chunk knows its file and page range; tender metadata (id, title, region) is attached to every chunk.
4. **Index:** embeddings into Qdrant (one collection per embedding model) plus a BM25 keyword index.

![Online pipeline](docs/img/pipeline_online.svg)

**Per question:**

1. **Hybrid search:** vector search (meaning) and BM25 (exact words, ids, numbers), fused with Reciprocal Rank Fusion. An English question is also searched in German. A tender id in the question filters to that tender.
2. **Rerank:** a cross-encoder scores the best 100 candidates against the question and keeps the best.
3. **Decide:** if the best page scores too low, refuse instead of guessing.
4. **Answer:** a local LLM answers only from the selected pages and cites them as `[file:page]`.

The API, the Streamlit app and the evaluation all call the same function (`answer()` in [src/core/qa.py](src/core/qa.py)), so what is measured is what users get.

---

## Results

All numbers are generated from result files by `evaluation/make_results.py`; none are typed by hand. Every result file stores its settings and git commit.

See **[docs/RESULTS.md](docs/RESULTS.md)** for retrieval (tender and page recall@k, MRR, by language and by question type), answers (answer match, citation correctness, false refusals, refusals on unanswerable questions), the first failing stage of every miss, and latency per stage (p50/p95).

<!-- Video B (90 s technical walkthrough with charts) goes here once it is made. -->

### What evaluation found and fixed

| Finding | How it was found | Fix |
|---|---|---|
| Tender metadata was never attached to chunks (the `DTAD-ID` column was never matched) | tender recall check | metadata joined by tender id |
| Identical files in different tenders overwrote each other (1,537 chunks, 4.7%) | point-id audit | point ids include the tender |
| Tender-id questions returned chunks from other tenders | per-question review | tender filter on both vector and keyword search |
| The reranker only saw as many candidates as the final answer used (5 to 16) | code review against the evaluation | search 100 candidates, rerank, then cut |
| The evaluation measured plain search, not the pipeline users get | code review | `run_eval.py --pipeline`, shared `answer()` |
| The app compared a fusion score (about 0.03) with a 0.35 threshold, so it always fell back | code review | refusal decided on the reranker score, in one shared function |
| Only PDFs were indexed; 73 of 105 tenders also carry GAEB bills of quantities | file-type inventory | Word, Excel and GAEB readers, collection `_v2` |

---

## Quick start

Requirements: Python 3.12, Docker Desktop, [Ollama](https://ollama.com), Tesseract with the German language pack, an NVIDIA GPU for indexing (search and answers also run on CPU).

```powershell
python -m venv .venv312; .\.venv312\Scripts\activate
pip install torch                       # CUDA build if you have an NVIDIA GPU
pip install -r requirements.txt; pip install -e .
docker compose up -d                    # Qdrant 1.20
ollama pull qwen2.5:1.5b

# Index (put the tender zips and the metadata Excel into data/raw first)
python scripts/data_processing/ingest.py                         # unzip: one folder per tender
python scripts/data_processing/prepare_chunks.py --workers 12    # read + OCR + chunk, once
python scripts/data_processing/build_collections.py bge-m3       # embed into Qdrant + BM25 index

# Use it
streamlit run ui/streamlit/app.py                                # chat UI
$env:RAGBOT_API_KEY = "<choose-a-key>"; uvicorn src.api.main:app # REST API, docs at /api/docs

# Measure it
python evaluation/run_eval.py --dataset evaluation/datasets/g_de_en_48.json --split dev --pipeline
python evaluation/run_answers.py --split dev
python evaluation/make_results.py
```

Every setting can be changed with an environment variable `RAGBOT_<NAME>` (see [src/core/config.py](src/core/config.py)), for example `RAGBOT_LLM_MODEL=gemma3:4b` or `RAGBOT_QDRANT_COLLECTION=tender_bge-m3_v2`.

---

## Project layout

```text
src/core/        config, reading and OCR, chunking, indexing, search, reranking, answer()
src/api/         FastAPI: /api/v1/search, /api/v1/chat, /health (checks Qdrant)
ui/streamlit/    chat app
scripts/         ingest, prepare_chunks, build_collections, copy_collection, build_bm25_index
evaluation/      question set, verify_questions, run_eval, run_answers, compare_embedders, make_results, check_regression
tests/unit/      offline tests (no Qdrant, no models), run in GitHub Actions
docs/            RESULTS.md, reference document, diagrams
```

---

## Troubleshooting

- **Qdrant version mismatch:** server (docker-compose.yml) and `qdrant-client` must share the minor version (1.20).
- **Windows Smart App Control blocks packages:** use Python 3.12 from python.org in a fresh virtual environment.
- **OCR returns nothing:** install Tesseract with the `deu` language pack and put it on `PATH`.
- **CUDA out of memory while indexing:** `build_collections.py` retries and resumes where it stopped; lower `RAGBOT_EMBED_BATCH_SIZE` if it keeps failing.
- **`/health` returns 503:** Qdrant is not running or the collection is empty.
- **API returns 503 "RAGBOT_API_KEY is not set":** set the key; there is deliberately no default.

---

## Roadmap and records

- [NEXT_STEPS.md](NEXT_STEPS.md): the plan, open items and how each one is measured
- [WORK_LOG.md](WORK_LOG.md): every commit, grouped by day

Author: Shalin Vachheta · Licence: see [LICENSE](LICENSE)
