import io
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from PIL import Image, ImageDraw, ImageFont, features

from backend.app.extraction import DocumentError, docx_pages, extract_pdf, installed_tesseract_languages


def test_docx_paragraphs_tables_and_logical_breaks(settings):
    doc = Document()
    doc.add_heading("Maintenance", level=2)
    doc.add_paragraph("The parties will discuss the costs.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Repair"
    table.cell(0, 1).text = "Landlord"
    doc.add_page_break()
    doc.add_heading("Deposit", level=2)
    doc.add_paragraph("The deposit is returned within 10 days of handover.")
    data = io.BytesIO()
    doc.save(data)
    pages = docx_pages(data.getvalue(), settings)
    assert [p.page_number for p in pages] == [1, 2]
    assert pages[0].text.index("Maintenance") < pages[0].text.index("parties") < pages[0].text.index("Repair | Landlord")
    assert pages[1].text.startswith("Deposit")
    with pytest.raises(DocumentError, match="PAGE_LIMIT_EXCEEDED"):
        docx_pages(data.getvalue(), settings.model_copy(update={"max_document_pages": 1}))


def test_docx_merged_cells_and_trailing_break_do_not_duplicate_text_or_pages(settings):
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).merge(table.cell(1, 1)).text = "Repairs are the landlord's responsibility."
    doc.add_page_break()
    data = io.BytesIO()
    doc.save(data)
    pages = docx_pages(data.getvalue(), settings.model_copy(update={"max_document_pages": 1}))
    assert [page.text for page in pages] == ["Repairs are the landlord's responsibility."]


def test_rotated_native_multiple_columns_and_blank_page(settings):
    with pymupdf.open() as pdf:
        a = pdf.new_page()
        a.insert_text((50, 90), "Rent is payable by the fifth day of every month.")
        a.set_rotation(90)
        b = pdf.new_page()
        b.insert_text((35, 90), "Long left text column about rent.\nRead this original phrase.")
        b.insert_text((330, 90), "Long right text column about repairs.\nRead this exact wording.")
        pdf.new_page()
        pages = extract_pdf(pdf.tobytes(), settings, "en")
    assert "fifth day" in pages[0].text and pages[0].extraction_method == "native_pdf"
    assert "about rent" in pages[1].text and "about repairs" in pages[1].text and pages[1].quality == "low"
    assert not pages[2].text and pages[2].quality == "empty"


def test_real_scanned_page_ocr(settings):
    if "eng" not in installed_tesseract_languages():
        pytest.skip("Install Tesseract English traineddata to verify the real OCR path")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 44)
    except OSError:
        pytest.skip("DejaVuSans is needed for the synthetic scan test")
    img = Image.new("RGB", (1260, 720), "white")
    draw = ImageDraw.Draw(img)
    draw.multiline_text((110, 90), "SYNTHETIC RENTAL AGREEMENT\n\nThe monthly rent is INR 12000.\nThe security deposit is refundable.",
                         fill="black", font=font, spacing=22)
    data = raster_pdf(img)
    scanned = extract_pdf(data, settings.model_copy(update={"ocr_provider": "tesseract"}), "en")[0]
    assert scanned.extraction_method == "ocr"
    assert "rent is INR 12000" in scanned.text and scanned.ocr_text == scanned.text and not scanned.native_text
    assert scanned.ocr_confidence and 0.6 < scanned.ocr_confidence <= 1
    no_ocr = extract_pdf(data, settings, "en")[0]
    assert no_ocr.extraction_method == "no_text" and no_ocr.quality == "empty"


def raster_pdf(image):
    blob = io.BytesIO()
    image.save(blob, format="PNG")
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=630, height=360)
        page.insert_image(page.rect, stream=blob.getvalue())
        return pdf.tobytes()


def test_hindi_scan_ocr(settings):
    if "hin" not in installed_tesseract_languages() or not features.check("raqm"):
        pytest.skip("Tesseract Hindi data and Pillow RAQM are needed to verify Hindi OCR")
    dirs = [settings.report_font_dir] if settings.report_font_dir else [Path("/usr/share/fonts/truetype/noto"), Path("/usr/share/fonts/noto")]
    font = next((p / "NotoSansDevanagari-Regular.ttf" for p in dirs if (p / "NotoSansDevanagari-Regular.ttf").is_file()), None)
    if font is None:
        pytest.skip("Static Noto Sans Devanagari is needed for the synthetic scan")
    image = Image.new("RGB", (1260, 720), "white")
    ImageDraw.Draw(image).multiline_text((110, 90), "किराया 12000 रुपये हर महीने देना है।\nकिरायेदार सुरक्षा जमा देगा।",
                                        fill="black", font=ImageFont.truetype(str(font), 56), spacing=26)
    page = extract_pdf(raster_pdf(image), settings.model_copy(update={"ocr_provider": "tesseract"}), "hi")[0]
    assert page.extraction_method == "ocr" and page.ocr_confidence is not None
    assert "किराया" in page.text and "12000" in page.text and "सुरक्षा जमा" in page.text


def test_low_confidence_scan_stays_marked_uncertain(settings, monkeypatch):
    monkeypatch.setattr("backend.app.extraction.installed_tesseract_languages", lambda: {"eng"})
    monkeypatch.setattr("backend.app.extraction.tesseract_ocr", lambda *_: ("The deposit may be refunded.", 0.55))
    image = Image.new("RGB", (1260, 720), "white")
    page = extract_pdf(raster_pdf(image), settings.model_copy(update={"ocr_provider": "tesseract"}), "en")[0]
    assert page.extraction_method == "ocr" and page.quality == "low" and page.ocr_confidence == 0.55
