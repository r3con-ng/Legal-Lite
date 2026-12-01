import csv
import io
import shutil
import subprocess
import threading
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pymupdf
from docx import Document as WordDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .config import Settings
from .schemas import ExtractionMethod, Quality

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_LOCK = threading.RLock()  # PyMuPDF operations must not run concurrently in threads.
PADDLE_LOCK = threading.Lock()


class DocumentError(Exception):
    def __init__(self, code: str):
        self.code = code


@dataclass(frozen=True)
class Page:
    page_number: int
    text: str
    extraction_method: ExtractionMethod
    quality: Quality
    native_text: str = ""
    ocr_text: str | None = None
    ocr_confidence: float | None = None


def safe_filename(value: str) -> str:
    value = value.replace("\\", "/").rsplit("/", 1)[-1]
    value = "".join(c for c in value if not unicodedata.category(c).startswith("C")).strip()
    return value[:190] if len(value) <= 190 else value[:175] + Path(value).suffix[:15]


def validate_upload(data: bytes, name: str, content_type: str, settings: Settings) -> tuple[str, int | None]:
    if len(data) > settings.max_upload_bytes:
        raise DocumentError("FILE_TOO_LARGE")
    if not data:
        raise DocumentError("EMPTY_FILE")
    content_type = content_type.split(";", 1)[0].lower().strip()
    ext = Path(name).suffix.lower()
    if ext == ".pdf" and content_type in {PDF, "application/octet-stream", ""} and data.startswith(b"%PDF-"):
        with PDF_LOCK, open_pdf(data) as pdf:
            count = pdf.page_count
        if count < 1:
            raise DocumentError("INVALID_PDF")
        if count > settings.max_document_pages:
            raise DocumentError("PAGE_LIMIT_EXCEEDED")
        return "pdf", count
    docx_mimes = {DOCX, "application/zip", "application/octet-stream", ""}
    if ext == ".docx" and content_type in docx_mimes and data.startswith(b"PK\x03\x04"):
        inspect_docx(data)
        return "docx", None  # Logical page count is established during extraction.
    raise DocumentError("UNSUPPORTED_FILE")


def open_pdf(data: bytes):
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except (ValueError, RuntimeError) as exc:
        raise DocumentError("INVALID_PDF") from exc
    if pdf.is_encrypted or pdf.needs_pass:
        pdf.close()
        raise DocumentError("ENCRYPTED_PDF")
    if not pdf.is_pdf or pdf.is_repaired:
        pdf.close()
        raise DocumentError("INVALID_PDF")
    return pdf


def inspect_docx(data: bytes) -> None:
    # Never unpack archives to disk, resolve external relationships, or invoke Word.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if not {"[Content_Types].xml", "word/document.xml"} <= names or len(entries) != len(names):
                raise DocumentError("INVALID_DOCX")
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > 60 * 1024 * 1024:
                raise DocumentError("DOCX_EXPANSION_LIMIT")
            for entry in entries:
                if (entry.flag_bits & 1 or entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    or entry.filename.startswith("/") or ".." in entry.filename.split("/")
                    or "\\" in entry.filename or "vbaproject" in entry.filename.casefold()):
                    raise DocumentError("INVALID_DOCX")
            if archive.getinfo("word/document.xml").file_size > 8 * 1024 * 1024:
                raise DocumentError("DOCX_EXPANSION_LIMIT")
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise DocumentError("INVALID_DOCX") from exc


def clean_text(text: str) -> str:
    return text.replace("\x00", "\uFFFD").strip()


