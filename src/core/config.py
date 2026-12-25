# core/config.py
from __future__ import annotations
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


# ROOT should be the project root, not src/
# Path(__file__) = .../src/core/config.py
# parents[2] goes up to project root
ROOT = Path(__file__).resolve().parents[2]


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAGBOT_", case_sensitive=False)

    # ─── Paths ─────────────────────────────────────────────────────────────
    raw_dir:      Path = ROOT / "data" / "raw"
    extract_dir:  Path = ROOT / "data" / "extract_v1"   # one folder per tender (data/extract is the old flat one)
    metadata_dir: Path = ROOT / "data" / "metadata"
    logs_dir:     Path = ROOT / "data" / "logs"
    chunks_dir:   Path = ROOT / "data" / "chunks"
    state_dir:    Path = ROOT / "data" / "state"
    uploads_dir:  Path = ROOT / "data" / "uploads"     # documents uploaded in the web app, one folder each

    # If you ever change the filename, the UI/parse step will stay in sync via this:
    metadata_filename: str = "cleaned_metadata.xlsx"

    # ─── Models / Vector DB ────────────────────────────────────────────────
    # Answer model (runs in Ollama). Measured on the 32 verified dev questions (docs/RESULTS.md, 24 Dec 2026):
    #   gemma3:4b     3.4 GB  answer 75%, right page cited 58%, refused 4/4, refused 4% by mistake  (24 Dec 2026, 32 dev questions)
    #   qwen2.5:1.5b  1.0 GB  answer 32%, right page cited 80%, refused 4/4, refused 61% by mistake  (too small for the answer check)
    # To switch without editing code:  set RAGBOT_LLM_MODEL=qwen2.5:1.5b
    # The text-only copy (scripts/deployment/text_only_model.py): the same model without its 0.9 GB for pictures, which overfilled
    # an 8 GB card next to the search models (25 Dec 2026: 2 to 3 s per question instead of 10 to 30 s).
    llm_model:         str  = "gemma3-text:4b"
    qdrant_url: str = "http://127.0.0.1:6333"   # not "localhost": on Windows that adds a fixed delay to new connections


    # Embedding model. Default: BGE-M3 (1024-D, loads without remote code, no prefixes).
    # Compare other models by setting environment variables, e.g. Jina v3:
    #   RAGBOT_EMBED_MODEL=jinaai/jina-embeddings-v3
    #   RAGBOT_EMBED_REVISION=f1944de8402dcd5f2b03f822a4bc22a7f2de2eb9
    #   RAGBOT_EMBED_TRUST_REMOTE_CODE=true
    #   RAGBOT_EMBED_DOC_PREFIX="search_document: "   RAGBOT_EMBED_QUERY_PREFIX="search_query: "
    # Always use a new RAGBOT_QDRANT_COLLECTION per embedding model: vectors from different models do not mix.
    embed_model:       str  = "BAAI/bge-m3"
    embed_dim:         int  = 1024
    embed_revision:    str | None = None
    embed_trust_remote_code: bool = False
    embed_doc_prefix:  str  = ""
    embed_query_prefix:str  = ""

    qdrant_collection: str  = "tender_bge-m3_v4"   # _v4 = cleaned text, exact page numbers (25 Dec 2026); same version as in embedder_presets.py
    uploads_collection: str = "pageproof_uploads_bge-m3"   # documents uploaded in the web app; created on first upload

    # ─── Embedding-time knobs ──────────────────────────────────────────────
    # Gentle on the 8 GB laptop GPU: small batches, a cap on tokens per chunk, a short rest after every batch.
    # Faster (and hotter): RAGBOT_EMBED_BATCH_SIZE=32 RAGBOT_EMBED_PAUSE_S=0
    embed_batch_size:   int = 16
    embed_max_tokens:   int = 768      # a chunk of 1,400 characters is about 400 tokens; this only stops a runaway OCR page
    embed_pause_s:      float = 1.0     # per 64 chunks: about half the GPU duty cycle at the same speed as before
    embed_flush_chunks: int = 1000

    # ─── Chunking ──────────────────────────────────────────────────────────
    chunk_size:    int = 1000
    chunk_overlap: int = 400

    # ─── Retrieval ────────────────────────────────────────────────────────
    # Keep your existing knobs for compatibility…
    topk_candidate: int   = 100
    final_k:        int   = 5      # passages offered to the model; the web app and the API use the same number, so the evaluation measures what users get
    min_score:      float = 0.1
    use_hybrid:     bool  = True

    # …and add language routing toggles used by the new retriever
    # Option B: force all retrieval through a German query (EN→DE translation first)
    force_german_retrieval: bool = False
    # Option C: run both (original + German) and fuse with RRF
    dual_query: bool = True

    # ─── Re-ranker (BGE-m3) ───────────────────────────────────────────────
    use_rerank:        bool   = True
    reranker_model:    str    = "BAAI/bge-reranker-v2-m3"
    rerank_keep:       int    = 24
    rerank_candidates: int    = 40     # how many of the fused candidates the cross-encoder scores (the slow step)
    rerank_batch:      int    = 8      # small batches: an 8 GB GPU also holds the embedder and Ollama
    rerank_weight:     float  = 0.8
    min_rerank_score:  float  = 0.05   # below this the best hit is too weak: refuse instead of guessing (calibrate on dev)

    use_facts:         bool   = True   # deadlines read at indexing time come first for questions about them (facts.py)

    # ─── Answer prompt ────────────────────────────────────────────────────
    max_context_chars: int    = 6000   # whole chunks, best first (about 4 chunks of 1,400 characters)
    llm_num_ctx:       int    = 4096   # Ollama context window in tokens; must hold the context above plus the answer

    # ─── Serving: speed, caching, load ────────────────────────────────────
    use_llm:               bool = True    # False = Ollama is never called: code answers what it can, other questions get the best page to read
    translate_model:       str  = "Helsinki-NLP/opus-mt-en-de"   # English questions into German when use_llm is False (300 MB, CC-BY-4.0)
    translate_revision:    str  = "6183067f769a302e3861815543b9f312c71b0ca4"
    llm_timeout_s:         int  = 120     # one model call; a cold start alone takes about a minute
    embed_on_gpu:          bool = False   # one question takes 46 ms on the processor and 17 ms on the graphics card, but the model needs 1.3 GB there. Uploads and indexing always use the card
    gpu_idle_minutes:      int  = 5       # after this long without a question every model is unloaded, from the graphics card and from main memory. Loading them again takes about 8 s
    cache_enabled:         bool = True    # answer cache; the key contains the index version, model and settings
    cache_max_entries:     int  = 500
    cache_ttl_s:           int  = 3600
    max_concurrent_answers: int = 2       # the GPU and Ollama are shared: more requests wait in a queue
    queue_timeout_s:       int  = 120     # waiting longer than this answers 503 "busy" instead of hanging
    upload_max_mb:         int  = 50
    upload_max_documents:  int  = 100

    # ─── Keyword search (BM25) ────────────────────────────────────────────
    bm25_ngram:        int    = 0      # 0 = words only; 5 = long words also as character 5-grams (German compounds)

    # ─── Convenience properties (don’t override via env) ──────────────────
    @property
    def metadata_path(self) -> Path:
        """Full path to the cleaned metadata Excel used by the UI."""
        return self.metadata_dir / self.metadata_filename

    @property
    def chunks_path(self) -> Path:
        """The saved, ready-to-embed chunks. One file per chunk size, shared by every embedding model."""
        return self.chunks_dir / f"chunks_s{self.chunk_size}_o{self.chunk_overlap}.jsonl"

    def bm25_path_for(self, collection: str) -> Path:
        """Keyword index file. One per collection, so indexes of different experiments never mix."""
        suffix = ""
        if self.bm25_ngram:
            suffix = f"_ng{self.bm25_ngram}"
        return self.state_dir / f"bm25_{collection}{suffix}.pkl"

    @property
    def bm25_path(self) -> Path:
        return self.bm25_path_for(self.qdrant_collection)

    @property
    def llm_keep_alive(self) -> str:
        return f"{self.gpu_idle_minutes}m"

    @property
    def top_k(self) -> int:
        """Unified Top-K accessor (maps to your final_k)."""
        return self.final_k


CFG = AppConfig()
