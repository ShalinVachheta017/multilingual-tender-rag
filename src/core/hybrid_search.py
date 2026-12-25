"""
Hybrid Search: BM25 (sparse keyword) + Dense (vector) fusion for better exact-match retrieval.

This module provides:
- BM25 indexing of tender documents
- BM25 search functionality
- Reciprocal Rank Fusion (RRF) to combine BM25 + dense results
"""
from __future__ import annotations

import os
import pickle
import threading
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from rank_bm25 import BM25Okapi

from .config import CFG


# ─── German stopwords (common words to filter out) ─────────────────────────
GERMAN_STOPWORDS = {
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einer", "eines",
    "und", "oder", "aber", "ist", "sind", "wird", "werden", "hat", "haben",
    "für", "von", "mit", "auf", "in", "zu", "an", "bei", "durch", "über",
    "um", "nach", "aus", "vor", "zwischen", "unter", "auch", "noch", "nur",
    "sich", "nicht", "mehr", "als", "wie", "da", "so", "wenn", "dann",
}


# ─── Simple tokenizer ───────────────────────────────────────────────────────
def tokenize_german(text: str) -> List[str]:
    """
    Simple German tokenizer:
    - Lowercases
    - Splits on whitespace and punctuation
    - Removes stopwords
    - Keeps alphanumeric tokens (≥2 chars)
    """
    words = []
    for token in re.findall(r'\w+', text.lower()):     # letters and digits
        if len(token) >= 2 and token not in GERMAN_STOPWORDS:
            words.append(token)

    size = CFG.bm25_ngram
    if not size:
        return words
    # German compounds: "baustelleneinrichtung" shares 5-grams with "baustelle", so the parts can match.
    # ponytail: plain character n-grams, not a real decompounder; try one (and a stemmer) if this helps.
    pieces = []
    for word in words:
        if len(word) > size + 2 and not word.isdigit():
            for start in range(len(word) - size + 1):
                pieces.append(word[start:start + size])
    return words + pieces


