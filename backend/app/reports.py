import io
import re
import threading
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .db import as_utc, utcnow
from .intelligence import DISCLAIMER
from .schemas import AnalysisInfo, ClauseInfo, LegalSourceInfo

REPORT_LOCK = threading.Lock()
ACCENT = colors.HexColor("#a9301b")
INK = colors.HexColor("#161b27")
MUTED = colors.HexColor("#535967")


@lru_cache(maxsize=4)
def load_fonts(font_dir: Path | None) -> tuple[str, str, str]:
    candidates = [font_dir] if font_dir else [Path("/usr/share/fonts/truetype/noto"), Path("/usr/share/fonts/noto")]
    for directory in candidates:
        if directory is None:
            continue
        names = ("NotoSans-Regular", "NotoSans-Bold", "NotoSansDevanagari-Regular")
        if all((directory / f"{name}.ttf").is_file() for name in names):
            for name in names:
                pdfmetrics.registerFont(TTFont(name, str(directory / f"{name}.ttf"), shapable=True))
            return names
    raise FileNotFoundError("Noto Sans and Noto Sans Devanagari report fonts are required")


def create_pdf(filename: str, analysis: AnalysisInfo, clauses: list[ClauseInfo], sources: list[LegalSourceInfo],
               font_dir: Path | None) -> bytes:
    # Fonts are registered and subset globally by ReportLab; serialize report builds.
    with REPORT_LOCK:
        regular, bold, hindi = load_fonts(font_dir)
        result = io.BytesIO()
        doc = SimpleDocTemplate(result, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=52, bottomMargin=44,
                                title="Legal Lite — Agreement review", author="Legal Lite")
        body = ParagraphStyle("body", fontName=regular, fontSize=10, leading=16, textColor=INK, spaceAfter=6, shaping=True)
        muted = ParagraphStyle("muted", parent=body, fontSize=9, leading=14, textColor=MUTED)
        title = ParagraphStyle("title", parent=body, fontName=bold, fontSize=24, leading=30, textColor=INK, spaceAfter=10,
                               keepWithNext=True)
        heading = ParagraphStyle("h2", parent=body, fontName=bold, fontSize=14, leading=19, textColor=ACCENT, spaceBefore=14,
                                 keepWithNext=True)
        minor = ParagraphStyle("h3", parent=body, fontName=bold, spaceBefore=7, keepWithNext=True)
        story = []

        def p(text: str, style=body):
            clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
            # Keep Hindi words intact so HarfBuzz can shape conjuncts and vowel signs.
            parts = re.split(r"([\u0900-\u097f\u200c\u200d]+(?: +[\u0900-\u097f\u200c\u200d]+)*)", clean)
            markup = "".join(f'<font name="{hindi}">{escape(bit)}</font>' if i % 2 else escape(bit)
                             for i, bit in enumerate(parts)).replace("\n", "<br/>")
            story.append(Paragraph(markup, style))

        p("Agreement review", title)
        p(filename, minor)
        p(f"Generated {utcnow():%d %b %Y, %H:%M UTC}  ·  Analysis {analysis.analysis_id}", muted)
        p(f"Analyzed {as_utc(analysis.completed_at or analysis.created_at):%d %b %Y, %H:%M UTC}  ·  "
           f"{analysis.model_name or 'n/a'} ({analysis.model_provider or 'unknown'})", muted)
        if analysis.used_fallback:
            p("Some explanations used an offline fallback. Review all original wording.", muted)
        p(DISCLAIMER, muted)
        p("Summary", heading)
        for value in (analysis.summary or {}).values():
            p(value)
        p("Clauses and explanations", heading)
        for clause in clauses:
            page = str(clause.page_start) if clause.page_start == clause.page_end else f"{clause.page_start}–{clause.page_end}"
            p(f"{clause.position}. {clause.title}  ·  Source page {page}", minor)
            p("Original extracted wording", muted)
            p(clause.original_text)
            for language, explanation in clause.explanations.items():
                tag = "English" if language == "en" else "Hindi"
                tag += " (review alongside original)" if explanation.uncertain else ""
                p(f"{tag}: {explanation.plain_language}")
                for point in explanation.key_points:
                    p(f"• {point}")
        p("Attention flags", heading)
        if not analysis.observations:
            p("No review prompts were generated. This does not certify the agreement.")
        for item in analysis.observations:
            p(f"{item.title}  ·  {item.level.title()}  ·  Source page {item.page_number}", minor)
            p(f"{item.category.replace('_', ' ').title()} · {item.confidence} confidence · {item.origin}", muted)
            p(item.reason)
            p(f"“{item.supporting_excerpt}”", muted)
            p(f"Question to ask: {item.suggested_question}")
            if item.legal_source_ids:
                p(f"Background references: {', '.join(item.legal_source_ids)}", muted)
        p("Legal source references", heading)
        if not sources:
            p("No legal background sources were attached to this analysis.", muted)
        for source in sources:
            p(f"{source.title}, {source.provision}", minor)
            p(f"{source.publisher} · {source.jurisdiction} · {source.source_id}", muted)
            p(source.overview)
            story.append(Paragraph(f"<link href={quoteattr(source.url)}>Official India Code record</link>", muted))
            if archived := source.version_metadata.get("archive_url"):
                label = f"Archived India Code PDF · p. {source.version_metadata['pdf_pages']}"
                story.append(Paragraph(f"<link href={quoteattr(archived)}>{escape(label)}</link>", muted))
        story.append(Spacer(1, 12))
        p(DISCLAIMER, muted)

        def page_footer(canvas, _):
            canvas.setStrokeColor(colors.HexColor("#dedee3"))
            canvas.line(48, 37, A4[0] - 48, 37)
            canvas.setFont(regular, 8)
            canvas.setFillColor(MUTED)
            canvas.drawString(48, 24, "LEGAL LITE   /   PRIVATE DOCUMENT REVIEW   /   NOT LEGAL ADVICE")
            canvas.drawRightString(A4[0] - 48, 24, str(canvas.getPageNumber()))

        doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
        return result.getvalue()
