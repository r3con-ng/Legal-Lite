"""Generate the non-identifying agreements, browser fallback data, and demo report."""

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import wrap

from docx import Document
from fastapi.testclient import TestClient
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from backend.app.config import Settings
from backend.app.extraction import preview_png
from backend.app.intelligence import DEMO
from backend.app.main import create_app

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "sample_docs"
PUBLIC = ROOT / "frontend" / "public" / "demo"
API = "/api/v1"


def write_originals() -> tuple[Path, Path]:
    pdf = HERE / "rental-agreement.pdf"
    canvas = Canvas(str(pdf), pagesize=A4, invariant=1)
    canvas.setTitle("Sample Rental Agreement — fictional example")
    canvas.setAuthor("Legal Lite — synthetic sample")
    word = Document()
    word.core_properties.author = "Legal Lite — synthetic sample"
    word.core_properties.title = DEMO["name"]
    height = A4[1]
    for page in (1, 2, 3):
        y = height - 84
        canvas.setStrokeColor(HexColor("#7da386"))
        canvas.setLineWidth(2)
        canvas.line(56, height - 46, A4[0] - 56, height - 46)
        if page == 1:
            word.add_heading(DEMO["name"], 0)
            word.add_paragraph(DEMO["intro"])
            canvas.setFillColor(HexColor("#184733"))
            canvas.setFont("Helvetica-Bold", 20)
            canvas.drawString(56, y, DEMO["name"])
            canvas.setFillColor(HexColor("#52685a"))
            canvas.setFont("Helvetica", 10.5)
            y -= 24
            for line in wrap(DEMO["intro"], 82):
                canvas.drawString(56, y, line)
                y -= 15
            y -= 26
        else:
            word.add_page_break()
        for ordinal, clause in enumerate(DEMO["clauses"], 1):
            if clause["page"] != page:
                continue
            heading = f"{ordinal}. {clause['heading']}"
            word.add_heading(heading, 2)
            word.add_paragraph(clause["text"])
            canvas.setFillColor(HexColor("#184733"))
            canvas.setFont("Helvetica-Bold", 13)
            canvas.drawString(56, y, heading)
            canvas.setFillColor(HexColor("#25332a"))
            canvas.setFont("Helvetica", 11)
            y -= 20
            for line in wrap(clause["text"], 82):
                canvas.drawString(56, y, line)
                y -= 16
            y -= 22
        canvas.showPage()
    canvas.save()
    docx = HERE / "rental-agreement.docx"
    word.save(docx)
    return pdf, docx


def write_demo(pdf: Path, working_directory: Path | None):
    import json

    PUBLIC.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, PUBLIC / "rental-agreement.pdf")
    for page in (1, 2, 3):
        (PUBLIC / f"page-{page}.png").write_bytes(preview_png(pdf.read_bytes(), page))

    with TemporaryDirectory(dir=working_directory, prefix="legal-lite-demo-") as temp:
        root = Path(temp)
        app = create_app(Settings(app_env="test", database_url=f"sqlite:///{root / 'demo.db'}",
                                  upload_dir=root / "private", ollama_enabled=False, ocr_provider="off"))
        with TestClient(app) as client:
            def data(response):
                response.raise_for_status()
                return response.json()["data"]

            data(client.post(f"{API}/auth/register", json={"email": "demo@example.com", "password": "synthetic-demo-password"}))
            uploaded = data(client.post(f"{API}/documents/upload", files={"file": ("Sample Rental Agreement.pdf", pdf.read_bytes(), "application/pdf")}))
            doc = f"{API}/documents/{uploaded['document_id']}"
            job = data(client.post(f"{doc}/analyze", json={}))
            analysis = f"{API}/analyses/{job['analysis_id']}"
            payload = {"document": data(client.get(doc)), "analysis": data(client.get(analysis)),
                       "clauses": data(client.get(f"{analysis}/clauses")), "pages": data(client.get(f"{doc}/pages"))}
            payload["examples"] = []
            for row in DEMO["questions"]:
                questions = {lang: row[lang] for lang in ("en", "hi")}
                answers = {lang: data(client.post(f"{doc}/chat", json={"message": text, "language": lang}))
                           for lang, text in questions.items()}
                payload["examples"].append({"topic": row["topic"], "questions": questions, "answers": answers})
            ids = set(payload["analysis"]["legal_source_ids"])
            ids.update(c["source_id"] for entry in payload["examples"] for answer in entry["answers"].values()
                       for c in answer["citations"] if c["source_id"])
            payload["sources"] = [data(client.get(f"{API}/legal-sources/{key}")) for key in sorted(ids)]
            report = data(client.post(f"{analysis}/reports"))["report_id"]
            report_file = client.get(f"{API}/reports/{report}/download")
            report_file.raise_for_status()
            (PUBLIC / "review.pdf").write_bytes(report_file.content)
            (ROOT / "frontend" / "lib" / "demo.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--temp-dir", type=Path)
    parser.add_argument("--originals-only", action="store_true")
    args = parser.parse_args()
    original, _ = write_originals()
    if not args.originals_only:
        write_demo(original, args.temp_dir)
