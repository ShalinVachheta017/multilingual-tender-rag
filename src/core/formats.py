"""Read the non-PDF tender files as pages, so they can be chunked and searched like PDFs.

    .docx / .docm   paragraphs and tables, cut into parts of about 3,000 characters
    .xlsx / .xlsm   one part per sheet, one line per row ("cell | cell | cell")
    .x83            GAEB DA XML bill of quantities (Leistungsverzeichnis): one line per item with its
                    number, quantity, unit and text, under its section headings; 25 items per part

A "page" here is a part number, not a printed page: the citation [file.x83:p3] means part 3.
Not read: .d83 / .p83 (older fixed-width GAEB), .doc, .rtf, drawings and images.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, List
from xml.etree import ElementTree as ET

from .domain import DocumentPage

SUFFIXES = {".docx", ".docm", ".xlsx", ".xlsm", ".x83"}
PART_CHARS = 3000
ITEMS_PER_PART = 25


def _parts(lines: Iterable[str], path: Path, limit: int = PART_CHARS) -> List[DocumentPage]:
    pages, buf, size = [], [], 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if buf and size + len(line) > limit:
            pages.append(DocumentPage(len(pages) + 1, "\n".join(buf), path))
            buf, size = [], 0
        buf.append(line)
        size += len(line) + 1
    if buf:
        pages.append(DocumentPage(len(pages) + 1, "\n".join(buf), path))
    return pages


def read_docx(path: Path) -> List[DocumentPage]:
    """A Word file: paragraphs first, then the tables."""
    import docx
    document = docx.Document(str(path))
    lines = []
    for paragraph in document.paragraphs:
        lines.append(paragraph.text)
    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                text = cell.text.strip()
                if text and text not in cells:           # merged cells repeat
                    cells.append(text)
            lines.append(" | ".join(cells))
    return _parts(lines, path)


def read_xlsx(path: Path) -> List[DocumentPage]:
    """An Excel file: one part per sheet, one line per row."""
    import openpyxl
    workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    pages = []
    try:
        for sheet in workbook.worksheets:
            lines = [f"Tabelle: {sheet.title}"]
            for row in sheet.iter_rows(values_only=True):
                cells = []
                for value in row:
                    if value is not None and str(value).strip():
                        cells.append(str(value).strip())
                if cells:
                    lines.append(" | ".join(cells))
            text = "\n".join(lines)
            if len(text) > len(sheet.title) + 10:        # skip empty sheets
                pages.append(DocumentPage(len(pages) + 1, text, path))
    finally:
        workbook.close()
    return pages


def _text(element) -> str:
    """All text inside an XML element, with single spaces. "" when the element is missing."""
    if element is None:
        return ""
    pieces = []
    for text in element.itertext():
        if text.strip():
            pieces.append(text.strip())
    return " ".join(" ".join(pieces).split())


def read_x83(path: Path) -> List[DocumentPage]:
    """A GAEB X83 file (XML): the bill of quantities, one line per position."""
    root = ET.parse(str(path)).getroot()
    lines: List[str] = []
    _walk_x83(root, [], "", lines)

    item_lines = []                                     # where each position starts
    for index, line in enumerate(lines):
        if line.startswith("Pos. "):
            item_lines.append(index)
    if not item_lines:
        return _parts(lines, path)

    pages = []
    start = 0
    for count in range(ITEMS_PER_PART, len(item_lines), ITEMS_PER_PART):    # cut after every 25th item
        end = item_lines[count]
        pages.append(DocumentPage(len(pages) + 1, "\n".join(lines[start:end]), path))
        start = end
    pages.append(DocumentPage(len(pages) + 1, "\n".join(lines[start:]), path))
    return pages


def _walk_x83(node, numbers: List[str], heading: str, lines: List[str]) -> None:
    """Go through the XML tree and add one line per category and position."""
    for child in node:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "BoQCtgy":                            # a category such as "01 Earthworks"
            label = _text(child.find("{*}LblTx"))
            number = numbers + [child.get("RNoPart", "")]
            lines.append(f"## {'.'.join(number)} {label}".strip())
            _walk_x83(child, number, label, lines)
        elif tag == "Item":                             # a position: number | quantity | description
            number = ".".join(numbers + [child.get("RNoPart", "")])
            quantity = _text(child.find("{*}Qty"))
            unit = _text(child.find("{*}QU"))
            description = _text(child.find("{*}Description"))
            lines.append(f"Pos. {number} | {quantity} {unit} | {description}".replace("|  |", "|"))
        elif tag in ("BoQ", "BoQBody", "Itemlist", "Award"):
            _walk_x83(child, numbers, heading, lines)


def read_pages(path: Path) -> List[DocumentPage]:
    suffix = Path(path).suffix.lower()
    if suffix in (".docx", ".docm"):
        return read_docx(path)
    if suffix in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if suffix == ".x83":
        return read_x83(path)
    raise ValueError(f"No reader for {suffix}")
