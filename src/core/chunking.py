"""Split the pages of one PDF into overlapping, page-aware chunks."""
from __future__ import annotations

from typing import List

from .domain import DocumentChunk, DocumentPage


class PageAwareChunker:
    """Fill a chunk with text, page after page. When it is full, start the next one with the end of this one.

    A chunk gets `size` new characters on top of the repeated `overlap` characters, so it can be size + overlap long.
    """

    def __init__(self, size: int, overlap: int):
        self.size, self.overlap = size, overlap

    def split(self, pages: List[DocumentPage]) -> List[DocumentChunk]:
        chunks: List[DocumentChunk] = []
        pieces: List[str] = []             # the text of the chunk being filled
        piece_pages: List[int] = []        # the page each piece comes from

        for page in pages:
            text = page.text or ""
            if text and page is not pages[-1]:
                text += "\n"               # or the last word of a page grows together with the first word of the next
            position = 0
            while position < len(text):
                filled = 0
                for piece in pieces:
                    filled += len(piece)
                space_left = self.size - filled
                if space_left <= 0:        # full: save it and keep only the end for the next chunk
                    chunks.append(self._chunk(len(chunks), pieces, piece_pages, pages))
                    pieces, piece_pages = self._overlap(pieces, piece_pages)
                    space_left = self.size
                take = text[position : position + space_left]
                pieces.append(take)
                piece_pages.append(page.page_number)
                position += len(take)

        if pieces:
            chunks.append(self._chunk(len(chunks), pieces, piece_pages, pages))
        return chunks

    @staticmethod
    def _chunk(index: int, pieces: List[str], piece_pages: List[int], pages: List[DocumentPage]) -> DocumentChunk:
        return DocumentChunk(
            chunk_index=index,
            text="".join(pieces),
            source_path=pages[0].source_path,
            page_start=piece_pages[0],
            page_end=piece_pages[-1],
            meta={},
        )

    def _overlap(self, pieces: List[str], piece_pages: List[int]):
        """The last `overlap` characters. Each repeated piece keeps its own page: the overlap often starts a page earlier."""
        kept, kept_pages = [], []
        left = self.overlap
        position = len(pieces) - 1         # from the last piece backwards
        while position >= 0 and left > 0:
            kept.insert(0, pieces[position][-left:])
            kept_pages.insert(0, piece_pages[position])
            left -= len(pieces[position])
            position -= 1
        return kept, kept_pages
