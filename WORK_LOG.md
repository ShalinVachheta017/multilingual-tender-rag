# Repository Work Log

Generated on 2026-12-26 from the complete local Git object graph after refreshing `origin`.

> Scope: unique commits reachable from local branches, tags, and local `origin/*` tracking refs. Git tracks files, not empty folders, so folder changes are inferred from file paths. Era names are working labels inferred from the commits, not release tags.

## Current checkpoint

- Branch: `review-fixes-and-comments`
- HEAD: `06dc66f7`
- Origin: `https://github.com/ShalinVachheta017/pageproof-rag.git`
- Unique commits: **155**
- Active commit dates: **25**
- Latest commit date in the graph: `2026-12-26`
- Product checkpoint: **version 2.1, built and reviewed**. See `NEXT_STEPS.md`.

### Refs included

- `main -> d9455e8c`
- `review-fixes-and-comments -> 06dc66f7`
- `review-fixes-and-evaluation -> 8371ca63`
- `origin -> d9455e8c`
- `origin/main -> d9455e8c`
- `origin/review-fixes-and-evaluation -> 8371ca63`
- `archive/cleanup-qdrant-only -> 68994bb3`
- `archive/v2.1-history -> dd06111d`
- `v1-before-refactor -> 0e0a48d4`
- `v2.0 -> 57fec4be`

### Working tree when regenerated

- ` M WORK_LOG.md`

## Era overview

| Working era | Date range | Commits | What the repository reached |
| --- | --- | ---: | --- |
| RAG 0.1: Foundation | 2025-08-07 to 2025-08-07 | 6 | Repository, configuration, embedding, and Milvus pipeline. |
| RAG 1.0: Vector retrieval | 2025-08-12 to 2025-09-26 | 16 | Qdrant, API, Streamlit, OCR, multilingual embeddings, and retrieval debugging. |
| RAG 1.x: Hybrid and evaluation | 2025-10-04 to 2025-11-02 | 11 | Diagrams, hybrid/BM25, FastAPI, evaluation, caching, and production-style layout. |
| Maintenance: Documentation bridge | 2026-05-11 to 2026-05-11 | 2 | README structure and readability updates. |
| Current: PageProof 2.0 | 2026-11-04 to current | 120 | Project definition, corpus evidence, staged plan, simplification refactor, and the from-zero rebuild (per-tender corpus, BGE-M3, mini evaluation). |

## Daily history

Every unique commit appears once below. File operations come directly from Git name-status output.

### 2025-08-07

**RAG 0.1: Foundation.** Created the first RAG repository shape, configuration, GPU batch embedding, requirements, and a Milvus-ready pipeline.

- Commits: **6**
- File events: added 13, deleted 1
- Areas touched: `.gitignore`, `docker-compose.yml`, `LICENSE`, `README.md`, `requirements.txt`, `scripts`, `test.py`

#### `c7b203d6` Initial commit

- Full hash: `c7b203d6ecb1fcc2318b1c5ad2e98056626509a2`
- Added (2):
  - `LICENSE`
  - `README.md`

#### `4905e996` Add config module for RAG system

- Full hash: `4905e996b7afd04fcef0178b7a895ded5b6d9450`
- Added (1):
  - `scripts/config.py`

#### `2f849dd0` Merge branch 'main' of https://github.com/ShalinVachheta017/ragbot-core # Please enter a commit message to explain why this merge is necessary, # especially if it merges an updated upstream into a topic branch. # # Lines starting with '#' will be ignored, and an empty message aborts # the commit.

- Full hash: `2f849dd009fb498f5c0bda56ad2642aae75cba36`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `35a1206e` Add GPU- and batch-optimized embed_chunks with dedup support

- Full hash: `35a1206e3090e5b2bc9e69085c564905a5c4eb6e`
- Added (1):
  - `scripts/embed_chunks.py`

#### `a9956cd5` Add batch GPU embed_chunks and updated requirements

- Full hash: `a9956cd5ea3a771b7e7cdeedc52b53cde8913807`
- Added (1):
  - `requirements.txt`

#### `78f19cac` Finalize cleaned Milvus-ready RAG structure and scripts

- Full hash: `78f19cac71b0bde0c0fa9d3f5ae38e941d61b589`
- Added (8):
  - `.gitignore`
  - `docker-compose.yml`
  - `scripts/embed_chunks_milvus.py`
  - `scripts/ingest_pool.py`
  - `scripts/manifest.py`
  - `scripts/parse_excel.py`
  - `scripts/rag_api_milvus.py`
  - `test.py`
- Deleted (1):
  - `scripts/embed_chunks.py`

### 2025-08-12

**RAG 1.0: Vector retrieval.** Replaced Milvus with Qdrant and added the first Qdrant pipeline, Compose setup, tests, and privacy ignores.

- Commits: **1**
- File events: added 2, modified 5, deleted 1
- Areas touched: `.gitignore`, `docker-compose.yml`, `requirements.txt`, `scripts`, `test.py`

#### `c7695c23` Switch to Qdrant: pipeline + compose, reqs, tests; add privacy .gitignore

- Full hash: `c7695c23fda2d67338691337f96b0af7aeb9f96d`
- Added (2):
  - `scripts/__init__.py`
  - `scripts/embed_chunks_qdrant.py`
- Modified (5):
  - `.gitignore`
  - `docker-compose.yml`
  - `requirements.txt`
  - `scripts/ingest_pool.py`
  - `test.py`
- Deleted (1):
  - `scripts/embed_chunks_milvus.py`

### 2025-08-13

**RAG 1.0: Vector retrieval.** Added a Qdrant RAG API and Streamlit UI, then merged the migration work.

- Commits: **2**
- File events: added 2, modified 2
- Areas touched: `.gitignore`, `requirements.txt`, `scripts`

#### `dac2e823` Add RAG API (rag_qdrant.py) + Streamlit UI (app_streamlit.py)

- Full hash: `dac2e8234770de156055566dd61dcb6f9d720007`
- Added (2):
  - `scripts/app_streamlit.py`
  - `scripts/rag_qdrant.py`
- Modified (2):
  - `.gitignore`
  - `requirements.txt`

#### `9f3edef2` Merge: Qdrant migration – RAG API + Streamlit UI

- Full hash: `9f3edef2c0170858ba9dcc14be2dbe81279af744`
- Merge commit; Git reports no direct file list for this merge in the default history view.

### 2025-08-21

**RAG 1.0: Vector retrieval.** Consolidated a Qdrant-only core with reranking and structured answers, followed by dependency and README updates.

- Commits: **5**
- File events: added 1, modified 10, deleted 1
- Areas touched: `.gitignore`, `README.md`, `requirements.txt`, `scripts`

#### `68994bb3` feat(rag): Qdrant-only core + robust reranker + structured answers

- Full hash: `68994bb3375a5cdac3258b15314ffb57854955a3`
- Refs: `tag: archive/cleanup-qdrant-only`
- Added (1):
  - `scripts/tools/ensure_qdrant.py`
- Modified (6):
  - `.gitignore`
  - `requirements.txt`
  - `scripts/app_streamlit.py`
  - `scripts/embed_chunks_qdrant.py`
  - `scripts/parse_excel.py`
  - `scripts/rag_qdrant.py`
- Deleted (1):
  - `scripts/rag_api_milvus.py`

#### `c2c91309` Update: modified .gitignore, requirements, scripts

- Full hash: `c2c913090edbdf72d049df22b7dff5ab0b8ac2e4`
- Modified (1):
  - `.gitignore`

#### `f0686ad5` Update README.md

- Full hash: `f0686ad55a11a9d566e57168a02b8e7ec5135e4c`
- Modified (1):
  - `README.md`

#### `01ac9240` Update README.md

- Full hash: `01ac9240c558b6f5e530018fb2f0a80a253caf4c`
- Modified (1):
  - `README.md`

#### `d0709694` Update README.md

- Full hash: `d0709694b214a15035bccb307188803b9b79e1d1`
- Modified (1):
  - `README.md`

### 2025-08-31

**RAG 1.0: Vector retrieval.** Applied an error-fixing pass to the early retrieval application.

- Commits: **1**
- File events: modified 4
- Areas touched: `scripts`

#### `048ac688` solving error

- Full hash: `048ac68833f4dcd56479f64245f5f507bcd02895`
- Modified (4):
  - `scripts/app_streamlit.py`
  - `scripts/config.py`
  - `scripts/embed_chunks_qdrant.py`
  - `scripts/rag_qdrant.py`

### 2025-09-05

**RAG 1.0: Vector retrieval.** Worked on Tesseract OCR and document-loading support; the commit message records that errors remained.

- Commits: **1**
- File events: added 5, modified 2, deleted 1
- Areas touched: `metadata`, `scripts`

#### `cfc2e010`  teseseract done but still shows error

- Full hash: `cfc2e01030dc092a3cc2beb05bd28674d8bb329e`
- Added (5):
  - `metadata/loader_report.csv`
  - `scripts/classify_docs.py`
  - `scripts/tools/__init__.py`
  - `scripts/tools/run_loader_demo.py`
  - `scripts/tools/smart_loader.py`
- Modified (2):
  - `scripts/app_streamlit.py`
  - `scripts/rag_qdrant.py`
- Deleted (1):
  - `scripts/rag_api_milvus.py`

### 2025-09-13

**RAG 1.0: Vector retrieval.** Reorganized the repository, replaced environment setup, and added libraries for the next pipeline iteration.

- Commits: **1**
- File events: added 2, modified 1, deleted 3, renamed 5
- Areas touched: `core`, `env_venv_backup.yml`, `metadata`, `nv_requirements_lock.txt`, `scripts`, `ui`

#### `734db112` repor reform + replace env + add new libraries

- Full hash: `734db112f80d53e23155b2880e34ca9971f3ce32`
- Added (2):
  - `env_venv_backup.yml`
  - `nv_requirements_lock.txt`
- Modified (1):
  - `scripts/parse_excel.py`
- Deleted (3):
  - `metadata/loader_report.csv`
  - `scripts/classify_docs.py`
  - `scripts/manifest.py`
- Renamed (5):
  - `scripts/config.py` -> `core/config.py`
  - `scripts/embed_chunks_qdrant.py` -> `core/index.py`
  - `scripts/ingest_pool.py` -> `core/io.py`
  - `scripts/rag_qdrant.py` -> `core/qa.py`
  - `scripts/app_streamlit.py` -> `ui/app_streamlit.py`

### 2025-09-14

**RAG 1.0: Vector retrieval.** Added the query and search path, packaging configuration, and ingest/embed/search scripts.

- Commits: **1**
- File events: added 5, modified 6, deleted 1
- Areas touched: `.gitignore`, `core`, `nv_requirements_lock.txt`, `pyproject.toml`, `scripts`, `test.py`

#### `07220fb9`  search/ quary seatcion

- Full hash: `07220fb93fccddef3ed3085b563cae6ef024f0cd`
- Added (5):
  - `core/domain.py`
  - `pyproject.toml`
  - `scripts/embed.py`
  - `scripts/ingest.py`
  - `scripts/search.py`
- Modified (6):
  - `.gitignore`
  - `core/config.py`
  - `core/index.py`
  - `core/io.py`
  - `core/qa.py`
  - `test.py`
- Deleted (1):
  - `nv_requirements_lock.txt`

### 2025-09-16

**RAG 1.0: Vector retrieval.** Extended OCR, logging, multilingual embedding, and fallback chatbot UI behavior.

- Commits: **2**
- File events: added 11, modified 9, deleted 4
- Areas touched: `=1.2.10`, `=20.0`, `core`, `requirements.txt`, `scripts`, `test.py`, `ui`

#### `c65d97cf` till query with ocr without logging

- Full hash: `c65d97cf8fb31de75abf52cecc03a431178d4473`
- Added (2):
  - `=1.2.10`
  - `scripts/embed_ocr_only.py`
