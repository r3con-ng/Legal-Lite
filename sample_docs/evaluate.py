"""Measure synthetic regression and optional local model results; never use real agreements."""

import argparse
import json
import os
import time
from collections import Counter
from pathlib import Path

from backend.app.clauses import TextMap, compact, review_clause
from backend.app.config import Settings
from backend.app.db import Base, make_engine, session_factory
from backend.app.extraction import Page, extract_pdf
from backend.app.intelligence import DEMO, analyze_pages, answer_question
from backend.app.models import PROMPT_VERSION, ModelUnavailable, Ollama, numbers
from backend.app.schemas import AnalyzeRequest
from backend.app.sources import build_embeddings, retrieve_legal, seed_sources

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "evaluation.json"


def source_id(section: int | None) -> str | None:
    return f"in-tpa-1882-s{section}" if section else None


def check_retrieval(rows, db, vectors=None, *, include_keywords=True):
    details = []
    for index, row in enumerate(rows):
        options = {"vector": vectors[0][index], "embedding_model": vectors[1]} if vectors else {}
        hits = retrieve_legal(db, row["query"] if include_keywords else "", **options)
        ranked = [hit.source.source_id for hit in hits]
        expected = source_id(row["section"])
        details.append({"id": row["id"], "expected": expected, "hits": ranked,
                        "top1": (ranked[0] if ranked else None) == expected,
                        "top3": expected in ranked if expected else not ranked})
    return {"top1": sum(row["top1"] for row in details), "top3": sum(row["top3"] for row in details),
            "total": len(rows), "details": details}


def check_rules(rows):
    totals = Counter()
    details = []
    for row in rows:
        observation = review_clause(row["category"], row["text"])
        predicted, expected = observation is not None, row["flag"]
        tag = ("TP" if predicted else "FN") if expected else ("FP" if predicted else "TN")
        totals[tag] += 1
        details.append({"id": row["id"], "outcome": tag,
                        "exact_evidence": observation.excerpt in row["text"] if observation else None})
    return {"counts": dict(totals), "precision": totals["TP"] / (totals["TP"] + totals["FP"] or 1),
            "recall": totals["TP"] / (totals["TP"] + totals["FN"] or 1), "details": details}


def check_demo(rows, settings, lookup):
    pages = extract_pdf((ROOT / "sample_docs" / "rental-agreement.pdf").read_bytes(), settings, "en")
    source = TextMap.from_pages(page.text for page in pages)
    result = analyze_pages(pages, AnalyzeRequest(), None, lookup, settings)
    titles, by_id = {c.title: c for c in result.clauses}, {c.clause_id: c for c in result.clauses}
    flags_valid = all(flag.supporting_excerpt in by_id[flag.clause_id].original_text
                      and source.page_at(by_id[flag.clause_id].offset_start +
                                         by_id[flag.clause_id].original_text.index(flag.supporting_excerpt)) == flag.page_number
                      for flag in result.observations)
    spans = []
    for index, row in enumerate(DEMO["clauses"], 1):
        item = titles.get(row["heading"])
        span_ok = bool(item and item.page_start == item.page_end == row["page"] and item.category == row["category"]
                       and compact(item.original_text) == f"{index}. {row['heading']} {row['text']}"
                       and item.original_text == source.text[item.offset_start:item.offset_end])
        numeric_ok = bool(item and all(numbers(item.explanations[lang].plain_language) == numbers(row["text"])
                                       for lang in ("en", "hi")))
        spans.append({"clause": row["heading"], "span_ok": span_ok, "numeric_ok": numeric_ok})

    prepared = [{"id": f"sample-{item['topic']}-{lang}", "question": item[lang], "lang": lang,
                 "clause": DEMO["clauses"][item["clause"] - 1]["heading"], "prepared": True}
                for item in DEMO["questions"] for lang in ("en", "hi")]
    answers = []
    for row in [*prepared, *rows]:
        refs = {ref.source_id: ref for ref in lookup(row["question"])}
        text, limited, cites = answer_question(row["question"], row["lang"], result.clauses, list(refs.values()), source, None)
        document = [cite for cite in cites if cite.type == "document_clause"]
        legal = [cite for cite in cites if cite.type == "legal_source"]
        target = titles.get(row["clause"])
        expected_doc = document[0].clause_id == target.clause_id if document and target else not (document or target)
        exact = all(c.excerpt in by_id[c.clause_id].original_text and c.page_number == source.page_at(
            by_id[c.clause_id].offset_start + by_id[c.clause_id].original_text.index(c.excerpt)) for c in document)
        exact = exact and all(c.source_id in refs and c.excerpt in refs[c.source_id].overview for c in legal)
        expected_source = source_id(row.get("section"))
        expected_legal = any(c.source_id == expected_source for c in legal) if expected_source else not legal
        qualified = True if row.get("prepared") or not target else "may not answer" in text
        answers.append({"id": row["id"], "passed": bool(limited and exact and expected_doc and expected_legal and qualified),
                        "citations": len(cites)})
    return {"numbered_spans": sum(row["span_ok"] for row in spans), "numeric_pairs": sum(row["numeric_ok"] for row in spans),
            "numbered_total": len(spans), "flags": len(result.observations), "flags_have_exact_evidence": flags_valid,
            "chat_passed": sum(row["passed"] for row in answers), "chat_total": len(answers), "chat_details": answers}


