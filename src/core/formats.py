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
    import docx
    d = docx.Document(str(path))
    lines = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            cells = list(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip()))  # merged cells repeat
            lines.append(" | ".join(cells))
    return _parts(lines, path)


def read_xlsx(path: Path) -> List[DocumentPage]:
    import openpyxl
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    pages = []
    try:
        for ws in wb.worksheets:
            rows = [" | ".join(str(v).strip() for v in row if v is not None and str(v).strip())
                    for row in ws.iter_rows(values_only=True)]
            text = "\n".join([f"Tabelle: {ws.title}"] + [r for r in rows if r])
            if len(text) > len(ws.title) + 10:
                pages.append(DocumentPage(len(pages) + 1, text, path))
    finally:
        wb.close()
    return pages


def _text(el) -> str:
    return " ".join(" ".join(t.strip() for t in el.itertext() if t.strip()).split()) if el is not None else ""


def read_x83(path: Path) -> List[DocumentPage]:
    root = ET.parse(str(path)).getroot()
    lines: List[str] = []

    def walk(node, numbers: List[str], heading: str) -> None:
        for child in node:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "BoQCtgy":
                label = _text(child.find("{*}LblTx"))
                no = numbers + [child.get("RNoPart", "")]
                lines.append(f"## {'.'.join(no)} {label}".strip())
                walk(child, no, label)
            elif tag == "Item":
                no = ".".join(numbers + [child.get("RNoPart", "")])
                qty, unit = _text(child.find("{*}Qty")), _text(child.find("{*}QU"))
                desc = _text(child.find("{*}Description"))
                lines.append(f"Pos. {no} | {qty} {unit} | {desc}".replace("|  |", "|"))
            elif tag in ("BoQ", "BoQBody", "Itemlist", "Award"):
                walk(child, numbers, heading)

    walk(root, [], "")
    items = [i for i, line in enumerate(lines) if line.startswith("Pos. ")]
    if not items:
        return _parts(lines, path)
    pages, start = [], 0
    for k in range(ITEMS_PER_PART, len(items), ITEMS_PER_PART):  # cut after every 25th item
        end = items[k]
        pages.append(DocumentPage(len(pages) + 1, "\n".join(lines[start:end]), path))
        start = end
    pages.append(DocumentPage(len(pages) + 1, "\n".join(lines[start:]), path))
    return pages


def read_pages(path: Path) -> List[DocumentPage]:
    suffix = Path(path).suffix.lower()
    if suffix in (".docx", ".docm"):
        return read_docx(path)
    if suffix in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if suffix == ".x83":
        return read_x83(path)
    raise ValueError(f"No reader for {suffix}")