- Modified (7):
  - `core/config.py`
  - `core/index.py`
  - `core/io.py`
  - `core/qa.py`
  - `requirements.txt`
  - `scripts/search.py`
  - `test.py`

#### `71f27cb6` Implemented full multilingual tender bot embedding pipeline and fallback chatbot UI

- Full hash: `71f27cb6fc8e48056cd42a298eeccbad9f44af99`
- Added (9):
  - `=20.0`
  - `core/comprehensive_logger.py`
  - `core/logger.py`
  - `scripts/direct_embedding_pipeline.py`
  - `scripts/nuclear_cleanup.py`
  - `scripts/unified_document_processor.py`
  - `ui/multilingual_tender_bot.py`
  - `ui/simple_chat_bot.py`
  - `ui/tender_bot_ui.py`
- Modified (2):
  - `core/config.py`
  - `test.py`
- Deleted (4):
  - `scripts/embed_ocr_only.py`
  - `scripts/tools/__init__.py`
  - `scripts/tools/run_loader_demo.py`
  - `scripts/tools/smart_loader.py`

### 2025-09-26

**RAG 1.0: Vector retrieval.** Diagnosed retrieval errors, then recorded successful Qdrant embedding with Jina 1024; retrieval sanity checks were still pending.

- Commits: **2**
- File events: added 3, modified 23, deleted 1
- Areas touched: `config.py`, `core`, `docker-compose.yml`, `rag_qdrant.py`, `requirements.txt`, `scripts`, `test.py`, `ui`, `update.ipynb`

#### `e7ca295e` rettrival error

- Full hash: `e7ca295e6674c1c181d7f79390014a8614d3dc98`
- Added (3):
  - `config.py`
  - `rag_qdrant.py`
  - `update.ipynb`
- Modified (16):
  - `core/config.py`
  - `core/index.py`
  - `core/io.py`
  - `core/logger.py`
  - `core/qa.py`
  - `docker-compose.yml`
  - `requirements.txt`
  - `scripts/ingest.py`
  - `scripts/nuclear_cleanup.py`
  - `scripts/parse_excel.py`
  - `scripts/search.py`
  - `scripts/unified_document_processor.py`
  - `test.py`
  - `ui/app_streamlit.py`
  - `ui/multilingual_tender_bot.py`
  - `ui/tender_bot_ui.py`
- Deleted (1):
  - `ui/simple_chat_bot.py`

#### `7f0567d0` done with embedded succesufully with qdrant + jiva 1024,retrival and sanity remaining

- Full hash: `7f0567d0ed771d86a24c4c2d445ea6a231eb30a3`
- Modified (7):
  - `core/config.py`
  - `docker-compose.yml`
  - `requirements.txt`
  - `scripts/embed.py`
  - `scripts/ingest.py`
  - `scripts/nuclear_cleanup.py`
  - `test.py`

### 2025-10-04

**RAG 1.x: Hybrid and evaluation.** Added a system diagram to explain the RAG flow.

- Commits: **1**
- File events: added 1, modified 1
- Areas touched: `diagram.png`, `test.py`

#### `9ec3d43e` with diagram

- Full hash: `9ec3d43e26e9d625b162d4f5fd099b72d2c1e7ef`
- Added (1):
  - `diagram.png`
- Modified (1):
  - `test.py`

### 2025-10-05

**RAG 1.x: Hybrid and evaluation.** Expanded production-oriented documentation, README guidance, and Mermaid/diagram assets.

- Commits: **5**
- File events: added 12, modified 9
- Areas touched: `.gitignore`, `core`, `deploy_production.py`, `diagram.png`, `docs`, `PRODUCTION_GUIDE.md`, `QUICKSTART.md`, `README.md`, `test.py`, `ui`

#### `4eb5483b` 🚀 Production-ready RAG system with fixes and documentation

- Full hash: `4eb5483b18723fc106a6c777f3c47046cad807ee`
- Added (12):
  - `PRODUCTION_GUIDE.md`
  - `QUICKSTART.md`
  - `core/search.py`
  - `deploy_production.py`
  - `docs/FINAL_FIX_SUMMARY.md`
  - `docs/METADATA_FIX_SUMMARY.md`
  - `docs/QUICK_TESTS.md`
  - `docs/SYNTAX_ERROR_FIX.md`
  - `docs/SYSTEM_REVIEW.md`
  - `docs/TESTING_GUIDE.md`
  - `docs/TEST_CHECKLIST.md`
  - `docs/TEST_QUERIES.md`
- Modified (3):
  - `core/qa.py`
  - `test.py`
  - `ui/app_streamlit.py`

#### `355d4a9e` 📝 Update README with production-ready documentation

- Full hash: `355d4a9e3eebac57ad3338d76d3a694d9e1754ba`
- Modified (1):
  - `README.md`

#### `59b7933d` updated readme till 5th october_process

- Full hash: `59b7933d4ecd018ef4de13cee72f9159e6575d03`
- Modified (3):
  - `.gitignore`
  - `README.md`
  - `diagram.png`

#### `e645429d` updated read me + diagram

- Full hash: `e645429d7edc2f53a030eb5df4ef743a3c3d291a`
- Modified (1):
  - `README.md`

#### `c3bc162e` updated read me n mermaid + diagram

- Full hash: `c3bc162ea57ff5071bb47e10f9d8dc0b1fcf2dea`
- Modified (1):
  - `README.md`

### 2025-10-14

**RAG 1.x: Hybrid and evaluation.** Attempted hybrid retrieval, added BM25/evaluation strategy work, and removed duplicate or unused UI artifacts.

- Commits: **1**
- File events: added 12, modified 4, deleted 13
- Areas touched: `=1.2.10`, `=20.0`, `BASELINE_ANALYSIS.md`, `config.py`, `core`, `env_venv_backup.yml`, `EVALUATION_STRATEGY.md`, `FILE_AUDIT.md`, `HYBRID_SEARCH_FIX.md`, `HYBRID_SEARCH_IMPLEMENTATION.md`, `IMPLEMENTATION_PLAN.md`, `pyproject.toml`, `rag_qdrant.py`, `SAMPLE_QUERIES.md`, `scripts`, `test.py`, `ui`, `update.ipynb`, `VERIFICATION_REPORT.md`

#### `bdee89b1` hybrid fails

- Full hash: `bdee89b1ac0614b6dba31227a5f230eaddf9bb81`
- Added (12):
  - `BASELINE_ANALYSIS.md`
  - `EVALUATION_STRATEGY.md`
  - `FILE_AUDIT.md`
  - `HYBRID_SEARCH_FIX.md`
  - `HYBRID_SEARCH_IMPLEMENTATION.md`
  - `IMPLEMENTATION_PLAN.md`
  - `SAMPLE_QUERIES.md`
  - `VERIFICATION_REPORT.md`
  - `core/hybrid_search.py`
  - `scripts/build_bm25_index.py`
  - `scripts/test_hybrid_search.py`
  - `scripts/validate_hybrid.py`
- Modified (4):
  - `core/qa.py`
  - `core/search.py`
  - `pyproject.toml`
  - `ui/app_streamlit.py`
- Deleted (13):
  - `=1.2.10`
  - `=20.0`
  - `config.py`
  - `core/comprehensive_logger.py`
  - `env_venv_backup.yml`
  - `rag_qdrant.py`
  - `scripts/__init__.py`
  - `scripts/direct_embedding_pipeline.py`
  - `scripts/nuclear_cleanup.py`
  - `test.py`
  - `ui/multilingual_tender_bot.py`
  - `ui/tender_bot_ui.py`
  - `update.ipynb`

### 2025-10-31

**RAG 1.x: Hybrid and evaluation.** Reorganized code into production-style src, API, scripts, docs, and evaluation areas.

- Commits: **1**
- File events: added 20, modified 1, renamed 36
- Areas touched: `BASELINE_ANALYSIS.md`, `core`, `deploy_production.py`, `docs`, `evaluation`, `EVALUATION_STRATEGY.md`, `FILE_AUDIT.md`, `GITHUB_PUSH_GUIDE.md`, `HYBRID_SEARCH_FIX.md`, `HYBRID_SEARCH_IMPLEMENTATION.md`, `IMPLEMENTATION_PLAN.md`, `PRODUCTION_GUIDE.md`, `QUICKSTART.md`, `README.md`, `REORGANIZATION_SUMMARY.md`, `SAMPLE_QUERIES.md`, `scripts`, `src`, `ui`, `VERIFICATION_REPORT.md`

#### `ce50f23b` refactor: Reorganize project structure for production

- Full hash: `ce50f23b34f07ad712a0f6e5e1eb252746b1beef`
- Added (20):
  - `GITHUB_PUSH_GUIDE.md`
  - `REORGANIZATION_SUMMARY.md`
  - `docs/architecture/PROJECT_TRANSFORMATION_PLAN.md`
  - `docs/architecture/UPDATE_IMPLEMENTATION_GUIDE.md`
  - `docs/guides/EVALUATION_AND_SAFETY_GUIDE.md`
  - `scripts/data_processing/__init__.py`
  - `scripts/deployment/__init__.py`
  - `scripts/evaluation/__init__.py`
  - `scripts/knowledge_graph/__init__.py`
  - `src/__init__.py`
  - `src/api/__init__.py`
  - `src/api/middleware/__init__.py`
  - `src/api/models/__init__.py`
  - `src/api/routes/__init__.py`
  - `src/core/__init__.py`
  - `src/guardrails/__init__.py`
  - `src/knowledge_graph/__init__.py`
  - `src/monitoring/__init__.py`
  - `src/reranker/__init__.py`
  - `src/utils/__init__.py`
- Modified (1):
  - `README.md`
- Renamed (36):
  - `docs/SYSTEM_REVIEW.md` -> `docs/architecture/SYSTEM_REVIEW.md`
  - `FILE_AUDIT.md` -> `docs/development/FILE_AUDIT.md`
  - `docs/FINAL_FIX_SUMMARY.md` -> `docs/development/FINAL_FIX_SUMMARY.md`
  - `IMPLEMENTATION_PLAN.md` -> `docs/development/IMPLEMENTATION_PLAN.md`
  - `docs/METADATA_FIX_SUMMARY.md` -> `docs/development/METADATA_FIX_SUMMARY.md`
  - `docs/QUICK_TESTS.md` -> `docs/development/QUICK_TESTS.md`
  - `docs/SYNTAX_ERROR_FIX.md` -> `docs/development/SYNTAX_ERROR_FIX.md`
  - `docs/TEST_CHECKLIST.md` -> `docs/development/TEST_CHECKLIST.md`
  - `VERIFICATION_REPORT.md` -> `docs/development/VERIFICATION_REPORT.md`
  - `PRODUCTION_GUIDE.md` -> `docs/guides/PRODUCTION_GUIDE.md`
  - `QUICKSTART.md` -> `docs/guides/QUICKSTART.md`
  - `docs/TESTING_GUIDE.md` -> `docs/guides/TESTING_GUIDE.md`
  - `BASELINE_ANALYSIS.md` -> `docs/research/BASELINE_ANALYSIS.md`
  - `EVALUATION_STRATEGY.md` -> `docs/research/EVALUATION_STRATEGY.md`
  - `HYBRID_SEARCH_FIX.md` -> `docs/research/HYBRID_SEARCH_FIX.md`
  - `HYBRID_SEARCH_IMPLEMENTATION.md` -> `docs/research/HYBRID_SEARCH_IMPLEMENTATION.md`
  - `SAMPLE_QUERIES.md` -> `evaluation/datasets/SAMPLE_QUERIES.md`
  - `docs/TEST_QUERIES.md` -> `evaluation/datasets/TEST_QUERIES.md`
  - `scripts/embed.py` -> `scripts/data_processing/embed.py`
  - `scripts/ingest.py` -> `scripts/data_processing/ingest.py`
  - `scripts/parse_excel.py` -> `scripts/data_processing/parse_excel.py`
  - `scripts/unified_document_processor.py` -> `scripts/data_processing/unified_document_processor.py`
  - `scripts/build_bm25_index.py` -> `scripts/deployment/build_bm25_index.py`
  - `deploy_production.py` -> `scripts/deployment/deploy_production.py`
  - `scripts/search.py` -> `scripts/deployment/search.py`
  - `scripts/test_hybrid_search.py` -> `scripts/evaluation/test_hybrid_search.py`
  - `scripts/validate_hybrid.py` -> `scripts/evaluation/validate_hybrid.py`
  - `core/config.py` -> `src/core/config.py`
  - `core/domain.py` -> `src/core/domain.py`
  - `core/hybrid_search.py` -> `src/core/hybrid_search.py`
  - `core/index.py` -> `src/core/index.py`
  - `core/io.py` -> `src/core/io.py`
  - `core/logger.py` -> `src/core/logger.py`
  - `core/qa.py` -> `src/core/qa.py`
  - `core/search.py` -> `src/core/search.py`
  - `ui/app_streamlit.py` -> `ui/streamlit/app.py`

