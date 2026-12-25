"""
Hybrid Search: BM25 (sparse keyword) + Dense (vector) fusion for better exact-match retrieval.

This module provides:
- BM25 indexing of tender documents
- BM25 search functionality
- Reciprocal Rank Fusion (RRF) to combine BM25 + dense results
"""
from __future__ import annotations

import pickle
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
    text = text.lower()
    # Split on non-alphanumeric (keeps digits)
    tokens = re.findall(r'\w+', text)
    # Filter stopwords and very short tokens
    words = [t for t in tokens if len(t) >= 2 and t not in GERMAN_STOPWORDS]
    n = CFG.bm25_ngram
    if not n:
        return words
    # German compounds: "baustelleneinrichtung" shares 5-grams with "baustelle", so the parts can match.
    # ponytail: plain character n-grams, not a real decompounder; try one (and a stemmer) if this helps.
    grams = [w[i:i + n] for w in words if len(w) > n + 2 and not w.isdigit() for i in range(len(w) - n + 1)]
    return words + grams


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
            found: Dict[str, Tuple[List[int], List[int]]] = {}
            for n, counts in enumerate(self.bm25.doc_freqs):
                for word, count in counts.items():
                    docs, freqs = found.setdefault(word, ([], []))
                    docs.append(n)
                    freqs.append(count)
            self._postings = {w: (np.array(d, dtype=np.int32), np.array(c, dtype=np.float32)) for w, (d, c) in found.items()}
        b, scores = self.bm25, np.zeros(len(self.doc_ids))
        weight = b.k1 * (1 - b.b + b.b * np.array(b.doc_len) / b.avgdl)
        for word in query_tokens:
            if word in self._postings:
                docs, freqs = self._postings[word]
                scores[docs] += (b.idf.get(word) or 0) * freqs * (b.k1 + 1) / (freqs + weight[docs])
        return scores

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
        
        # Tokenize query
        query_tokens = tokenize_german(query)
        
        if not query_tokens:
            # Empty query after tokenization
            return []
        
        scores = self._scores(query_tokens)
        
        # Sort by score and return top_k
        # A score of 0 means no word in common: that is no keyword hit.
        scored_docs = [(doc_id, float(s)) for doc_id, s in zip(self.doc_ids, scores)
                       if s > 0 and (tender_id is None or self.doc_metadata.get(doc_id, {}).get("dtad_id") == tender_id)]
        scored_docs.sort(key=lambda x: x[1], reverse=True)
        
        return scored_docs[:top_k]
    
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
        with open(filepath, 'wb') as f:
            pickle.dump(data, f)
        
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


def get_bm25_index(collection: Optional[str] = None) -> BM25Index:
    """Get or load the BM25 index of a collection (default: the main one)."""
    collection = collection or CFG.qdrant_collection
    if collection not in _indexes:
        path = CFG.bm25_path_for(collection)
        if not path.exists():
            raise RuntimeError(
                f"BM25 index not found at {path}. "
                "Run 'python scripts/deployment/build_bm25_index.py' to create it."
            )
        _indexes[collection] = BM25Index.load(path)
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


# ─── Search  ─────────────────────────────────────────────────
def search_bm25(query: str, top_k: int = 100, collection: Optional[str] = None, tender_id: Optional[str] = None) -> List[Tuple[str, float]]:
    """BM25 sparse search: a list of (doc_id, bm25_score)."""
    return get_bm25_index(collection).search(query, top_k=top_k, tender_id=tender_id)
