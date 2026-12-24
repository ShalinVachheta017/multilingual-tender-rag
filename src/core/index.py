# core/index.py
from __future__ import annotations
from pathlib import Path
from typing import List, Optional
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
import numpy as np
from tqdm import tqdm
import torch
from uuid import uuid5, NAMESPACE_URL

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer

from .prepare import init_worker, prepare_record, read_records
from .io import ExcelMetadataJoiner, clean_text
from .config import CFG



class Indexer:
    """
    Build or append to a Qdrant collection for the tender RAG system.

    - fresh=True  : (re)create the collection to match current embedding dim
    - fresh=False : keep the collection; validates vector size; upserts are idempotent
    """

    def __init__(self, cfg=CFG, fresh: bool = True, resume: bool = True):
        self.cfg = cfg
        self.resume = bool(resume)   # skip chunks that are already stored, so a crashed run can simply be repeated
        self.fresh = bool(fresh)

        # ---- device selection ----
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cuda":
            try:
                name = torch.cuda.get_device_name(0)
                mem = torch.cuda.get_device_properties(0).total_memory // (1024**3)
                tqdm.write(f"Using GPU: {name}  ({mem} GB)")
                torch.set_float32_matmul_precision("high")
            except Exception:
                tqdm.write("Using GPU")
        else:
            tqdm.write(" Using CPU - GPU not available")

        # ---- embedder (model, revision and remote-code switch come from CFG) ----
        self.embedder = SentenceTransformer(
            model_name_or_path=cfg.embed_model,
            revision=cfg.embed_revision,
            trust_remote_code=cfg.embed_trust_remote_code,
            device=self.device,
            **({"model_kwargs": {"dtype": torch.float16}} if self.device == "cuda" else {}),   # half the GPU memory
        )
        self.embedder.max_seq_length = min(int(self.embedder.max_seq_length or 512), int(cfg.embed_max_tokens))
        self.raw_dim = self._get_embed_dim(self.embedder)
        # Effective dim = min(configured, raw). Keeps compatibility if model grows.
        self.effective_dim = min(int(getattr(cfg, "embed_dim", self.raw_dim)), self.raw_dim)

        # ---- qdrant client ----
        self.client = QdrantClient(url=cfg.qdrant_url, prefer_grpc=False)

        # ---- collection bootstrap/validate ----
        self._ensure_collection(self.effective_dim)

        # ---- helpers ----
        self.joiner = ExcelMetadataJoiner()

        # ---- text put in front of every chunk (empty for BGE-M3, "search_document: " for Jina) ----
        self.doc_prefix = cfg.embed_doc_prefix

    # ---------------- helpers ----------------

    def _get_embed_dim(self, model: SentenceTransformer) -> int:
        try:
            return int(model.get_sentence_embedding_dimension())
        except Exception:
            v = model.encode("probe", normalize_embeddings=True)
            return int(len(v))

    def _existing_collection_dim(self) -> Optional[int]:
        try:
            info = self.client.get_collection(self.cfg.qdrant_collection)
            vecs = info.config.params.vectors
            if hasattr(vecs, "size"):  # single vector
                return int(vecs.size)
            # named vectors: pick first
            for _, vp in vecs.items():
                return int(vp.size)
        except Exception:
            return None
        return None

    def _create_collection(self, dim: int) -> None:
        self.client.create_collection(
            collection_name=self.cfg.qdrant_collection,
            vectors_config=qmodels.VectorParams(size=dim, distance=qmodels.Distance.COSINE),
            hnsw_config=qmodels.HnswConfigDiff(m=16, ef_construct=64),
            optimizers_config=qmodels.OptimizersConfigDiff(indexing_threshold=20_000),
            on_disk_payload=False,
        )
        tqdm.write(f"Created collection: {self.cfg.qdrant_collection} (dim={dim})")

    def _ensure_collection(self, dim: int) -> None:
        existing_dim = self._existing_collection_dim()
        if existing_dim is None:
            if self.fresh:
                # Clean safety in case a partial/corrupted collection exists
                try:
                    self.client.delete_collection(self.cfg.qdrant_collection)
                except Exception:
                    pass
            self._create_collection(dim)
            return

        # Collection exists
        if self.fresh:
            try:
                self.client.delete_collection(self.cfg.qdrant_collection)
                tqdm.write(f" Deleted old collection: {self.cfg.qdrant_collection}")
            except Exception as e:
                tqdm.write(f" Could not delete existing collection (continuing): {e}")
            self._create_collection(dim)
            return

        # Append mode: validate dims
        if existing_dim != dim:
            raise RuntimeError(
                f"Qdrant collection dim ({existing_dim}) != effective embed dim ({dim}). "
                f"Either recreate with --mode fresh or set CFG.embed_dim={existing_dim} "
                f"(current model raw_dim={self.raw_dim})."
            )

    def _embed(self, texts: List[str]) -> np.ndarray:
        """
        Embed texts with:
          - Jina document prefix (from CFG)
          - autocast on CUDA
          - Matryoshka crop to self.effective_dim
        """
        if not texts:
            return np.zeros((0, self.effective_dim), dtype="float32")

        prefixed = [self.doc_prefix + (t or "") for t in texts]

        with torch.inference_mode():
            out = self.embedder.encode(
                prefixed,
                batch_size=self.cfg.embed_batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        if self.cfg.embed_pause_s > 0:            # gentle mode: let the GPU rest between batches (also keeps the laptop cool)
            time.sleep(self.cfg.embed_pause_s)

        out = np.asarray(out, dtype="float32")
        if out.shape[1] > self.effective_dim:
            orig = out.shape[1]
            out = out[:, : self.effective_dim]
            tqdm.write(f"Cropped embeddings {orig} -> {self.effective_dim} dims")

        if self.device == "cuda":
            torch.cuda.empty_cache()
        return out

    def _point_id(self, rel_path: str, doc_hash: str, chunk_idx: int) -> str:
        """Deterministic UUID for a point (idempotent upserts).

        The path is part of the id: the same file in two tenders must stay two points (identical forms and
        conditions are attached to many tenders; with the hash alone the last tender overwrote the others).
        """
        return str(uuid5(NAMESPACE_URL, f"{rel_path}|{doc_hash}|{chunk_idx}"))

    @staticmethod
    def _list_pdfs(base: Path, tenders: Optional[List[str]]) -> List[Path]:
        roots = [base / t for t in tenders] if tenders else [base]
        return sorted(p for r in roots for p in r.rglob("*.pdf") if p.is_file())   # a folder can be named "x.pdf"

    def _records_live(self, pdfs: List[Path], base: Path, workers: int):
        """Yield one record per PDF. Reading, OCR and chunking are the CPU part of the work.

        With workers > 1 they run in other processes, so the next PDFs are being read and OCR'd
        while the GPU embeds the current one.
        """
        size, overlap = self.cfg.chunk_size, self.cfg.chunk_overlap
        if workers <= 1:
            for pdf in pdfs:
                yield prepare_record(pdf, base, size, overlap)
            return
        with ProcessPoolExecutor(max_workers=workers, initializer=init_worker) as pool:
            yield from pool.map(prepare_record, pdfs, repeat(base), repeat(size), repeat(overlap))

    # --------------- main flows ----------------

    def build(self, extract_dir: Path | None = None, tenders: Optional[List[str]] = None, workers: int = 1):
        """Read the PDFs (OCR where needed), chunk them, embed the chunks and upsert them into Qdrant.

        In fresh mode the collection was recreated in __init__. In append mode point ids are stable,
        so running twice does not create duplicates.
        """
        base = Path(extract_dir or self.cfg.extract_dir)
        pdfs = self._list_pdfs(base, tenders)
        tqdm.write(f"Found {len(pdfs)} PDFs to process in {base}")
        if not pdfs:
            tqdm.write(" No PDF files found in extract directory")
            return
        self._index_records(self._records_live(pdfs, base, workers), len(pdfs), base)

    def build_from_chunks(self, chunks_file: Path, extract_dir: Path | None = None,
                          tenders: Optional[List[str]] = None):
        """Embed chunks that prepare_chunks.py saved earlier. No PDF is read and no OCR runs: GPU work only."""
        base = Path(extract_dir or self.cfg.extract_dir)
        total = sum(1 for _ in read_records(chunks_file, tenders))
        tqdm.write(f"Found {total} files in {chunks_file}")
        self._index_records(read_records(chunks_file, tenders), total, base)

    def _index_records(self, records, total: int, base: Path):
        """Embed every chunk of every record and upsert it, with the same payload whichever way it was prepared."""
        BUFFER_SIZE = int(self.cfg.embed_flush_chunks)
        points_buffer: List[qmodels.PointStruct] = []
        total_chunks = 0
        processed_files = 0

        for rec in tqdm(records, total=total, desc="PDFs", unit="file"):
            name = Path(rec["rel_path"]).name
            try:
                if rec["error"]:
                    raise RuntimeError(rec["error"])
                chunks = rec["chunks"]
                if not chunks:
                    tqdm.write(f" Skipped (no text): {name}")
                    continue

                for c in chunks:                      # clean the saved text here, so OCR never has to run again
                    c["text"] = clean_text(c["text"])
                source_path = base / rec["rel_path"]
                meta = self.joiner.enrich(source_path, {"dtad_id": rec["tender_id"]})   # tender row from the Excel
                payloads = [
                    {
                        **meta,
                        "source_path": str(source_path),
                        "chunk_idx": c["chunk_idx"],
                        "page_start": c["page_start"],
                        "page_end": c["page_end"],
                        "doc_hash": rec["doc_hash"],
                        "dtad_id": rec["tender_id"],
                        "rel_path": rec["rel_path"],
                        "text": (c["text"] or "")[:1500],  # snippet for reranker/UI
                    }
                    for c in chunks
                ]
                texts = [c["text"] or "" for c in chunks]
                ids = [self._point_id(pl["rel_path"], pl["doc_hash"], int(pl["chunk_idx"])) for pl in payloads]

                if self.resume:                       # points already in Qdrant are not embedded again
                    stored = {str(p.id) for p in self.client.retrieve(
                        self.cfg.qdrant_collection, ids=ids, with_payload=False, with_vectors=False)}
                    todo = [i for i, pid in enumerate(ids) if pid not in stored]
                    payloads, texts, ids = [payloads[i] for i in todo], [texts[i] for i in todo], [ids[i] for i in todo]
                    if not todo:
                        processed_files += 1
                        continue

                # Batch over encode output for throughput (4x embed_batch_size is a good start)
                batch_size = min(len(texts), max(1, int(self.cfg.embed_batch_size) * 4))
                for i in range(0, len(texts), batch_size):
                    vecs = self._embed(texts[i : i + batch_size])
                    for v, pl, pid in zip(vecs, payloads[i : i + batch_size], ids[i : i + batch_size]):
                        points_buffer.append(
                            qmodels.PointStruct(
                                id=pid,
                                vector=v.tolist(),
                                payload=pl,
                            )
                        )
                    if len(points_buffer) >= BUFFER_SIZE:
                        self.client.upsert(collection_name=self.cfg.qdrant_collection, points=points_buffer, wait=False)
                        tqdm.write(f"Uploaded batch: {len(points_buffer)} points")
                        total_chunks += len(points_buffer)
                        points_buffer.clear()
                        if self.device == "cuda":
                            torch.cuda.empty_cache()

                processed_files += 1
            except Exception as e:
                if "CUDA" in str(e):       # the GPU is gone (sleep, driver reset): stop instead of failing every file
                    raise
                tqdm.write(f"Error processing {name}: {e}")
                continue

        if points_buffer:  # final flush
            self.client.upsert(collection_name=self.cfg.qdrant_collection, points=points_buffer, wait=True)
            tqdm.write(f"Final upload: {len(points_buffer)} points")
            total_chunks += len(points_buffer)

        if self.device == "cuda":
            torch.cuda.empty_cache()
        tqdm.write("Indexing complete!")
        tqdm.write(f"Processed: {processed_files}/{total} files")
        tqdm.write(f"Total chunks upserted: {total_chunks}")