### 2025-11-02

**RAG 1.x: Hybrid and evaluation.** Added FastAPI, BM25, manual evaluation, caching explanations, and embedding-cache work before UI testing.

- Commits: **3**
- File events: added 22, modified 13, deleted 21
- Areas touched: `docs`, `evaluation`, `GITHUB_PUSH_GUIDE.md`, `manual_test.py`, `PROJECT_DOCUMENTATION.md`, `README.md`, `REORGANIZATION_SUMMARY.md`, `scripts`, `src`, `tests`

#### `698caf13`  final check before ui testing + fast APi + BM25

- Full hash: `698caf1356f31f0a5b2f80c20606ad9890e3ff35`
- Added (21):
  - `PROJECT_DOCUMENTATION.md`
  - `evaluation/EVALUATION_REPORT.md`
  - `evaluation/manual_evaluation.py`
  - `evaluation/ragas_evaluation.py`
  - `evaluation/results/manual_eval_20251102_181939.json`
  - `evaluation/results/manual_eval_20251102_185149.json`
  - `evaluation/results/manual_eval_20251102_191426.json`
  - `evaluation/results/manual_eval_20251102_192935.json`
  - `src/api/main.py`
  - `src/api/models/requests.py`
  - `src/api/models/responses.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `tests/test_api.py`
  - `tests/test_api_caching.py`
  - `tests/test_caching.py`
  - `tests/test_embedding_cache.py`
  - `tests/test_id_lookup.py`
  - `tests/test_multilingual.py`
  - `tests/test_qa_caching.py`
- Modified (12):
  - `README.md`
  - `scripts/data_processing/embed.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/data_processing/unified_document_processor.py`
  - `scripts/deployment/build_bm25_index.py`
  - `scripts/evaluation/test_hybrid_search.py`
  - `src/api/__init__.py`
  - `src/api/models/__init__.py`
  - `src/api/routes/__init__.py`
  - `src/core/config.py`
  - `src/core/qa.py`
  - `src/core/search.py`
- Deleted (21):
  - `GITHUB_PUSH_GUIDE.md`
  - `REORGANIZATION_SUMMARY.md`
  - `docs/architecture/PROJECT_TRANSFORMATION_PLAN.md`
  - `docs/architecture/SYSTEM_REVIEW.md`
  - `docs/architecture/UPDATE_IMPLEMENTATION_GUIDE.md`
  - `docs/development/FILE_AUDIT.md`
  - `docs/development/FINAL_FIX_SUMMARY.md`
  - `docs/development/IMPLEMENTATION_PLAN.md`
  - `docs/development/METADATA_FIX_SUMMARY.md`
  - `docs/development/QUICK_TESTS.md`
  - `docs/development/SYNTAX_ERROR_FIX.md`
  - `docs/development/TEST_CHECKLIST.md`
  - `docs/development/VERIFICATION_REPORT.md`
  - `docs/guides/EVALUATION_AND_SAFETY_GUIDE.md`
  - `docs/guides/PRODUCTION_GUIDE.md`
  - `docs/guides/QUICKSTART.md`
  - `docs/guides/TESTING_GUIDE.md`
  - `docs/research/BASELINE_ANALYSIS.md`
  - `docs/research/EVALUATION_STRATEGY.md`
  - `docs/research/HYBRID_SEARCH_FIX.md`
  - `docs/research/HYBRID_SEARCH_IMPLEMENTATION.md`

#### `fa193309` feat: Add comprehensive documentation and caching explanations

- Full hash: `fa1933095300835c7da678d64cda77252f7cdf09`
- Modified (1):
  - `README.md`

#### `46659e14`  embedding chached used and readme update

- Full hash: `46659e14cd32bed2e01adfa9bc11833e8c86bbbf`
- Added (1):
  - `manual_test.py`

### 2026-05-11

**Maintenance: Documentation bridge.** Reformatted the README for clearer structure without changing the application pipeline.

- Commits: **2**
- File events: modified 2
- Areas touched: `README.md`

#### `ddec30ee` Format README for improved structure and readability

- Full hash: `ddec30eeff57bd3d2f8a675451b6da71b5643d2e`
- Modified (1):
  - `README.md`

#### `42dfc1aa` reformat readme

- Full hash: `42dfc1aab1d23ac0d5b9234508c15c66bfb97829`
- Modified (1):
  - `README.md`

### 2026-11-04

**Current: PageProof 2.0.** Defined Tender RAG 2.0, audited the corpus and defects, added staged plans, then removed dead code and simplified entry points, retrieval, configuration, and logging.

- Commits: **14**
- File events: added 20, modified 43, deleted 28, renamed 1
- Areas touched: `.gitignore`, `diagram.png`, `docs`, `evaluation`, `manual_test.py`, `pyproject.toml`, `README.md`, `requirements.txt`, `scripts`, `src`, `tests`, `ui`

#### `4becdda4` docs: add portfolio plan, project definition and planning assets

- Full hash: `4becdda492472678314571af5b5df3d6b88b1885`
- Added (4):
  - `docs/PORTFOLIO_MASTER_PLAN.md`
  - `docs/PROJECT_DEFINITION.md`
  - `docs/planning/portfolio_two_projects_roadmap.png`
  - `docs/planning/project2_privacy_first_agentic_rag_roadmap.pdf`
- Modified (1):
  - `.gitignore`
- Renamed (1):
  - `diagram.png` -> `docs/architecture/current_system_diagram.png`

#### `fc190464` chore: remove dead code and empty placeholder packages

- Full hash: `fc1904648394ef575c8fb0fb5b2ef2070cd4ec85`
- Modified (1):
  - `README.md`
- Deleted (9):
  - `scripts/data_processing/parse_excel.py`
  - `scripts/deployment/search.py`
  - `scripts/knowledge_graph/__init__.py`
  - `src/api/middleware/__init__.py`
  - `src/guardrails/__init__.py`
  - `src/knowledge_graph/__init__.py`
  - `src/monitoring/__init__.py`
  - `src/reranker/__init__.py`
  - `src/utils/__init__.py`

#### `3757e478` docs: record verified corpus inventory after cleanup

- Full hash: `3757e478f7468136d516ae53a04946a961928e58`
- Modified (2):
  - `docs/PORTFOLIO_MASTER_PLAN.md`
  - `docs/PROJECT_DEFINITION.md`

#### `85f024c2` docs: explain the full pipeline, its design reasons and known defects

- Full hash: `85f024c2dd0a2bff0226bdafabafd8f19ad9c15e`
- Added (1):
  - `docs/PROJECT_EXPLAINED.md`

#### `ae7d9909` docs: add 21-page analysis and project plan PDF; record defect 22

- Full hash: `ae7d99093ec94ce1ed3bbeb2dd93d7cde6901708`
- Added (1):
  - `docs/TENDER_RAG_PORTFOLIO_PLAN.pdf`
- Modified (2):
  - `docs/PROJECT_DEFINITION.md`
  - `docs/PROJECT_EXPLAINED.md`

#### `2a9ce8b2` docs: plan v1.1 after review (safer baseline, sealed tests, mandatory vs stretch)

- Full hash: `2a9ce8b29e7bec9a98fd69f7407ea17aa13d2d8a`
- Modified (4):
  - `docs/PORTFOLIO_MASTER_PLAN.md`
  - `docs/PROJECT_DEFINITION.md`
  - `docs/PROJECT_EXPLAINED.md`
  - `docs/TENDER_RAG_PORTFOLIO_PLAN.pdf`

#### `d8bb0d6f` docs: split into two stage-wise PDFs plus one reference markdown (plan v1.2)

- Full hash: `d8bb0d6f9ad44aa5f8f6d4ed0cb9f448582e9620`
- Added (3):
  - `docs/PROJECT_1_TENDER_RAG_2_0.pdf`
  - `docs/PROJECT_2_MULTIDOC_AGENT.pdf`
  - `docs/TENDER_RAG_REFERENCE.md`
- Modified (1):
  - `README.md`
- Deleted (4):
  - `docs/PORTFOLIO_MASTER_PLAN.md`
  - `docs/PROJECT_DEFINITION.md`
  - `docs/PROJECT_EXPLAINED.md`
  - `docs/TENDER_RAG_PORTFOLIO_PLAN.pdf`

#### `28ab16ae` docs: make the reference markdown visual and easier to navigate

- Full hash: `28ab16ae258fe370e894ccb55eb59a3fb679435e`
- Added (10):
  - `docs/img/change_loop.svg`
  - `docs/img/data_split.svg`
  - `docs/img/defects_by_stage.svg`
  - `docs/img/failure_funnel.svg`
  - `docs/img/hours.svg`
  - `docs/img/p1_p2_link.svg`
  - `docs/img/pipeline_offline.svg`
  - `docs/img/pipeline_online.svg`
  - `docs/img/roadmap.svg`
  - `docs/img/timeline.svg`
- Modified (3):
  - `docs/PROJECT_1_TENDER_RAG_2_0.pdf`
  - `docs/PROJECT_2_MULTIDOC_AGENT.pdf`
  - `docs/TENDER_RAG_REFERENCE.md`

#### `41e409ea` docs: add "Explain it in five minutes" and focus the plan on Project 1

- Full hash: `41e409eafddd055d21fcd1b8f8c3f0a41f30c810`
- Modified (6):
  - `docs/PROJECT_1_TENDER_RAG_2_0.pdf`
  - `docs/PROJECT_2_MULTIDOC_AGENT.pdf`
  - `docs/TENDER_RAG_REFERENCE.md`
  - `docs/img/hours.svg`
  - `docs/img/roadmap.svg`
  - `docs/img/timeline.svg`

#### `0e0a48d4` docs: add code tour and answer-model options to the reference

- Full hash: `0e0a48d45d679c901cf3168584d4a70dd3917507`
- Refs: `tag: v1-before-refactor`
- Modified (3):
  - `docs/PROJECT_1_TENDER_RAG_2_0.pdf`
  - `docs/PROJECT_2_MULTIDOC_AGENT.pdf`
  - `docs/TENDER_RAG_REFERENCE.md`

#### `0b695f4a` chore: delete code nothing uses (about 1,900 lines)

- Full hash: `0b695f4a590cb10a36408fafe7fe905bf2c6ddf0`
- Modified (1):
  - `README.md`
- Deleted (15):
  - `evaluation/ragas_evaluation.py`
  - `evaluation/results/manual_eval_20251102_181939.json`
  - `evaluation/results/manual_eval_20251102_185149.json`
  - `evaluation/results/manual_eval_20251102_191426.json`
  - `manual_test.py`
  - `scripts/data_processing/unified_document_processor.py`
  - `scripts/deployment/deploy_production.py`
  - `scripts/evaluation/__init__.py`
  - `scripts/evaluation/test_hybrid_search.py`
  - `scripts/evaluation/validate_hybrid.py`
  - `src/core/logger.py`
  - `tests/test_api_caching.py`
  - `tests/test_caching.py`
  - `tests/test_embedding_cache.py`
  - `tests/test_qa_caching.py`

#### `ac6845ee` refactor: one clear way to run each step; fix broken entry points

- Full hash: `ac6845ee0a58c80e2424386e6613d61039f07e9c`
- Modified (6):
  - `pyproject.toml`
  - `requirements.txt`
  - `scripts/data_processing/embed.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/deployment/build_bm25_index.py`
  - `ui/streamlit/app.py`

#### `ce4164b6` refactor: one simple retrieval path (search, qa, API routes)

- Full hash: `ce4164b647c9f5a49d7c72094495c4ae191f2220`
- Modified (10):
  - `evaluation/manual_evaluation.py`
  - `src/api/main.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/domain.py`
  - `src/core/hybrid_search.py`
  - `src/core/qa.py`
  - `src/core/search.py`
  - `tests/test_multilingual.py`

#### `77e2237c` refactor: remove dead config/domain code and import-time logging; add retrieval asserts

- Full hash: `77e2237cac273504c413a3ce003d60bf4395a15f`
- Added (1):
  - `tests/unit/test_retrieval_basics.py`
- Modified (3):
  - `src/core/config.py`
  - `src/core/domain.py`
  - `src/core/io.py`

### 2026-11-09

**Current: PageProof 2.0.** Recorded repository work; see the commit and file details below.

- Commits: **4**
- File events: modified 4
- Areas touched: `README.md`

#### `fc271214` docs: add plain-English project overview

- Full hash: `fc2712145275aa354bddca3346c89997dc459627`
- Modified (1):
  - `README.md`

#### `1e519764` docs: add clear project summary before full technical README

- Full hash: `1e5197641fa40696ddbfb20461eee7c0adcdd90b`
- Modified (1):
  - `README.md`

#### `c143d855` docs: replace summary questions with simple paragraphs

- Full hash: `c143d855a73a2c977c01c6aef2e38d15f55334f0`
- Modified (1):
  - `README.md`

#### `c85e0271` docs: position multilingual tender RAG as privacy-first with accurate runtime scope

- Full hash: `c85e02710a64f53e052e970fc3d395c7228c7dbb`
- Modified (1):
  - `README.md`

### 2026-11-10

**Current: PageProof 2.0.** Rebuilt the environment on Python 3.12 after Windows Smart App Control blocked unsigned binaries, matched Qdrant server and client (1.20), and fixed the Jina v3 loading errors (sentence-transformers 5.x cache_dir clash, missing einops).

- Commits: **1**
- File events: modified 3, deleted 5
- Areas touched: `docker-compose.yml`, `docs`, `PROJECT_DOCUMENTATION.md`, `requirements.txt`, `src`

#### `a85163a4` fix: match Qdrant server and client (1.20) and use query_points

- Full hash: `a85163a4928de53c6c3fd3d8fad42084e8c67b27`
- Modified (3):
  - `docker-compose.yml`
  - `requirements.txt`
  - `src/core/search.py`
- Deleted (5):
  - `PROJECT_DOCUMENTATION.md`
  - `docs/PROJECT_1_TENDER_RAG_2_0.pdf`
  - `docs/architecture/current_system_diagram.png`
  - `docs/planning/portfolio_two_projects_roadmap.png`
  - `docs/planning/project2_privacy_first_agentic_rag_roadmap.pdf`

### 2026-11-11

**Current: PageProof 2.0.** Started the corpus from zero (one folder per tender, safe unzip, tender metadata finally attached), made BGE-M3 the default embedder, added parallel read/OCR workers, a saved-chunk file so OCR runs once, three full collections (BGE-M3, Qwen3-0.6B, Jina v3, 32,370 points each after fixing a bug that overwrote 4.7% of chunks), resumable GPU indexing, and a 48-question German/English evaluation set with a retrieval check. Made main the only branch (old lines kept as tags), and wrote the next steps, the README plan and the Advanced RAG 2.0 backlog into NEXT_STEPS.md.

- Commits: **23**
- File events: added 28, modified 58, deleted 1
- Areas touched: `.gitignore`, `docs`, `evaluation`, `NEXT_STEPS.md`, `README.md`, `requirements.txt`, `scripts`, `src`, `tests`, `WORK_LOG.md`

#### `6906303c` feat: start the corpus from zero with one folder per tender and a swappable embedder

- Full hash: `6906303c516c867ca0d473da6a3029ad4b8c8db5`
- Added (1):
  - `tests/unit/test_ingest_safety.py`
- Modified (10):
  - `.gitignore`
  - `requirements.txt`
  - `scripts/data_processing/embed.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/deployment/build_bm25_index.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/search.py`

#### `e2769f1b` fix: tender metadata was never attached to chunks (DTAD-ID column not normalized)

- Full hash: `e2769f1ba5c48d006ac6d990bc94c24f07fd7c37`
- Modified (2):
  - `src/core/io.py`
  - `tests/unit/test_ingest_safety.py`

#### `d3011e71` feat: profile_corpus.py counts pages and pages needing OCR per tender

- Full hash: `d3011e715d00e2b05da02231085982fab6118581`
- Added (1):
  - `scripts/data_processing/profile_corpus.py`

#### `da9f9d8b` fix: BM25 path property was missing; tender-id queries stay inside that tender; no emoji in console output

- Full hash: `da9f9d8b652a1fcad60c75d8285813d0e2edf1db`
- Modified (6):
  - `scripts/deployment/build_bm25_index.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/index.py`
  - `src/core/search.py`
  - `tests/unit/test_retrieval_basics.py`

#### `f6923dab` feat: 10 draft mini questions and a deterministic retrieval check

- Full hash: `f6923dab536da00e1e70c4a629fc76e2691a8ab2`
- Added (3):
  - `evaluation/datasets/mini_questions.json`
  - `evaluation/results/mini_mini_bge-m3.json`
  - `evaluation/run_mini_eval.py`

#### `d2a5cf0c` docs: update WORK_LOG and NEXT_STEPS for the from-zero rebuild

- Full hash: `d2a5cf0cff0baf058689de6693f4621d0a7cd5ad`
- Added (7):
  - `NEXT_STEPS.md`
  - `WORK_LOG.md`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `scripts/project_tracking/dashboard_assets/base.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.js`
  - `scripts/project_tracking/dashboard_assets/tokens.css`

#### `f39237db` feat: parallel read/OCR/chunk workers and a three-way embedder comparison

- Full hash: `f39237db90b0f77ca4d47c9b354b2c0a2fb42ee2`
- Added (6):
  - `evaluation/compare_embedders.py`
  - `evaluation/make_checklist.py`
  - `evaluation/results/mini_mini_jina-v3.json`
  - `evaluation/results/mini_mini_qwen3-0.6b.json`
  - `src/core/chunking.py`
  - `src/core/prepare.py`
- Modified (4):
  - `NEXT_STEPS.md`
  - `scripts/data_processing/embed.py`
  - `src/core/index.py`
  - `tests/unit/test_ingest_safety.py`

#### `67bd5848` docs: refresh WORK_LOG

- Full hash: `67bd58489dd045a5c47c1353e6464a5409822b85`
- Modified (1):
  - `WORK_LOG.md`

#### `67dc8b78` feat: verify_questions.py opens each evidence PDF at its page and records yes/no

- Full hash: `67dc8b78b6d273505fb539ca0ebf4a05cc5830c9`
- Added (1):
  - `evaluation/verify_questions.py`

#### `f25dd8e2` fix: identical files in different tenders no longer overwrite each other

- Full hash: `f25dd8e2bd0820cadfc9bf3b83b7b9bd92e32570`
- Added (6):
  - `evaluation/generate_questions.py`
  - `evaluation/run_eval.py`
  - `evaluation/verify_mini.md`
  - `scripts/data_processing/build_collections.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `src/core/embedder_presets.py`