# ─── BM25 Index Class ───────────────────────────────────────────────────────
class BM25Index:
    """
    BM25 sparse retrieval index.
    
    Attributes:
        bm25: BM25Okapi instance
        doc_ids: List of document IDs (Qdrant point IDs)
        doc_metadata: Dict mapping doc_id -> metadata (for debugging/filtering)
    """
    
    def __init__(self):
        self.bm25: Optional[BM25Okapi] = None
        self.doc_ids: List[str] = []
        self.doc_metadata: Dict[str, Dict] = {}
        self._postings: Optional[Dict[str, Tuple[np.ndarray, np.ndarray]]] = None     # made at the first search
        self._is_built = False
    
    def build_index(self, documents: List[Dict]) -> None:
        """
        Build BM25 index from documents.
        
        Args:
            documents: List of dicts with keys:
                - 'id': str (Qdrant point ID)
                - 'text': str (document text to index)
                - 'metadata': dict (optional, for filtering/debugging)
        """
        if not documents:
            raise ValueError("Cannot build BM25 index with empty document list")
        
        print(f"Building BM25 index from {len(documents)} documents...")
        
        # Tokenize all documents
        tokenized_docs = []
        self.doc_ids = []
        self.doc_metadata = {}
        
        for doc in documents:
            doc_id = str(doc['id'])
            text = doc.get('text', '')
            
            if not text:
                print(f" Warning: Document {doc_id} has no text, skipping")
                continue
            
            tokens = tokenize_german(text)
            if not tokens:
                print(f" Warning: Document {doc_id} tokenized to empty, skipping")
                continue
            
            tokenized_docs.append(tokens)
            self.doc_ids.append(doc_id)
            self.doc_metadata[doc_id] = doc.get('metadata', {})
        
        if not tokenized_docs:
            raise ValueError("No valid documents to index (all empty after tokenization)")
        
        # Build BM25 index
        self.bm25 = BM25Okapi(tokenized_docs)
        self._postings = None
        self._is_built = True
        
        print(f"BM25 index built with {len(self.doc_ids)} documents")
    
    def _scores(self, query_tokens: List[str]) -> np.ndarray:
        """The scores of BM25Okapi.get_scores, read from a table word -> passages. The library looks at every passage for every word."""
        if self._postings is None:
            self._postings = self._build_postings()
        bm25 = self.bm25
        scores = np.zeros(len(self.doc_ids))
        length_weight = bm25.k1 * (1 - bm25.b + bm25.b * np.array(bm25.doc_len) / bm25.avgdl)    # long passages count less
        for word in query_tokens:
            if word in self._postings:
                docs, counts = self._postings[word]
                rarity = bm25.idf.get(word) or 0                                                 # rare words count more
                scores[docs] += rarity * counts * (bm25.k1 + 1) / (counts + length_weight[docs])
        return scores

    def _build_postings(self) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
        """word -> (numbers of the passages that contain it, how often in each)."""
        found: Dict[str, Tuple[List[int], List[int]]] = {}
        for passage_number, word_counts in enumerate(self.bm25.doc_freqs):
            for word, count in word_counts.items():
                if word not in found:
                    found[word] = ([], [])
                found[word][0].append(passage_number)
                found[word][1].append(count)
        postings = {}
        for word, (docs, counts) in found.items():
            postings[word] = (np.array(docs, dtype=np.int32), np.array(counts, dtype=np.float32))
        return postings

    def search(self, query: str, top_k: int = 100, tender_id: Optional[str] = None) -> List[Tuple[str, float]]:
        """
        Search BM25 index with query.

        Args:
            query: Search query string
            top_k: Number of results to return
            tender_id: Only passages of this tender (chosen before the cut to top_k, so other tenders cannot use up the places)

        Returns:
            List of (doc_id, score) tuples, sorted by score descending
        """
        if not self._is_built or self.bm25 is None:
            raise RuntimeError("BM25 index not built. Call build_index() first.")

        query_tokens = tokenize_german(query)
        if not query_tokens:
            return []

        scores = self._scores(query_tokens)
        found = np.flatnonzero(scores > 0)                   # no word in common: that is no keyword hit
        found = found[np.argsort(-scores[found], kind="stable")]
        hits = []
        for number in found:                                 # best first, so the loop stops after top_k
            doc_id = self.doc_ids[number]
            if tender_id is not None and self.doc_metadata.get(doc_id, {}).get("dtad_id") != tender_id:
                continue
            hits.append((doc_id, float(scores[number])))
            if len(hits) >= top_k:
                break
        return hits

    def save(self, filepath: Path) -> None:
        """Save BM25 index to disk."""
        if not self._is_built:
            raise RuntimeError("Cannot save: index not built")
        
        data = {
            'bm25': self.bm25,
            'doc_ids': self.doc_ids,
            'doc_metadata': self.doc_metadata,
        }
        
        filepath.parent.mkdir(parents=True, exist_ok=True)
        partial = filepath.with_suffix(".tmp")               # a stop while writing must not leave half a file
        with open(partial, 'wb') as f:
            pickle.dump(data, f)
        os.replace(partial, filepath)
        
        print(f"BM25 index saved to {filepath}")
    
    @classmethod
    def load(cls, filepath: Path) -> 'BM25Index':
        """Load BM25 index from disk."""
        if not filepath.exists():
            raise FileNotFoundError(f"BM25 index not found at {filepath}")
        
        with open(filepath, 'rb') as f:
            data = pickle.load(f)
        
        index = cls()
        index.bm25 = data['bm25']
        index.doc_ids = data['doc_ids']
        index.doc_metadata = data['doc_metadata']
        index._is_built = True
        
        print(f"BM25 index loaded from {filepath} ({len(index.doc_ids)} docs)")
        return index


# ─── One BM25 index per collection, loaded once ─────────────────────────────
_indexes: Dict[str, BM25Index] = {}
_loaded_at: Dict[str, int] = {}                 # the file's time when it was read
_load_lock = threading.Lock()


def get_bm25_index(collection: Optional[str] = None) -> BM25Index:
    """Get or load the BM25 index of a collection (default: the main one). Read again when its file changes."""
    collection = collection or CFG.qdrant_collection
    path = CFG.bm25_path_for(collection)
    with _load_lock:
        changed = path.stat().st_mtime_ns if path.exists() else None
        if collection not in _indexes or (changed and _loaded_at.get(collection) != changed):
            if changed is None:
                raise RuntimeError(
                    f"BM25 index not found at {path}. "
                    "Run 'python scripts/deployment/build_bm25_index.py' to create it."
                )
            index = BM25Index.load(path)
            index._postings = index._build_postings()      # now, not inside the first question
            _indexes[collection] = index
            _loaded_at[collection] = changed
        return _indexes[collection]


def rebuild_bm25_index(collection: str, documents: List[Dict]) -> None:
    """Build and save the index of a collection from its documents, and replace the one in memory."""
    _indexes.pop(collection, None)
    path = CFG.bm25_path_for(collection)
    if not documents:
        path.unlink(missing_ok=True)
        return
    index = BM25Index()
    index.build_index(documents)
    index.save(path)
    _indexes[collection] = index
    _loaded_at[collection] = path.stat().st_mtime_ns


# ─── Search  ─────────────────────────────────────────────────
def search_bm25(query: str, top_k: int = 100, collection: Optional[str] = None, tender_id: Optional[str] = None) -> List[Tuple[str, float]]:
    """BM25 sparse search: a list of (doc_id, bm25_score)."""
    return get_bm25_index(collection).search(query, top_k=top_k, tender_id=tender_id)
