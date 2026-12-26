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

from .io import PDF_LOCK

logger = logging.getLogger(__name__)
MIN_CHARS = 4            # "40 mm" is the shortest useful quote


_INSIDE_A_NUMBER = re.compile(r"(?<=\d)(?:[.,:]|\. | ?[/\-] ?)(?=\d)")   # 18.04.2023, 1.500, "06.04. 2023", "65 / 10"
_BETWEEN_NUMBERS = re.compile(r"(?<=\d)[\W_]+(?=\d)")


def squash(text: str) -> str:
    """Lower-case letters and digits only. Two separate numbers stay apart ("2023, 11:00" -> "2023|1100"),
    or the date in front of a time would look like part of a longer number and never be found."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = _BETWEEN_NUMBERS.sub("|", _INSIDE_A_NUMBER.sub("", text))
    return re.sub(r"[^\w|]+|_+|(?<!\d)\||\|(?!\d)", "", text)


def find_squashed(quote: str, text: str) -> int:
    """Position of the squashed quote in the squashed text, or -1. A number is never matched inside a longer number."""
    if not quote:
        return -1
    position = text.find(quote)
    while position >= 0:
        before = text[position - 1: position]
        after = text[position + len(quote): position + len(quote) + 1]
        cuts_a_number_in_front = quote[0].isdigit() and before.isdigit()
        cuts_a_number_behind = quote[-1].isdigit() and after.isdigit()
        if not cuts_a_number_in_front and not cuts_a_number_behind:
            return position
        position = text.find(quote, position + 1)
    return -1


def contains(text: str, quote: str) -> bool:
    """True when every part of the quote ("a ... b" has two) stands word for word in the text."""
    parts = []
    for part in re.split(r"\.{3,}|…|\[\.\.\.\]", quote or ""):
        if squash(part):
            parts.append(squash(part))
    if not parts:
        return False
    length = 0
    for part in parts:
        length += len(part)
    if length < MIN_CHARS:
        return False
    body = squash(text)
    for part in parts:
        if find_squashed(part, body) < 0:
            return False
    return True


Word = Tuple[float, float, float, float, str]


def _matching_words(words: List[Word], quote: str) -> List[int]:
    """Indexes of the words on the page that make up the quote: exact first, else the longer runs they share."""
    # 1. Exact: the whole page as one run of letters; for every letter remember which word it belongs to.
    body = ""
    word_of_letter = []
    for index, word in enumerate(words):
        letters = squash(word[4])
        # the same boundary as inside one text: two numbers in neighbouring words are not one number
        if body and letters and body[-1].isdigit() and letters[0].isdigit() and not words[index - 1][4].endswith("."):
            body += "|"
            word_of_letter.append(index)
        for letter in letters:
            body += letter
            word_of_letter.append(index)

    found = set()
    for part in re.split(r"\.{3,}|…", quote):
        part = squash(part)
        if not part:
            continue
        position = find_squashed(part, body)
        if position >= 0:
            found.update(word_of_letter[position: position + len(part)])
    if found:
        return sorted(found)

    # 2. Not exact: runs of at least 3 equal words. They must cover 40% of the quote.
    wanted = []
    for word in quote.split():
        wanted.append(squash(word))
    on_page = []
    for word in words:
        on_page.append(squash(word[4]))
    matcher = SequenceMatcher(None, wanted, on_page, autojunk=False)
    indexes = []
    for block in matcher.get_matching_blocks():
        if block.size >= 3:
            indexes.extend(range(block.b, block.b + block.size))
    if len(indexes) < 0.4 * max(len(wanted), 1):
        return []
    return indexes


def _ocr_words(page) -> List[Word]:
    """Word boxes of a scanned page, in PDF points (about 2 seconds per page)."""
    import pymupdf
    import pytesseract
    from PIL import Image
    dpi = min(200, int(72 * 4500 / max(page.rect.width, page.rect.height)))   # a building plan (A0) must not take minutes
    image = Image.open(io.BytesIO(page.get_pixmap(dpi=dpi).tobytes("png")))
    data = pytesseract.image_to_data(image, lang="deu+eng", config="--oem 1 --psm 6", timeout=20,
                                     output_type=pytesseract.Output.DICT)
    scale = 72 / dpi                                  # picture pixels -> PDF points
    upright = page.derotation_matrix                  # the image shows the page as turned; highlights need it unturned

    words = []
    for x, y, width, height, text in zip(data["left"], data["top"], data["width"], data["height"], data["text"]):
        if not text.strip():
            continue
        box = pymupdf.Rect(x * scale, y * scale, (x + width) * scale, (y + height) * scale) * upright
        words.append((*box, text))
    return words


def _page_words(page, number: int) -> List[Word]:
    """The words of a page with their boxes; a scanned page is read with OCR."""
    words = []
    letters = 0
    for word in page.get_text("words"):
        words.append(tuple(word[:5]))
        letters += len(word[4])
    if letters < 50:                                  # the same limit the reader uses to decide on OCR
        try:
            words = _ocr_words(page)
        except Exception as e:  # noqa: BLE001   no Tesseract, or too slow: the page is still shown, marked from its own text
            logger.warning("OCR for the highlight failed on page %s: %s", number, e)
    return words


def _line_boxes(words: List[Word], hits: List[int]) -> list:
    """One box per line instead of one per word."""
    import pymupdf
    lines: list = []                                  # [box, index of its last word]
    for index in hits:
        box = pymupdf.Rect(words[index][:4])
        if lines:
            last_box, last_index = lines[-1]
            next_word = index - last_index == 1
            same_line = abs(last_box.y0 - box.y0) < 3 and box.x0 >= last_box.x0
            if next_word and same_line:
                lines[-1] = [last_box | box, index]   # make the box wider
                continue
        lines.append([box, index])
    boxes = []
    for box, _ in lines:
        boxes.append(box)
    return boxes


def highlight_pdf(path: Path, quote: str, first: int, last: Optional[int] = None) -> Tuple[bytes, Optional[int]]:
    """A copy of the PDF with the quote marked, and the page it was found on (None: not found, nothing marked).

    Only the pages of the passage are searched. The original file is never changed.
    """
    import pymupdf
    with PDF_LOCK, pymupdf.open(path) as doc:
        start = max(first, 1)
        end = min(max(last or first, first), len(doc))
        for number in range(start, end + 1):
            page = doc[number - 1]
            words = _page_words(page, number)
            hits = _matching_words(words, quote)
            if not hits:
                continue
            page.add_highlight_annot(_line_boxes(words, hits))
            return doc.tobytes(), number
        return path.read_bytes(), None


def render_page(path: Path, page: int, quote: str = "", last: Optional[int] = None, width: int = 1500) -> Tuple[bytes, int, int, Optional[float]]:
    """One page as a PNG, with the quote marked when it is found: (picture, page shown, pages in the file, top of the mark from 0 to 1)."""
    with PDF_LOCK:
        return _render(path, page, quote, last, width)


def _render(path: Path, page: int, quote: str, last: Optional[int], width: int) -> Tuple[bytes, int, int, Optional[float]]:
    import pymupdf
    data, found = None, None
    if quote:
        data, found = highlight_pdf(path, quote, page, last or page)
    if data:
        opened = pymupdf.open(stream=data, filetype="pdf")
    else:
        opened = pymupdf.open(path)

    with opened as doc:
        shown = found or min(page, len(doc))
        sheet = doc[shown - 1]
        top = None
        if found:
            tops = []                                 # upper edge of every mark, as the page is shown
            for mark in sheet.annots(types=[pymupdf.PDF_ANNOT_HIGHLIGHT]):
                tops.append((mark.rect * sheet.rotation_matrix).y0)
            if tops:
                top = min(max(min(tops) / sheet.rect.height, 0.0), 1.0)
        zoom = min(width / sheet.rect.width, 4000 / sheet.rect.height)      # a long roll or a large plan stays a sane picture
        picture = sheet.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
        return picture, shown, len(doc), top