- Modified (9):
  - `NEXT_STEPS.md`
  - `evaluation/compare_embedders.py`
  - `evaluation/datasets/mini_questions.json`
  - `scripts/data_processing/embed.py`
  - `src/core/config.py`
  - `src/core/index.py`
  - `src/core/prepare.py`
  - `tests/unit/test_ingest_safety.py`
  - `tests/unit/test_retrieval_basics.py`
- Deleted (1):
  - `evaluation/run_mini_eval.py`

#### `184d4205` fix: stop at the first CUDA error and keep Windows awake during long jobs

- Full hash: `184d420591c27582a884da94621c55c15221ae8c`
- Added (1):
  - `src/core/awake.py`
- Modified (5):
  - `scripts/data_processing/build_collections.py`
  - `scripts/data_processing/embed.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/core/index.py`

#### `9fb5f95b` fix: resumable indexing, smaller batches for Qwen3/Jina, automatic retries

- Full hash: `9fb5f95baf8d85a3bc8143758a94912b73c7c789`
- Modified (4):
  - `scripts/data_processing/build_collections.py`
  - `scripts/data_processing/embed.py`
  - `src/core/embedder_presets.py`
  - `src/core/index.py`

#### `6a796563` feat: 48-question German/English evaluation set (24 base questions, dev/test split)

- Full hash: `6a796563f0aef3493869e7b70706900d225a53d9`
- Added (1):
  - `evaluation/datasets/g_de_en_48.json`
- Modified (1):
  - `scripts/project_tracking/build_progress_dashboard.py`

#### `d75e1f96` docs: refresh WORK_LOG

- Full hash: `d75e1f968d02e971e3fa01c3c278d98807198844`
- Modified (1):
  - `WORK_LOG.md`

#### `620fed14` feat: verify_questions.py checks German/English pairs, can correct or drop a question

- Full hash: `620fed1403fd956942033c88d5a318f5928a048f`
- Modified (2):
  - `evaluation/run_eval.py`
  - `evaluation/verify_questions.py`

#### `7eafa464` docs: NEXT_STEPS records the state at the end of 11 Nov and the order of the next steps

- Full hash: `7eafa464b8033c63faf453dc6affb6197145042e`
- Modified (1):
  - `NEXT_STEPS.md`

#### `16f65a03` docs: refresh WORK_LOG

- Full hash: `16f65a036425b8effe1ffa8e235c2f3843cb5c49`
- Modified (1):
  - `WORK_LOG.md`

#### `a9b26e02` docs: README resume section, reference v1.3, and the Advanced RAG 2.0 backlog

- Full hash: `a9b26e025bff7fa5ac4374b2dbc62a24b5f761e1`
- Added (1):
  - `docs/img/one_page.svg`
- Modified (3):
  - `NEXT_STEPS.md`
  - `README.md`
  - `docs/TENDER_RAG_REFERENCE.md`

#### `ae81f73c` docs: refresh WORK_LOG

- Full hash: `ae81f73c525b1c111fbd47869aa80294479f7b84`
- Modified (1):
  - `WORK_LOG.md`

#### `4801971d` Merge origin/main (README project summary) into refactor/simplify

- Full hash: `4801971d5d00be492d1178259c5d334bd344bde9`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `9728e1e8` docs: main is now the only branch; old lines are kept as tags

- Full hash: `9728e1e8e1eefe9272a9f455352908a665c01411`
- Modified (3):
  - `NEXT_STEPS.md`
  - `WORK_LOG.md`
  - `docs/TENDER_RAG_REFERENCE.md`

#### `f9d2c118` docs: refresh WORK_LOG after the commit messages were cleaned

- Full hash: `f9d2c11883f3ab93fb32b93a1cdf23c3bb1abb0b`
- Modified (1):
  - `WORK_LOG.md`

#### `c596b3ed` docs: end-of-day to-do list (push, verify, Phase C, README plan) and work log note

