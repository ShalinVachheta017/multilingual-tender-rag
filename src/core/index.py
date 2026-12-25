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
        self.client.create_payload_index(self.cfg.qdrant_collection, "dtad_id", qmodels.PayloadSchemaType.KEYWORD)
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
    @staticmethod
    def _list_pdfs(base: Path, tenders: Optional[List[str]]) -> List[Path]:
        roots = [base]
        if tenders:
            roots = []
            for tender_id in tenders:
                roots.append(base / tender_id)
        pdfs = []
        for root in roots:
            for path in root.rglob("*.pdf"):
                if path.is_file():                       # a folder can be named "x.pdf"
                    pdfs.append(path)
        return sorted(pdfs)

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
        total = 0
        for _ in read_records(chunks_file, tenders):         # count first, for the progress bar
            total += 1
        tqdm.write(f"Found {total} files in {chunks_file}")
        self._index_records(read_records(chunks_file, tenders), total, base)

    def _prepare_points(self, rec: dict, base: Path) -> List[tuple[str, dict, str]]:
        """(point id, payload, full text) of every chunk of one file that is not in Qdrant yet."""
        source_path = base / rec["rel_path"]
        meta = self.joiner.enrich(source_path, {"dtad_id": rec["tender_id"]})   # tender row from the Excel
        items = []
        for chunk in rec["chunks"]:
            text = clean_text(chunk["text"]) or ""        # clean the saved text here, so OCR never has to run again
            payload = {**meta, "source_path": str(source_path), "chunk_idx": chunk["chunk_idx"], "page_start": chunk["page_start"],
                       "page_end": chunk["page_end"], "doc_hash": rec["doc_hash"], "dtad_id": rec["tender_id"],
                       "rel_path": rec["rel_path"], "text": text[:1500]}           # snippet for reranker/UI
            point_id = self._point_id(rec["rel_path"], rec["doc_hash"], int(chunk["chunk_idx"]))
            items.append((point_id, payload, text))
        if self.resume and items:                     # points already in Qdrant are not embedded again
            items = self._not_yet_stored(items)
        return items

    def _not_yet_stored(self, items: list) -> list:
        wanted_ids = []
        for point_id, _, _ in items:
            wanted_ids.append(point_id)
        stored = set()
        for point in self.client.retrieve(self.cfg.qdrant_collection, ids=wanted_ids, with_payload=False, with_vectors=False):
            stored.add(str(point.id))
        missing = []
        for item in items:
            if item[0] not in stored:
                missing.append(item)
        return missing

    def _upload(self, points: List[qmodels.PointStruct], wait: bool) -> int:
        """Send the buffered points and empty the buffer. Returns how many were sent."""
        sent = len(points)
        if sent:
            self.client.upsert(collection_name=self.cfg.qdrant_collection, points=list(points), wait=wait)
            tqdm.write(f"Uploaded batch: {sent} points")
            points.clear()
        if self.device == "cuda":
            torch.cuda.empty_cache()
        return sent

    def _index_records(self, records, total: int, base: Path):
        """Embed every chunk of every record and upsert it, with the same payload whichever way it was prepared."""
        buffer: List[qmodels.PointStruct] = []
        total_chunks = processed_files = 0
        batch = max(1, int(self.cfg.embed_batch_size) * 4)   # 4x embed_batch_size per encode call for throughput

        for rec in tqdm(records, total=total, desc="PDFs", unit="file"):
            name = Path(rec["rel_path"]).name
            try:
                if rec["error"]:
                    raise RuntimeError(rec["error"])
                if not rec["chunks"]:
                    tqdm.write(f" Skipped (no text): {name}")
                    continue
                items = self._prepare_points(rec, base)
                for start in range(0, len(items), batch):
                    part = items[start : start + batch]
                    texts = []
                    for _, _, text in part:
                        texts.append(text)
                    vectors = self._embed(texts)
                    for vector, (point_id, payload, _) in zip(vectors, part):
                        buffer.append(qmodels.PointStruct(id=point_id, vector=vector.tolist(), payload=payload))
                    if len(buffer) >= int(self.cfg.embed_flush_chunks):
                        total_chunks += self._upload(buffer, wait=False)
                processed_files += 1
            except Exception as e:
                if "CUDA" in str(e):       # the GPU is gone (sleep, driver reset): stop instead of failing every file
                    raise
                tqdm.write(f"Error processing {name}: {e}")

        total_chunks += self._upload(buffer, wait=True)
        tqdm.write("Indexing complete!")
        tqdm.write(f"Processed: {processed_files}/{total} files")
        tqdm.write(f"Total chunks upserted: {total_chunks}")
