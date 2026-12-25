"""Split the pages of one PDF into overlapping, page-aware chunks."""
from __future__ import annotations

from typing import List

from .domain import DocumentChunk, DocumentPage


class PageAwareChunker:
    def __init__(self, size: int, overlap: int):
        self.size, self.overlap = size, overlap

    def split(self, pages: List[DocumentPage]) -> List[DocumentChunk]:
        text_acc: List[str] = []
        page_acc: List[int] = []          # the page each piece of text_acc comes from
        chunks: List[DocumentChunk] = []
        idx = 0

        def flush():
            nonlocal idx, text_acc, page_acc
            if not text_acc:
                return
            text = "".join(text_acc)
            page_start, page_end = page_acc[0], page_acc[-1]
            chunks.append(
                DocumentChunk(
                    chunk_index=idx,
                    text=text,
                    source_path=pages[0].source_path if pages else None,
                    page_start=page_start,
                    page_end=page_end,
                    meta={},
                )
            )
            idx += 1
            # The next chunk repeats the end of this one. Each repeated piece keeps its own page: the overlap often starts a page earlier.
            pieces, pages_kept, left = [], [], self.overlap
            for piece, page in zip(reversed(text_acc), reversed(page_acc)):
                if left <= 0:
                    break
                pieces.insert(0, piece[-left:])
                pages_kept.insert(0, page)
                left -= len(piece)
            text_acc, page_acc = pieces, pages_kept

        for p in pages:
            t = p.text or ""
            if t and p is not pages[-1]:
                t += "\n"          # or the last word of a page grows together with the first word of the next
            if not t:
                continue
            cursor = 0
            while cursor < len(t):
                space_left = self.size - sum(len(x) for x in text_acc)
                if space_left <= 0:
                    flush()
                    space_left = self.size
                take = t[cursor : cursor + space_left]
                text_acc.append(take)
                page_acc.append(p.page_number)
                cursor += len(take)
        flush()
        return chunks