def docx_pages(data: bytes, settings: Settings) -> list[Page]:
    try:
        doc = WordDocument(io.BytesIO(data))
        logical: list[list[str]] = [[]]
        chars = 0

        def new_page():
            # Allow a trailing break before deciding whether it creates a logical page.
            if len(logical) > settings.max_document_pages:
                raise DocumentError("PAGE_LIMIT_EXCEEDED")
            logical.append([])

        def append(text: str):
            nonlocal chars
            if text := clean_text(text):
                chars += len(text) + (2 if logical[-1] else 0)
                if chars > settings.max_extracted_chars:
                    raise DocumentError("EXTRACTED_TEXT_LIMIT")
                logical[-1].append(text)

        for item in doc.iter_inner_content():
            if isinstance(item, Paragraph):
                style_break = item.style and item.style.paragraph_format.page_break_before
                explicit_break = item.paragraph_format.page_break_before
                if logical[-1] and (explicit_break if explicit_break is not None else style_break):
                    new_page()
                # Direct XML iteration keeps inline page breaks in order, including inside hyperlinks.
                buffer = []
                for node in item._p.iter():
                    if node.tag == qn("w:t"):
                        buffer.append(node.text or "")
                    elif node.tag == qn("w:tab"):
                        buffer.append("\t")
                    elif node.tag == qn("w:br") and node.get(qn("w:type")) == "page":
                        append("".join(buffer))
                        buffer.clear()
                        new_page()
                    elif node.tag in {qn("w:br"), qn("w:cr")}:
                        buffer.append("\n")
                append("".join(buffer))
                if item._p.xpath("./w:pPr/w:sectPr"):
                    section = item._p.xpath("./w:pPr/w:sectPr/w:type")
                    if not section or section[0].get(qn("w:val")) in {"nextPage", "oddPage", "evenPage"}:
                        new_page()
            elif isinstance(item, Table):
                lines = []
                seen_cells = set()
                for row in item.rows:
                    values = []
                    for cell in row.cells:
                        if cell._tc not in seen_cells:
                            seen_cells.add(cell._tc)
                            values.append(cell.text)
                    if any(value.strip() for value in values):
                        lines.append(" | ".join(values))
                append("\n".join(lines))
        if len(logical) > 1 and not logical[-1]:
            logical.pop()
        if len(logical) > settings.max_document_pages:
            raise DocumentError("PAGE_LIMIT_EXCEEDED")
        texts = ["\n\n".join(blocks) for blocks in logical]
        return [Page(n, text, "docx", "good" if text else "empty", text) for n, text in enumerate(texts, 1)]
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("INVALID_DOCX") from exc


def render_page(page, longest_edge: int) -> bytes:
    edge = max(page.rect.width, page.rect.height)
    if edge <= 0:
        raise DocumentError("INVALID_PDF")
    zoom = min(4, longest_edge / edge)
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csRGB, alpha=False, annots=False)
    return pixmap.tobytes("png")


@lru_cache(maxsize=1)
def installed_tesseract_languages() -> frozenset[str]:
    if not shutil.which("tesseract"):
        return frozenset()
    try:
        result = subprocess.run(["tesseract", "--list-langs"], check=True, capture_output=True, timeout=3)
        return frozenset(result.stdout.decode().splitlines()[1:])
    except (subprocess.SubprocessError, OSError, ValueError):
        return frozenset()