- Full hash: `c596b3ed1d8a8d1495bce52793a694dde5f043ea`
- Modified (3):
  - `NEXT_STEPS.md`
  - `WORK_LOG.md`
  - `scripts/project_tracking/build_progress_dashboard.py`

### 2026-11-19

**Current: PageProof 2.0.** Recorded repository work; see the commit and file details below.

- Commits: **1**
- File events: modified 1
- Areas touched: `README.md`

#### `48f676f3` Clarify evaluation evidence and dataset provenance

- Full hash: `48f676f34aa5809872032ed497995e12c9cf6b71`
- Modified (1):
  - `README.md`

### 2026-12-06

**Current: PageProof 2.0.** Reviewed the whole repository and set the RAG 2.0 plan: four tasks plus a reliability pack (reproducible result files, failure-stage log, abstention test, citation check, CI gate, latency), found that the evaluation skips the reranker and that the candidate pool equals the final count, and found that only PDFs are indexed (GAEB, Word and Excel files are not). Plan and two-video outline are in NEXT_STEPS.md. Then built most of it: candidate pool fixed (search 100, rerank, then cut); one shared answer() for API, UI and evaluation, with a refusal gate on the reranker score and whole-chunk context packing (the UI had never answered from search hits because it compared an RRF score with 0.35); run_eval.py can measure the real pipeline with settings, git commit and latency in every result; new run_answers.py (answer match, citation check, abstention, failure stage, latency per stage), make_results.py (RESULTS.md and a numbers sheet) and check_regression.py; Word, Excel and GAEB .x83 readers (11,561 new chunks) and copy_collection.py for a _v2 index; BM25 character n-grams option for German compounds; no default API key, per-client rate limit, /health checks Qdrant; GitHub Actions CI (ruff + unit tests); README rewritten; v1 evaluation report archived; two Video A drafts rendered locally (not in Git). Renamed the project PageProof, with a horizontal 30 s video in the README. Moved everything from Streamlit to FastAPI: web app in ui/web (upload of PDF, Word, Excel and GAEB, streamed answers with source cards, scope selector, speed panel), uploads index, answer cache, request queue, API key and rate limit; measured load (about 0.4 answers per second on the shared 8 GB GPU, p95 about 24 s at 8 users), prompt-cache effect (small) and robustness (typos and very long questions hurt most). Audited the chunk text and found the only cleaning was strip(): 27% of chunks had words split at the line end, 27% dot or underscore leaders, 14% page-number lines, 3% symbol-font glyphs. Added clean_text (joins split words, fixes ligatures and odd spaces, drops control characters, leaders and page lines; 9% fewer characters, split words 8,597 to 1,249) applied when chunks are embedded, so OCR does not run again; the cleaned index is not built yet and needs the verified questions to measure. Query embedder now loads in half precision (about 1.1 GB instead of 2.2 GB of GPU memory). Gentle GPU mode for indexing: half-precision embedder, batch 16, token cap 768, no cache flush per call, a 1 s rest per 64 chunks (640 real chunks: peak GPU memory 2.9 GB to 1.4 GB, average utilisation 61% to 51% at the same speed; without the rest 48 chunks/s at 89%). Repo check found and fixed: the reranker blend added the raw search score, which for a keyword-only hit is a BM25 score above 10, so keyword hits drowned the reranker (now a rank-based score: dev page recall@5 65% to 75%, MRR 0.38 to 0.46, German no longer hurt; scope 'all' also stopped refusing questions about uploaded files); Qdrant Docker healthcheck could never pass (no curl in the image); localhost replaced by 127.0.0.1 in the Qdrant and Ollama fallback URLs; Word, Excel and GAEB text was not cleaned; deprecated fitz import and autocast removed; live-server scripts that ran at import and needed a default API key moved out of tests/ to scripts/manual_checks; a flaky cache test on the 15 ms Windows clock fixed. README now shows the 30-second video inline as a GIF (GitHub does not play a repo MP4 inside a README), with the MP4 linked for sound.

- Commits: **11**
- File events: added 36, modified 64, deleted 2, renamed 4
- Areas touched: `.dockerignore`, `.github`, `.gitignore`, `docker-compose.yml`, `Dockerfile`, `docs`, `evaluation`, `NEXT_STEPS.md`, `README.md`, `requirements.txt`, `scripts`, `src`, `tests`, `ui`, `WORK_LOG.md`

#### `61b6fb7e` PageProof 2.0: shared answer pipeline, measurable evaluation, more file types

- Full hash: `61b6fb7ec96c5883605292273eb4108c234c702b`
- Added (14):
  - `.github/workflows/ci.yml`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/check_regression.py`
  - `evaluation/make_results.py`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-off.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v2_rerank-on.json`
  - `evaluation/run_answers.py`
  - `scripts/data_processing/copy_collection.py`
  - `src/core/formats.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_formats.py`
- Modified (25):
  - `.gitignore`
  - `NEXT_STEPS.md`
  - `README.md`
  - `docs/TENDER_RAG_REFERENCE.md`
  - `docs/img/one_page.svg`
  - `docs/img/p1_p2_link.svg`
  - `evaluation/datasets/SAMPLE_QUERIES.md`
  - `evaluation/run_eval.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/api/__init__.py`
  - `src/api/main.py`
  - `src/api/models/responses.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/prepare.py`
  - `src/core/qa.py`
  - `src/core/search.py`
  - `tests/test_api.py`
  - `tests/test_multilingual.py`
  - `tests/unit/test_retrieval_basics.py`
  - `ui/streamlit/app.py`
- Renamed (2):
  - `evaluation/EVALUATION_REPORT.md` -> `docs/archive/EVALUATION_REPORT_v1.md`
  - `evaluation/manual_evaluation.py` -> `docs/archive/manual_evaluation_v1.py`

#### `23874ea8` docs: refresh WORK_LOG after PageProof 2.0 commit

- Full hash: `23874ea8a0f983e6f9df6b90dc574d51ebe7ae07`
- Modified (1):
  - `WORK_LOG.md`

#### `128626a8` Merge origin/main (GitHub-side README edit); the new PageProof README replaces that section

- Full hash: `128626a8b5af36201c6d2aba0d2ff6fa005f37a4`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `51c43161` evaluation: checklist generator for hand-checking question pairs (PDF path and page, metadata row, index text)

- Full hash: `51c43161612aeffc2b7c7a927e220a37f18825ba`
- Modified (2):
  - `.gitignore`
  - `evaluation/make_checklist.py`
- Deleted (1):
  - `evaluation/verify_mini.md`

#### `bd892725` PageProof web app on FastAPI: upload, streaming, caching, load and robustness tests

- Full hash: `bd892725d2e462087c94ffa0d955fc16ae111111`
- Added (20):
  - `.dockerignore`
  - `Dockerfile`
  - `evaluation/load_test.py`
  - `evaluation/measure_prompt_cache.py`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-off_dual-off.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on_dual-off.json`
  - `evaluation/results/load_laptop.json`
  - `evaluation/results/robustness_g_de_en_48_dev_tender_bge-m3_v1.json`
  - `evaluation/results/robustness_g_de_en_48_dev_tender_bge-m3_v1_ng5.json`
  - `evaluation/run_robustness.py`
  - `src/api/common.py`
  - `src/api/routes/documents.py`
  - `src/core/cache.py`
  - `src/core/uploads.py`
  - `tests/unit/test_serving.py`
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/base.css`
  - `ui/web/index.html`
  - `ui/web/tokens.css`
- Modified (16):
  - `NEXT_STEPS.md`
  - `README.md`
  - `docker-compose.yml`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/make_results.py`
  - `requirements.txt`
  - `src/api/main.py`
  - `src/api/models/requests.py`
  - `src/api/models/responses.py`
  - `src/api/routes/chat.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/qa.py`
  - `src/core/search.py`
  - `tests/unit/test_retrieval_basics.py`
- Deleted (1):
  - `ui/streamlit/app.py`

#### `b2b24e77` Text cleaning for extracted PDF text (split words, ligatures, leaders, page lines); query embedder in half precision

- Full hash: `b2b24e7719d0fdcaa84c375f837e7efcfc5c4588`
- Added (1):
  - `tests/unit/test_clean_text.py`
- Modified (4):
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/search.py`

#### `55ddaf96` docs: refresh WORK_LOG

- Full hash: `55ddaf961916f909b897a40dbef6c5a7f3944b54`
- Modified (1):
  - `WORK_LOG.md`

#### `34fb71f6` Fix reranker blend (raw BM25 score swamped the reranker), gentle GPU mode for indexing, healthcheck, localhost URLs, cleaning for Word/Excel/GAEB, move live-server scripts out of tests

- Full hash: `34fb71f646acc1ac639b0a284abc61e8f7a4e81e`
- Added (1):
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rank-blend.json`
- Modified (11):
  - `docker-compose.yml`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/core/config.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/prepare.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_serving.py`
- Renamed (2):
  - `tests/test_api.py` -> `scripts/manual_checks/check_api.py`
  - `tests/test_multilingual.py` -> `scripts/manual_checks/check_multilingual.py`

#### `036524f3` docs: refresh WORK_LOG

- Full hash: `036524f380b4276748f7b6755791b9fcfd58f264`
- Modified (1):
  - `WORK_LOG.md`

#### `ab2a3e00` README: 30-second video plays inline (GIF), MP4 with sound linked

- Full hash: `ab2a3e009bfd63f279c53d86aef3926b8878dbcb`
- Modified (1):
  - `README.md`

#### `e3b78456` docs: refresh WORK_LOG

- Full hash: `e3b78456a4c0109164b75deb017fa28976f61fbf`
- Modified (2):
  - `WORK_LOG.md`
  - `scripts/project_tracking/build_progress_dashboard.py`

### 2026-12-24

**Current: PageProof 2.0.** 32 dev questions checked by hand; scorer, answer language and the 'database down looks like not found' bug fixed; gemma3:4b made the default. Clean-up of old code and documents. On the branch feature/checked-citations: file and page in a citation are written by code, a click opens the PDF with the passage marked, deadlines are read at indexing and answered by code, comparisons search each tender separately, qa.py split into retrieval, llm, citations and facts, a second model call checks the quote, planted links are removed. Dev result: 18 of 28 right (12 before); after the scorer accepted other correct wordings for two question pairs, 21 of 28 (15 before), 4 of 4 trick questions refused, 1 wrongly refused, 4.5 s per answer (3.2 s before). All 6 extra right answers are deadline questions; the model itself still gets 13 of 20. Cleaning empty lines and dots out of the passages was tried and dropped: no gain, weaker refusals. Checked the 16 test questions by hand and ran the sealed test once: 8 of 14 right, 2 of 2 trick questions refused, 2 wrongly refused, right page in the top 5 for 90%; deadlines by code 4 of 4, the model 4 of 10.

- Commits: **33**
- File events: added 24, modified 160, deleted 7, renamed 2
- Areas touched: `.gitignore`, `docker-compose.yml`, `docs`, `evaluation`, `NEXT_STEPS.md`, `pyproject.toml`, `README.md`, `scripts`, `src`, `tests`, `ui`, `WORK_LOG.md`

#### `4274716b` Verified dev questions (32), measured results, gemma3:4b as default model, citation parser reads several pages, file name only in citations

- Full hash: `4274716b7f34e6d149f480a25fff4b7dbc8c8ca3`
- Added (2):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen2.5-1.5b.json`
- Modified (15):
  - `README.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/datasets/g_de_en_48.json`
  - `evaluation/make_results.py`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-off.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-off_dual-off.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on_dual-off.json`
  - `evaluation/run_answers.py`
  - `src/core/config.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_serving.py`
- Deleted (1):
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v2_rerank-on.json`
- Renamed (1):
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rank-blend.json` -> `evaluation/results/g_de_en_48_dev_tender_bge-m3_v2_rerank-on_dual-off.json`

#### `143266e4` Fix question language (quoted German titles made English questions German), answer in the question's language, scorer accepts either language and one spelling per date or number; compose starts Qdrant without an API key