def check_model(rows, model, settings, lookup):
    details = []
    for row in rows:
        page = Page(1, row["text"], "native_pdf", "good", row["text"])
        start = time.monotonic()
        result = analyze_pages([page], AnalyzeRequest(include_risk_observations=False), model, lookup, settings)
        details.append({"id": row["id"], "seconds": round(time.monotonic() - start, 2),
                        "accepted": not result.used_fallback, "human_review_focus": row["focus"],
                        "output": result.clauses[0].model_dump(include={"original_text", "explanations"}, mode="json")})
    return {"model": model.name, "prompt_version": PROMPT_VERSION,
            "bilingual_accepted": sum(row["accepted"] for row in details),
            "total": len(rows), "details": details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true", help="Try live bilingual generation with the configured local Ollama.")
    parser.add_argument("--model-case", action="append", help="Run just these live clause case IDs (repeatable).")
    parser.add_argument("--vectors", action="store_true",
                        help="Evaluate local embeddings in a disposable, migrated EVAL_POSTGRES_URL database (rolls back).")
    args = parser.parse_args()
    settings = Settings(ocr_provider="off")
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    model = Ollama(settings)
    clauses, queries = fixture["clause_cases"], fixture["retrieval_cases"]
    if args.model_case and (not args.ollama or set(args.model_case) - {row["id"] for row in clauses}):
        parser.error("--model-case requires --ollama and a known clause case ID")
    if args.ollama:
        try:
            model.post("/api/show", {"model": model.name}, timeout=5)
        except ModelUnavailable:
            parser.error("Live generation requires a reachable local Ollama with OLLAMA_MODEL already pulled")
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    with session_factory(engine).begin() as db:
        seed_sources(db)

        def lookup(query):
            return [hit.source for hit in retrieve_legal(db, query)]

        output = {"demo": check_demo(fixture["extra_chat_cases"], settings, lookup),
                  "rules": check_rules(clauses), "keywords": check_retrieval(queries, db)}
        if args.ollama:
            selected = [row for row in clauses if not args.model_case or row["id"] in args.model_case]
            output["local_generation"] = check_model(selected, model, settings, lookup)
    engine.dispose()
    if args.vectors:
        url = os.getenv("EVAL_POSTGRES_URL", "")
        if not url.startswith("postgresql+psycopg://"):
            parser.error("Set EVAL_POSTGRES_URL to a disposable, migrated PostgreSQL/pgvector database")
        engine = make_engine(url)
        with session_factory(engine)() as db:
            seed_sources(db)
            count = build_embeddings(db, model)
            vectors = model.embed([row["query"] for row in queries], timeout=180)
            batch = (vectors, model.embedding_name)
            metadata = {"embedded_provisions": count, "embedding_model": model.embedding_name}
            output["vector_only"] = {**metadata, **check_retrieval(queries, db, batch, include_keywords=False)}
            output["hybrid"] = {**metadata, **check_retrieval(queries, db, batch)}
        engine.dispose()
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