def tesseract_ocr(png: bytes, settings: Settings, timeout: float) -> tuple[str, float | None]:
    languages = "+".join(x for x in settings.tesseract_languages.split("+") if x in installed_tesseract_languages())
    if not languages:
        return "", None
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", languages, "--psm", "3", "-c", "tessedit_create_tsv=1"],
        input=png, capture_output=True, check=True, timeout=timeout,
    )
    lines: dict[tuple, list[str]] = {}
    scores = []
    for row in csv.DictReader(io.StringIO(result.stdout.decode(errors="replace")), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row.get("level") != "5" or not (word := (row.get("text") or "").strip()):
            continue
        key = tuple(row.get(k) for k in ("block_num", "par_num", "line_num"))
        lines.setdefault(key, []).append(word)
        scores.append(max(0, min(100, float(row["conf"]))))
    return "\n".join(" ".join(words) for words in lines.values()), round(sum(scores) / len(scores) / 100, 3) if scores else None


@lru_cache(maxsize=2)
def paddle_engine(language: str):
    from paddleocr import PaddleOCR

    return PaddleOCR(lang=language, use_doc_orientation_classify=False,
                     use_doc_unwarping=False, use_textline_orientation=True, device="cpu")


def paddle_ocr(png: bytes, language: str | None) -> tuple[str, float | None]:
    import numpy as np
    from PIL import Image

    image = np.array(Image.open(io.BytesIO(png)).convert("RGB"))[:, :, ::-1].copy()
    with PADDLE_LOCK:
        results = list(paddle_engine("hi" if language == "hi" else "en").predict(image))
    texts, scores = [], []
    for result in results:
        texts.extend(result.get("rec_texts", []))
        scores.extend(result.get("rec_scores", []))
    return "\n".join(texts), round(float(sum(scores) / len(scores)), 3) if scores else None


def extract_pdf(data: bytes, settings: Settings, language: str | None) -> list[Page]:
    deadline = time.monotonic() + settings.extraction_budget_seconds
    with PDF_LOCK:
        pdf = open_pdf(data)
        count = pdf.page_count
    extracted = []
    chars = 0
    try:
        if count > settings.max_document_pages:
            raise DocumentError("PAGE_LIMIT_EXCEEDED")
        for number in range(1, count + 1):
            if time.monotonic() >= deadline:
                raise DocumentError("EXTRACTION_TIMEOUT")
            png = None
            with PDF_LOCK:
                page = pdf[number - 1]
                native = clean_text(page.get_text("text", sort=True))
                scan = sum(c.isalnum() for c in native) < 24 and (not native or bool(page.get_image_info()))
                # Reading order can be ambiguous when substantial text blocks are parallel.
                boxes = [box[:4] for box in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_TEXT)[:100]
                         if len(box[4].strip()) > 20] if native else []
                columns = any(
                    (a[2] + 16 < b[0] or b[2] + 16 < a[0]) and min(a[3], b[3]) - max(a[1], b[1]) > 18
                    for i, a in enumerate(boxes) for b in boxes[i + 1:]
                )
                ocr_enabled = settings.ocr_provider == "paddle" or (
                    settings.ocr_provider in {"auto", "tesseract"} and installed_tesseract_languages()
                )
                if scan and ocr_enabled:
                    png = render_page(page, 2200)
            result = Page(number, native, "native_pdf" if native else "no_text",
                          ("low" if scan or columns else "good") if native else "empty", native)
            if png is not None:
                try:
                    if settings.ocr_provider == "paddle":
                        ocr, confidence = paddle_ocr(png, language)
                    else:
                        timeout = max(0.1, min(settings.ocr_timeout_seconds, deadline - time.monotonic()))
                        ocr, confidence = tesseract_ocr(png, settings, timeout)
                    ocr = clean_text(ocr)
                    if ocr and len(ocr) >= len(native):
                        result = Page(number, ocr, "ocr", "good" if confidence and confidence >= 0.88 else "low",
                                      native, ocr, confidence)
                    elif ocr:
                        result = Page(number, native, "native_pdf", "low", native, ocr, confidence)
                except (subprocess.SubprocessError, OSError, ImportError, RuntimeError, ValueError):
                    pass  # The page retains native text and/or the explicit empty state.
            chars += len(result.native_text) + len(result.ocr_text or "")
            if chars > settings.max_extracted_chars:
                raise DocumentError("EXTRACTED_TEXT_LIMIT")
            extracted.append(result)
    finally:
        with PDF_LOCK:
            pdf.close()
    return extracted


def extract(data: bytes, kind: str, settings: Settings, language: str | None) -> list[Page]:
    return extract_pdf(data, settings, language) if kind == "pdf" else docx_pages(data, settings)


def preview_png(data: bytes, number: int) -> bytes:
    with PDF_LOCK, open_pdf(data) as pdf:
        return render_page(pdf[number - 1], 1400)