- Full hash: `143266e42bbc31b24103313b22759e369541d3a9`
- Modified (4):
  - `docker-compose.yml`
  - `evaluation/run_answers.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`

#### `84dc3352` A database outage is an error, not 'not found in the documents'

- Full hash: `84dc3352870ce0136784a358a6cd69981697e7c4`
- Modified (3):
  - `src/api/routes/documents.py`
  - `src/core/search.py`
  - `tests/unit/test_answer_logic.py`

#### `23a79d7f` Prompt no longer suggests a file name the model copied into citations; count invented citations; short plan with true status

- Full hash: `23a79d7f820f3a4e05dc647efad07ea2e9bdb967`
- Added (1):
  - `docs/archive/NEXT_STEPS_until_2026-12-06.md`
- Modified (8):
  - `NEXT_STEPS.md`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen2.5-1.5b.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-off.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on.json`
  - `evaluation/run_answers.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`

#### `97353f77` Results of 24 Dec: right page in top 5 80%, right page cited 45%, no invented citations

- Full hash: `97353f77941e3b129874c2ea9a25f47208214f81`
- Modified (7):
  - `NEXT_STEPS.md`
  - `README.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen2.5-1.5b.json`
  - `src/core/config.py`

#### `d5c9f42a` Clean-up: remove the duplicate OCR indexing path, old query lists and ignored API options; a damaged PDF is reported instead of read as empty; keyword search returns text

- Full hash: `d5c9f42a693005e683228f8dfff306fe193cef53`
- Modified (7):
  - `scripts/data_processing/embed.py`
  - `src/api/models/requests.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/search.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/search.py`
- Deleted (2):
  - `evaluation/datasets/SAMPLE_QUERIES.md`
  - `evaluation/datasets/TEST_QUERIES.md`
- Renamed (1):
  - `docs/TENDER_RAG_REFERENCE.md` -> `docs/archive/TENDER_RAG_REFERENCE.md`

#### `efa35d3e` Citations checked by code, quote marked in the PDF, key dates read at indexing, questions routed (dates, comparisons, search); qa.py split into retrieval, llm and citations

- Full hash: `efa35d3e56cf54174cc8c5bc0f482ed9767d9b1f`
- Added (7):
  - `scripts/data_processing/extract_facts.py`
  - `src/core/citations.py`
  - `src/core/facts.py`
  - `src/core/llm.py`
  - `src/core/retrieval.py`
  - `src/core/textmatch.py`
  - `tests/unit/test_citations.py`
- Modified (15):
  - `evaluation/measure_prompt_cache.py`
  - `evaluation/run_answers.py`
  - `evaluation/run_eval.py`
  - `evaluation/run_robustness.py`
  - `src/api/models/responses.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/documents.py`
  - `src/core/config.py`
  - `src/core/qa.py`
  - `src/core/search.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_retrieval_basics.py`
  - `tests/unit/test_serving.py`
  - `ui/web/app.css`
  - `ui/web/app.js`

#### `2031cc0f` Pure deadline questions are answered by code from the stored facts; the scorer requires the later tender to be named in a comparison

- Full hash: `2031cc0f38fbb2f9ca546074e7dc148497230a01`
- Modified (4):
  - `evaluation/run_answers.py`
  - `src/core/facts.py`
  - `src/core/retrieval.py`
  - `tests/unit/test_answer_logic.py`

#### `8b29c35b` README and plan: key dates, checked citations, highlighting

- Full hash: `8b29c35bcdfe8942f5c3fdf254c644de9e526280`
- Modified (2):
  - `NEXT_STEPS.md`
  - `README.md`

#### `2dd2dc53` Answers in a fixed JSON form, a second call checks that the quote answers the question; planted links never reach the reader; deadline questions wired to the stored facts

- Full hash: `2dd2dc53eceb1dbb57de2ed2c33bfb349b1fc88e`
- Added (3):
  - `evaluation/run_injection.py`
  - `src/core/guard.py`
  - `tests/unit/test_guard.py`
- Modified (10):
  - `README.md`
  - `src/api/models/responses.py`
  - `src/core/cache.py`
  - `src/core/citations.py`
  - `src/core/llm.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_citations.py`
  - `tests/unit/test_serving.py`
  - `ui/web/app.js`

#### `45fe92bd` Results of the new version on the 32 dev questions, README, plan and work log

- Full hash: `45fe92bd0ec68e28ee009938b0baaf3ec0554f9c`
- Modified (8):
  - `NEXT_STEPS.md`
  - `README.md`
  - `WORK_LOG.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen2.5-1.5b.json`
  - `scripts/project_tracking/build_progress_dashboard.py`

#### `64781fe5` README: do not recommend qwen2.5:1.5b any more

- Full hash: `64781fe5e0d5dad0e4e1f713823189637978ebb1`
- Modified (1):
  - `README.md`

#### `86954e09` Model notes in the settings match the new results

- Full hash: `86954e09bbad83d33aab504beccff80ed63c162f`
- Modified (1):
  - `src/core/config.py`

#### `d30082cd` Merge feature/checked-citations: checked citations, highlighting in the PDF, deadlines answered by code

- Full hash: `d30082cd83e7a1ca07c6e8fa0e706a4560249380`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `a076f549` A citation opens the right tender's file when two tenders use the same file name; merge ticked in the plan

- Full hash: `a076f5496f0a69dc04d3bb20da153a0ca110eaa2`
- Modified (2):
  - `NEXT_STEPS.md`
  - `ui/web/app.js`

#### `46b49d32` Scorer accepts other correct wordings for two dev question pairs; recorded answers scored again, results and texts updated

- Full hash: `46b49d32bcaea66a4f01d48055b671f1133dbe24`
- Modified (12):
  - `NEXT_STEPS.md`
  - `README.md`
  - `WORK_LOG.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/datasets/g_de_en_48.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen2.5-1.5b.json`
  - `evaluation/run_answers.py`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/core/config.py`
  - `tests/unit/test_answer_logic.py`

#### `9c069d75` Test questions (16) checked by hand, before the sealed test run

- Full hash: `9c069d75f83c0e69e93d894351adbf509c566647`
- Modified (1):
  - `evaluation/datasets/g_de_en_48.json`

#### `84430dc1` Sealed test, run once: 8 of 14 right, both trick questions refused; results, README, plan and work log

- Full hash: `84430dc134388a40f68113c87ae802e39761451c`
- Added (2):
  - `evaluation/results/answers_g_de_en_48_test_gemma3-4b.json`
  - `evaluation/results/g_de_en_48_test_tender_bge-m3_v1_rerank-on.json`
- Modified (7):
  - `NEXT_STEPS.md`
  - `README.md`
  - `WORK_LOG.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_rerank-on.json`
  - `scripts/project_tracking/build_progress_dashboard.py`

#### `e1a5b197` Version 2.0.0: README without the video until it is final, private planning notes no longer in the repository

- Full hash: `e1a5b19704b5bea2c7baa7c74d6014d850c33ad4`
- Refs: `tag: v2.0`
- Modified (7):
  - `.gitignore`
  - `NEXT_STEPS.md`
  - `README.md`
  - `WORK_LOG.md`
  - `pyproject.toml`
  - `scripts/project_tracking/build_progress_dashboard.py`
  - `src/api/main.py`
- Deleted (2):
  - `docs/archive/NEXT_STEPS_until_2026-12-06.md`
  - `docs/archive/TENDER_RAG_REFERENCE.md`

#### `a2bc9053` Issuer, title, place and procedure answered by code from the tender table; English questions reranked with their German translation

- Full hash: `a2bc90536ee11f48e0ffa2ab57a671df2ddf4cde`
- Added (2):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b_v21-code.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_v21-code.json`
- Modified (5):
  - `src/core/facts.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_citations.py`

#### `d0dd4fef` Questions about how a tender ended (winner, excluded bidders, bids received, final cost) are refused by code for the tender library

- Full hash: `d0dd4fef0ef1740307c3566660408f265c5cefec`
- Modified (6):
  - `evaluation/run_answers.py`
  - `src/core/guard.py`
  - `src/core/qa.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_guard.py`
  - `ui/web/app.js`

#### `1e777deb` Web app redesigned for people who work with tenders: tender list, tender page with key dates, proof shown beside the answer

- Full hash: `1e777deb9bd4be7fd4bb1bfc5b8bcc7231a16c57`
- Added (3):
  - `src/api/routes/tenders.py`
  - `src/core/tenders.py`
  - `tests/unit/test_tenders.py`
- Modified (6):
  - `src/api/main.py`
  - `src/api/routes/documents.py`
  - `src/core/textmatch.py`
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/index.html`
- Deleted (2):
  - `ui/web/base.css`
  - `ui/web/tokens.css`

#### `952945ed` Merge v2.1 work into the web app branch

- Full hash: `952945ed4d4a9a8618860130dcdf0a878a36614a`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `f865d5ef` Practice results of the current v2.1 code

- Full hash: `f865d5efb7a3f814c182ea4b952be595b5425267`
- Modified (1):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b_v21-code.json`

#### `78295a0f` Web app: zoom, yellow only for proven quotes, room for page turning in the rate limit

- Full hash: `78295a0f7e4d908188d5c503945457836463bf79`
- Modified (4):
  - `src/api/security.py`
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/index.html`

#### `b864f0a1` Deleting a document also closes it

- Full hash: `b864f0a1fae4a77314313c7487bf8218153b00ac`
- Modified (1):
  - `ui/web/app.js`

#### `768da1da` Filters, counts and first or last deadline across all tenders, answered by code from the tender table (not yet called by the answer pipeline)

- Full hash: `768da1dab406b2887b3a55fef542d7bcf61952e9`
- Added (2):
  - `src/core/across.py`
  - `tests/unit/test_across.py`
- Modified (2):
  - `src/core/tenders.py`
  - `ui/web/app.js`

#### `62ad3f44` Keyword search stays inside the named tender, 5 passages in app and evaluation alike, time limit for the model, an outage is no longer scored

- Full hash: `62ad3f44bd509202e5b4591829261b7be8dd9d9a`
- Added (2):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b_v21-fixes.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_v21-fixes.json`
- Modified (9):
  - `README.md`
  - `evaluation/run_answers.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/llm.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `tests/unit/test_retrieval_basics.py`

#### `8076e3b5` Merge branch 'feature/web-ui' into feature/v2.1-facts-and-context

- Full hash: `8076e3b51ce7105d9453aedf7aad260cb5ca12bf`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `b9b0d032` Filters and counts across all tenders connected to the answer pipeline

- Full hash: `b9b0d0324aabb1052bb0a787550e665ffc6937aa`
- Modified (3):
  - `src/core/across.py`
  - `src/core/qa.py`
  - `tests/unit/test_across.py`

#### `36ec2d34` Plan: version 2.1 built and parked, with its known limits

- Full hash: `36ec2d34ff07d5bc9470fe33ed9a3a861fbf884c`
- Modified (1):
  - `NEXT_STEPS.md`

#### `bf3a95cd` Work log refreshed

- Full hash: `bf3a95cdafe7df3f51a19b4f1abd74fb090b13fb`
- Modified (1):
  - `WORK_LOG.md`

#### `0c263f31` RAGBOT_USE_LLM=false: the app works without Ollama, code answers what it can and other questions get the best page

