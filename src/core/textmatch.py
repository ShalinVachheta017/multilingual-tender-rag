"""Find a quote again: inside a passage (is it really there?) and on the page of the PDF (where to draw the highlight).

Text is compared as one run of lower-case letters and digits. So line breaks, words split by a hyphen, odd spaces and
punctuation make no difference, while a changed word, number or date does.
"""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)
MIN_CHARS = 4            # "40 mm" is the shortest useful quote


def squash(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text or "").lower())


def find_squashed(quote: str, text: str) -> int:
    """Position of the squashed quote in the squashed text, or -1. A number is never matched inside a longer number."""
    start = 0
    while quote and (i := text.find(quote, start)) >= 0:
        before, after = text[i - 1: i], text[i + len(quote): i + len(quote) + 1]
        if not (quote[0].isdigit() and before.isdigit()) and not (quote[-1].isdigit() and after.isdigit()):
            return i
        start = i + 1
    return -1


def contains(text: str, quote: str) -> bool:
    """True when every part of the quote ("a ... b" has two) stands word for word in the text."""
    parts = [squash(p) for p in re.split(r"\.{3,}|…|\[\.\.\.\]", quote or "")]
    parts = [p for p in parts if p]
    body = squash(text)
    return bool(parts) and sum(map(len, parts)) >= MIN_CHARS and all(find_squashed(p, body) >= 0 for p in parts)


Word = Tuple[float, float, float, float, str]


def _matching_words(words: List[Word], quote: str) -> List[int]:
    """Indexes of the words on the page that make up the quote: exact first, else the longer runs they share."""
    letters, owner = [], []
    for i, w in enumerate(words):
        for ch in squash(w[4]):
            letters.append(ch)
            owner.append(i)
    body, found = "".join(letters), set()
    for part in filter(None, map(squash, re.split(r"\.{3,}|…", quote))):
        at = find_squashed(part, body)
        if at >= 0:
            found.update(owner[at: at + len(part)])
    if found:
        return sorted(found)
    want, have = [squash(w) for w in quote.split()], [squash(w[4]) for w in words]
    blocks = [b for b in SequenceMatcher(None, want, have, autojunk=False).get_matching_blocks() if b.size >= 3]
    if sum(b.size for b in blocks) < 0.4 * max(len(want), 1):
        return []
    return [i for b in blocks for i in range(b.b, b.b + b.size)]


def _ocr_words(page) -> List[Word]:
    """Word boxes of a scanned page, in PDF points (about 2 seconds per page)."""
    import pymupdf
    import pytesseract
    from PIL import Image
    dpi = min(200, int(72 * 4500 / max(page.rect.width, page.rect.height)))   # a building plan (A0) must not take minutes
    image = Image.open(io.BytesIO(page.get_pixmap(dpi=dpi).tobytes("png")))
    d = pytesseract.image_to_data(image, lang="deu+eng", config="--oem 1 --psm 6", timeout=20, output_type=pytesseract.Output.DICT)
    s, upright = 72 / dpi, page.derotation_matrix       # the image shows the page as turned; highlights need it unturned
    return [(*(pymupdf.Rect(x * s, y * s, (x + w) * s, (y + h) * s) * upright), t) for x, y, w, h, t in
            zip(d["left"], d["top"], d["width"], d["height"], d["text"]) if t.strip()]


def highlight_pdf(path: Path, quote: str, first: int, last: Optional[int] = None) -> Tuple[bytes, Optional[int]]:
    """A copy of the PDF with the quote marked, and the page it was found on (None: not found, nothing marked).

    Only the pages of the passage are searched. The original file is never changed.
    """
    import pymupdf
    with pymupdf.open(path) as doc:
        for number in range(max(first, 1), min(max(last or first, first), len(doc)) + 1):
            page = doc[number - 1]
            words = [tuple(w[:5]) for w in page.get_text("words")]
            if sum(len(w[4]) for w in words) < 50:           # the same limit the reader uses to decide on OCR
                try:
                    words = _ocr_words(page)
                except Exception as e:  # noqa: BLE001   no Tesseract, or too slow: the page is still shown, marked from its own text
                    logger.warning("OCR for the highlight failed on page %s: %s", number, e)
            hits = _matching_words(words, quote)
            if not hits:
                continue
            lines: List = []                                  # one box per line instead of one per word
            for i in hits:
                r = pymupdf.Rect(words[i][:4])
                if lines and i - lines[-1][1] == 1 and abs(lines[-1][0].y0 - r.y0) < 3 and r.x0 >= lines[-1][0].x0:
                    lines[-1] = (lines[-1][0] | r, i)
                else:
                    lines.append((r, i))
            page.add_highlight_annot([r for r, _ in lines])
            return doc.tobytes(), number
        return path.read_bytes(), None


def render_page(path: Path, page: int, quote: str = "", last: Optional[int] = None, width: int = 1500) -> Tuple[bytes, int, int, Optional[float]]:
    """One page as a PNG, with the quote marked when it is found: (picture, page shown, pages in the file, top of the mark from 0 to 1)."""
    import pymupdf
    data, found = highlight_pdf(path, quote, page, last or page) if quote else (None, None)
    with pymupdf.open(stream=data, filetype="pdf") if data else pymupdf.open(path) as doc:
        shown = found or min(page, len(doc))
        sheet = doc[shown - 1]
        top = None
        if found:
            marks = [a.rect * sheet.rotation_matrix for a in sheet.annots(types=[pymupdf.PDF_ANNOT_HIGHLIGHT])]
            top = min(max(min(r.y0 for r in marks) / sheet.rect.height, 0.0), 1.0) if marks else None
        zoom = min(width / sheet.rect.width, 4000 / sheet.rect.height)      # a long roll or a large plan stays a sane picture
        return sheet.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png"), shown, len(doc), top