- Full hash: `0c263f317d2a47a9c0df1f1ca46369c448a1980d`
- Modified (7):
  - `README.md`
  - `src/core/citations.py`
  - `src/core/config.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `tests/unit/test_answer_logic.py`
  - `ui/web/app.js`

### 2026-12-25

**Current: PageProof 2.0.** Without Ollama, English questions are translated by a small model and the closest four lines are shown. Wrote 320 harder search questions (by gemma3:4b, not checked by hand) and compared Jina v3, Qwen3-0.6B, BGE-M3 and Snowflake Arctic L v2. The first Arctic result was unfair because only its index held cleaned text; after rebuilding BGE-M3 from cleaned text the full search is a tie (right page first 43% against 41%, in the top 5 65% against 65%), so BGE-M3 stays. Details in docs/EMBEDDING_MODELS.md. Tried four smaller answer models: none beat gemma3:4b. Then a review of the whole repository from five sides (answer code, evaluation, API and web app, newcomer, clean-up) and the fixes: one question at a time on the models, small translation and closest lines when Ollama is down, no answers from another tender, exact page numbers (new index _v4), failed uploads removed, no contact data in API replies, unused files deleted. Found why answers took 10 to 30 s: Ollama also loaded the picture part of gemma3, which overfilled the 8 GB card; the text-only copy answers in about 2 s. Repeated BGE-M3 against Arctic with the answer model: 21 of 28 each on the practice questions, 11 and 10 of 14 on the old test, so BGE-M3 stays. Corrective and agentic RAG looked at and not built. Later the same day: less graphics memory (questions embedded on the processor, half of the reranker in main memory, all models unloaded after 5 minutes without a question; about 5.2 GB in total while answering, nothing from PageProof when idle; still 21 of 28 and 4 of 4, about 0.3 s slower per question). Keyword scores from a word table: 1.4 ms instead of 130 ms, same results. Measured and dropped: an automatic second search in the likely tenders (85 of 160 before and after), asking again after a refusal (3 of 10 new answers right), reranking 20 instead of 40, removing the tender number from the search text (120 and 118 of 160). Built instead: the app offers the likely tenders when nothing is found. New web app layout with list, chat and PDF page in one window. Answers were slower that day (7 to 10 s from the model), with the old code too: the laptop ran in its Silent power plan.

- Commits: **21**
- File events: added 73, modified 163, deleted 34, renamed 2
- Areas touched: `.gitignore`, `docker-compose.yml`, `docs`, `evaluation`, `NEXT_STEPS.md`, `pyproject.toml`, `README.md`, `scripts`, `src`, `tests`, `ui`, `WORK_LOG.md`

#### `e602b22e` Long functions in across.py and index.py split up; same answers on 5,568 questions and the same points for 25 files

- Full hash: `e602b22ef517a12f59a0f9cf66f2f81f7c51c7a7`
- Modified (2):
  - `src/core/across.py`
  - `src/core/index.py`
- Deleted (4):
  - `scripts/project_tracking/dashboard_assets/base.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.js`
  - `scripts/project_tracking/dashboard_assets/tokens.css`
- Renamed (1):
  - `scripts/project_tracking/build_progress_dashboard.py` -> `scripts/project_tracking/build_work_log.py`

#### `582ea403` The second progress dashboard is gone; its script now only writes WORK_LOG.md

- Full hash: `582ea4032d93523506eff7ddaf8033dc4513a37a`
- Modified (3):
  - `.gitignore`
  - `WORK_LOG.md`
  - `scripts/project_tracking/build_work_log.py`

#### `a11d2c11` Without Ollama: English questions are translated by a small model, and the closest lines are shown instead of the first page

- Full hash: `a11d2c11e2898d640aa4c181cd98468b01cdda94`
- Modified (6):
  - `README.md`
  - `src/core/config.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `tests/unit/test_answer_logic.py`
  - `ui/web/app.js`

#### `2654e4ee` Embedding models compared on 320 hard questions: Arctic L v2 ties with BGE-M3, BGE-M3 stays; the story is in docs/EMBEDDING_MODELS.md

- Full hash: `2654e4eeaa1955f61f83c51b2efe931bfd775769`
- Added (12):
  - `docs/EMBEDDING_MODELS.md`
  - `evaluation/datasets/hard_320.json`
  - `evaluation/generate_hard_questions.py`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v3_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v3_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_jina-v3_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_jina-v3_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_qwen3-0.6b_v1_dense.json`
- Modified (8):
  - `README.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/run_eval.py`
  - `scripts/deployment/build_bm25_index.py`
  - `scripts/project_tracking/build_work_log.py`
  - `src/core/embedder_presets.py`
  - `src/core/llm.py`

#### `6da536c5` Work log refreshed

- Full hash: `6da536c5adaaabbd051832b11580286bf14aab21`
- Modified (1):
  - `WORK_LOG.md`

#### `fdef6747` Bugs from the review: one question at a time on the models, small translation and closest lines when Ollama is down, unknown tenders are not answered from others, other dates are not answered with the stored one, true start page of a passage, failed uploads removed, free answer slots, no contact data in the API, Qdrant only on this computer

- Full hash: `fdef67473750318cb28150edcd3f66bf3d6839be`
- Added (1):
  - `tests/unit/test_reliability.py`
- Modified (26):
  - `docker-compose.yml`
  - `evaluation/check_regression.py`
  - `evaluation/make_results.py`
  - `evaluation/run_answers.py`
  - `evaluation/run_eval.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `scripts/deployment/build_bm25_index.py`
  - `src/api/common.py`
  - `src/api/main.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/documents.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/chunking.py`
  - `src/core/citations.py`
  - `src/core/embedder_presets.py`
  - `src/core/facts.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `src/core/tenders.py`
  - `src/core/uploads.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_tenders.py`
  - `ui/web/app.js`
- Deleted (10):
  - `docs/img/change_loop.svg`
  - `docs/img/data_split.svg`
  - `docs/img/defects_by_stage.svg`
  - `docs/img/failure_funnel.svg`
  - `docs/img/hours.svg`
  - `docs/img/one_page.svg`
  - `docs/img/p1_p2_link.svg`
  - `docs/img/roadmap.svg`
  - `docs/img/timeline.svg`
  - `tests/test_id_lookup.py`

#### `4336d557` Clean-up: unused scripts, images and health routes removed; contact data taken out of the question file

- Full hash: `4336d5579333547265e4efa09249fb1e9cc9a289`
- Modified (7):
  - `evaluation/datasets/hard_320.json`
  - `evaluation/generate_hard_questions.py`
  - `scripts/deployment/build_bm25_index.py`
  - `scripts/manual_checks/check_api.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/search.py`
  - `src/core/io.py`
- Deleted (2):
  - `docs/archive/manual_evaluation_v1.py`
  - `scripts/manual_checks/check_multilingual.py`

#### `d2a98fae` gemma3 without its picture part: answers in 2 to 3 s instead of 10 to 30 on an 8 GB card; pages no longer glued together

- Full hash: `d2a98fae8729ed08cada735d22fa3802a51f9d88`
- Added (1):
  - `scripts/deployment/text_only_model.py`
- Modified (8):
  - `NEXT_STEPS.md`
  - `README.md`
  - `docs/EMBEDDING_MODELS.md`
  - `evaluation/generate_questions.py`
  - `evaluation/make_results.py`
  - `src/core/chunking.py`
  - `src/core/config.py`
  - `tests/unit/test_reliability.py`

#### `4499998c` Pipeline diagrams show today's system

- Full hash: `4499998c7acad7b11f49440590870b1df7a07595`
- Modified (2):
  - `docs/img/pipeline_offline.svg`
  - `docs/img/pipeline_online.svg`

#### `f832f4cc` Default index _v4: cleaned text and exact page numbers. Arctic and BGE-M3 compared again with it, with and without the answer model

- Full hash: `f832f4ccbf238780ca20ca1ac0bf6d1250a1f1a2`
- Added (10):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_after-v2.0_arctic-l-v2.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_dev_granite4-1b-h_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen3.5-2b_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_test_gemma3-text-4b_after-v2.0_arctic-l-v2.json`
  - `evaluation/results/answers_g_de_en_48_test_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v4_dense.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v4_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v4_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v4_pipeline.json`
- Modified (8):
  - `evaluation/compare_embedders.py`
  - `evaluation/make_results.py`
  - `evaluation/run_eval.py`
  - `scripts/data_processing/build_collections.py`
  - `src/core/config.py`
  - `src/core/embedder_presets.py`
  - `src/core/facts.py`
  - `tests/unit/test_reliability.py`

#### `1c92cec9` BGE-M3 stays after the comparison with the answer model; plan, results and model notes up to date

- Full hash: `1c92cec96b651885b93efbe1ae67ccf7975a462d`
- Modified (7):
  - `NEXT_STEPS.md`
  - `docs/EMBEDDING_MODELS.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_test_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `scripts/project_tracking/build_work_log.py`

#### `fcc721fb` Work log refreshed

- Full hash: `fcc721fbc1fe42d034a4a4e17a589bc84d087eff`
- Modified (1):
  - `WORK_LOG.md`

#### `74bd4a7c` Less graphics memory: questions embedded on the processor, half of the reranker in main memory, models unloaded after 5 idle minutes; faster keyword scores

- Full hash: `74bd4a7c9c785073cafb9ea46eceacfaef5d7e5d`
- Modified (10):
  - `src/api/routes/chat.py`
  - `src/core/__init__.py`
  - `src/core/config.py`
  - `src/core/hybrid_search.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `src/core/uploads.py`
  - `tests/unit/test_reliability.py`
  - `tests/unit/test_retrieval_basics.py`

#### `fc21b67d` New web app layout: tenders, chat and PDF page in one window, Stop button, likely tenders offered when nothing is found, dark mode, phone

- Full hash: `fc21b67d6b6da3a1ee4a636be2c72473d30a11a6`
- Modified (3):
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/index.html`

#### `06260cc1` Results with less graphics memory: same answers; second search and retry measured and not built

- Full hash: `06260cc1f8c4a8d25045b6e7ab1ea13ebc81e01e`
- Added (3):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_less-gpu.json`
  - `evaluation/results/hard_320_all_tender_bge-m3_v4_light_rr20.json`
  - `evaluation/results/hard_320_all_tender_bge-m3_v4_light_rr40.json`
- Modified (5):
  - `NEXT_STEPS.md`
  - `docs/EMBEDDING_MODELS.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `scripts/project_tracking/build_work_log.py`

#### `bbe18a08` Work log refreshed

- Full hash: `bbe18a088ea86088ea02fe8b7bf2f5f35db4360e`
- Modified (1):
  - `WORK_LOG.md`

#### `f2dd9128` Faithfulness and relevance judge, current-index retrieval run, simpler web app layout, screenshots

- Full hash: `f2dd9128b0e320b79b635fa02c9dcf8b786168e4`
- Refs: `tag: archive/v2.1-history`
- Added (5):
  - `docs/img/app_answer.png`
  - `docs/img/app_start.png`
  - `evaluation/judge.py`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v4_current.json`
  - `evaluation/results/judge_all_qwen3.5-2b.json`
- Modified (8):
  - `NEXT_STEPS.md`
  - `WORK_LOG.md`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/make_results.py`
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/index.html`

#### `5c1907d7` PageProof 2.1: tender facts answered by code, new web app, measured quality

- Full hash: `5c1907d747f37e4ea62600399406935c79eaaca3`
- Added (41):
  - `docs/EMBEDDING_MODELS.md`
  - `docs/img/app_answer.png`
  - `docs/img/app_start.png`
  - `evaluation/datasets/hard_320.json`
  - `evaluation/generate_hard_questions.py`
  - `evaluation/judge.py`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b_v21-code.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-4b_v21-fixes.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_after-v2.0_arctic-l-v2.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_less-gpu.json`
  - `evaluation/results/answers_g_de_en_48_dev_granite4-1b-h_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_dev_qwen3.5-2b_after-v2.0_bge-m3.json`
  - `evaluation/results/answers_g_de_en_48_test_gemma3-text-4b_after-v2.0_arctic-l-v2.json`
  - `evaluation/results/answers_g_de_en_48_test_gemma3-text-4b_after-v2.0_bge-m3.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_v21-code.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v1_v21-fixes.json`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v4_current.json`
  - `evaluation/results/hard_320_all_tender_bge-m3_v4_light_rr20.json`
  - `evaluation/results/hard_320_all_tender_bge-m3_v4_light_rr40.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v4_dense.json`
  - `evaluation/results/hard_320_dev_tender_arctic-l-v2_v4_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v3_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v3_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v4_dense.json`
  - `evaluation/results/hard_320_dev_tender_bge-m3_v4_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_jina-v3_v1_dense.json`
  - `evaluation/results/hard_320_dev_tender_jina-v3_v1_pipeline.json`
  - `evaluation/results/hard_320_dev_tender_qwen3-0.6b_v1_dense.json`
  - `evaluation/results/judge_all_qwen3.5-2b.json`
  - `scripts/deployment/text_only_model.py`
  - `src/api/routes/tenders.py`
  - `src/core/across.py`
  - `src/core/tenders.py`
  - `tests/unit/test_across.py`
  - `tests/unit/test_reliability.py`
  - `tests/unit/test_tenders.py`
- Modified (49):
  - `.gitignore`
  - `NEXT_STEPS.md`
  - `README.md`
  - `WORK_LOG.md`
  - `docker-compose.yml`
  - `docs/RESULTS.md`
  - `docs/img/pipeline_offline.svg`
  - `docs/img/pipeline_online.svg`
  - `docs/results_numbers.json`
  - `evaluation/check_regression.py`
  - `evaluation/compare_embedders.py`
  - `evaluation/generate_questions.py`
  - `evaluation/make_results.py`
  - `evaluation/run_answers.py`
  - `evaluation/run_eval.py`
  - `scripts/data_processing/build_collections.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `scripts/deployment/build_bm25_index.py`
  - `scripts/manual_checks/check_api.py`
  - `src/api/common.py`
  - `src/api/main.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/documents.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/__init__.py`
  - `src/core/chunking.py`
  - `src/core/citations.py`
  - `src/core/config.py`
  - `src/core/embedder_presets.py`
  - `src/core/facts.py`
  - `src/core/guard.py`
  - `src/core/hybrid_search.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/llm.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `src/core/textmatch.py`
  - `src/core/uploads.py`
  - `tests/unit/test_answer_logic.py`
  - `tests/unit/test_citations.py`
  - `tests/unit/test_guard.py`
  - `tests/unit/test_retrieval_basics.py`
  - `ui/web/app.css`
  - `ui/web/app.js`
  - `ui/web/index.html`
- Deleted (18):
  - `docs/archive/manual_evaluation_v1.py`
  - `docs/img/change_loop.svg`
  - `docs/img/data_split.svg`
  - `docs/img/defects_by_stage.svg`
  - `docs/img/failure_funnel.svg`
  - `docs/img/hours.svg`
  - `docs/img/one_page.svg`
  - `docs/img/p1_p2_link.svg`
  - `docs/img/roadmap.svg`
  - `docs/img/timeline.svg`
  - `scripts/manual_checks/check_multilingual.py`
  - `scripts/project_tracking/dashboard_assets/base.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.css`
  - `scripts/project_tracking/dashboard_assets/dashboard.js`
  - `scripts/project_tracking/dashboard_assets/tokens.css`
  - `tests/test_id_lookup.py`
  - `ui/web/base.css`
  - `ui/web/tokens.css`
- Renamed (1):
  - `scripts/project_tracking/build_progress_dashboard.py` -> `scripts/project_tracking/build_work_log.py`

#### `11fc04ce` CI: let plain pytest find the tests folder

- Full hash: `11fc04ce6ec20ca62dd92e7c88d31b6010f5eae7`
- Modified (1):
  - `pyproject.toml`

#### `28563e98` Show a page even when OCR is not available for the highlight

- Full hash: `28563e981286bad5abd8215163b9fbc63308fe8c`
- Modified (2):
  - `src/core/textmatch.py`
  - `tests/unit/test_tenders.py`

#### `71493c24` README rewritten with screenshots; clearer wording on the start page

- Full hash: `71493c24d16d52dd0995da348dac2dc5953be2d6`
- Modified (5):
  - `README.md`
  - `docs/img/app_answer.png`
  - `docs/img/app_start.png`
  - `ui/web/app.js`
  - `ui/web/index.html`

### 2026-12-26

**Current: PageProof 2.0.** Reviewed bugs, robustness, scalability and design, then fixed: a failed re-upload deleted the good copy; dates before a time were reported as not found; citations in library-wide answers could not be opened; unfinished uploads are removed at start; limits on waiting uploads, pages and unpacked size; failed OCR is reported; a full answer queue says busy at once and cached or table answers skip it; keyword index written safely and reloaded when it changes; lines that give the model orders never reach the prompt. Dev answers unchanged (75% correct, 68% right page cited); page@5 stays 80% (removing duplicate passages did not help). Added an Evaluation section to the README and updated its results table. Measured model routing and semantic caching and built neither: the small models answered nothing the 4B model missed, and questions about another deadline looked more alike than the same question in English. Another review of the whole repository then fixed: uploaded passages listed twice when a question named two tenders; the road filter could not match words such as Bundesstraße or Kreisstraße; keyword search skipped uploads when a question held a tender number; a failed upload left the embedder on the graphics card; the answer check counted a same-named file of another tender as the right page, and --model did not change the translation model. Added plain-English reading guides and comments to across.py, facts.py and guard.py; the logic is unchanged.

- Commits: **12**
- File events: added 10, modified 98
- Areas touched: `.dockerignore`, `.gitignore`, `docker-compose.yml`, `docs`, `evaluation`, `README.md`, `scripts`, `src`, `start-pageproof.cmd`, `tests`, `ui`, `WORK_LOG.md`

#### `de4e346a` Simpler code across the app and scripts; one-click start for Windows

- Full hash: `de4e346ac3da89caa74c01e5fb1fa8650bdbdfb3`
- Added (2):
  - `scripts/deployment/start_app.ps1`
  - `start-pageproof.cmd`
- Modified (44):
  - `evaluation/check_regression.py`
  - `evaluation/compare_embedders.py`
  - `evaluation/generate_hard_questions.py`
  - `evaluation/generate_questions.py`
  - `evaluation/judge.py`
  - `evaluation/load_test.py`
  - `evaluation/make_checklist.py`
  - `evaluation/make_results.py`
  - `evaluation/run_answers.py`
  - `evaluation/run_eval.py`
  - `evaluation/run_injection.py`
  - `evaluation/run_robustness.py`
  - `evaluation/verify_questions.py`
  - `scripts/data_processing/copy_collection.py`
  - `scripts/data_processing/extract_facts.py`
  - `scripts/data_processing/ingest.py`
  - `scripts/data_processing/prepare_chunks.py`
  - `scripts/data_processing/profile_corpus.py`
  - `scripts/project_tracking/build_work_log.py`
  - `src/api/common.py`
  - `src/api/main.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/documents.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/across.py`
  - `src/core/cache.py`
  - `src/core/chunking.py`
  - `src/core/citations.py`
  - `src/core/config.py`
  - `src/core/facts.py`
  - `src/core/formats.py`
  - `src/core/guard.py`
  - `src/core/hybrid_search.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/prepare.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `src/core/tenders.py`
  - `src/core/textmatch.py`
  - `src/core/uploads.py`
  - `ui/web/app.js`

#### `6e267638` Fix upload data loss, date matching and citations; limits under load; evaluation in the README

- Full hash: `6e2676380bd34eab54a4107f93786748541fd83e`
- Added (2):
  - `evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_current.json`
  - `tests/unit/test_fixes.py`
- Modified (31):
  - `README.md`
  - `docker-compose.yml`
  - `docs/RESULTS.md`
  - `docs/results_numbers.json`
  - `evaluation/make_results.py`
  - `evaluation/results/g_de_en_48_dev_tender_bge-m3_v4_current.json`
  - `evaluation/run_answers.py`
  - `evaluation/run_eval.py`
  - `evaluation/run_injection.py`
  - `evaluation/run_robustness.py`
  - `scripts/project_tracking/build_work_log.py`
  - `src/api/common.py`
  - `src/api/main.py`
  - `src/api/routes/chat.py`
  - `src/api/routes/documents.py`
  - `src/api/routes/search.py`
  - `src/api/security.py`
  - `src/core/citations.py`
  - `src/core/guard.py`
  - `src/core/hybrid_search.py`
  - `src/core/index.py`
  - `src/core/io.py`
  - `src/core/llm.py`
  - `src/core/prepare.py`
  - `src/core/qa.py`
  - `src/core/retrieval.py`
  - `src/core/tenders.py`
  - `src/core/textmatch.py`
  - `src/core/uploads.py`
  - `tests/unit/test_serving.py`
  - `ui/web/app.js`

#### `3aeac169` Work log refreshed

- Full hash: `3aeac1691d3b19525310a03e5ce1f6a5be685793`
- Modified (1):
  - `WORK_LOG.md`

#### `498824b3` README with demo videos; evaluation page; newer screenshot

- Full hash: `498824b3ed20b07526cd37ee932a5dbadbde9681`
- Added (6):
  - `docs/EVALUATION.md`
  - `docs/img/eval_search_steps.svg`
  - `docs/video/pageproof_30s.gif`
  - `docs/video/pageproof_30s.mp4`
  - `docs/video/pageproof_80s.mp4`
  - `docs/video/pageproof_80s_poster.jpg`
- Modified (5):
  - `README.md`
  - `docs/RESULTS.md`
  - `docs/img/app_answer.png`
  - `docs/results_numbers.json`
  - `evaluation/make_results.py`

#### `8371ca63` Work log refreshed

- Full hash: `8371ca6344d53d636365c13fc6880d7dab1434ef`
- Refs: `origin/review-fixes-and-evaluation, review-fixes-and-evaluation`
- Modified (1):
  - `WORK_LOG.md`

#### `4704c2d3` Merge pull request #2 from ShalinVachheta017/review-fixes-and-evaluation

- Full hash: `4704c2d34b0a082790660b3c830e5448b338767b`
- Merge commit; Git reports no direct file list for this merge in the default history view.

#### `37494b69` Repository renamed to pageproof-rag: links and videos updated

- Full hash: `37494b698bb406e4bcf6a3b8e86c82adcd296ea7`
- Modified (4):
  - `README.md`
  - `docs/video/pageproof_30s.gif`
  - `docs/video/pageproof_30s.mp4`
  - `docs/video/pageproof_80s.mp4`

#### `d9455e8c` Work log refreshed

- Full hash: `d9455e8cc21fffe65c15fdd25745f1490108ee16`
- Refs: `origin/main, origin/HEAD, main`
- Modified (1):
  - `WORK_LOG.md`

#### `6e2bc875` Fix six bugs found in review, and add a reading guide to across.py

- Full hash: `6e2bc8756d85b20945676ed302d43f2fa63905f8`
- Modified (6):
  - `evaluation/run_answers.py`
  - `src/core/across.py`
  - `src/core/retrieval.py`
  - `src/core/search.py`
  - `src/core/uploads.py`
  - `tests/unit/test_fixes.py`

#### `8bb3fa73` Explain facts.py and guard.py with reading guides and comments

- Full hash: `8bb3fa7339b420ba95a426c1c499e7f3b7d0bfc3`
- Modified (2):
  - `src/core/facts.py`
  - `src/core/guard.py`

#### `0bddf9a3` Keep the personal course file out of git and Docker

- Full hash: `0bddf9a3791a29616f8c0c0a84fde30e0b56c23b`
- Modified (2):
  - `.dockerignore`
  - `.gitignore`

#### `06dc66f7` Work log note for the review fixes

- Full hash: `06dc66f77bf2e0f9cfa5157137bb58ad5afdb79d`
- Refs: `HEAD -> review-fixes-and-comments`
- Modified (1):
  - `scripts/project_tracking/build_work_log.py`

## Rebuild

From the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\project_tracking\build_work_log.py
```

This rewrites this log from Git.
