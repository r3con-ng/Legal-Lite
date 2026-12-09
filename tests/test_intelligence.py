import json
import re
from pathlib import Path

import httpx
import pytest
from conftest import API, SAMPLE, data, expect_error, register, review, upload

from backend.app.clauses import TextMap, classify, compact, review_clause, segment
from backend.app.config import Settings
from backend.app.extraction import Page, extract_pdf
from backend.app.intelligence import (
    DEMO,
    DraftCitation,
    LocalDraft,
    ModelObservation,
    analyze_pages,
    model_observations,
    rank_clauses,
    render_explanation,
    resolve_citations,
)
from backend.app.models import (
    CLOUD_WORDS,
    CloudProvider,
    InvalidModelOutput,
    ModelUnavailable,
    Ollama,
    generate,
    numbers,
)
from backend.app.schemas import AnalyzeRequest, ClauseInfo, TranslationInfo
from backend.app.sources import retrieve_legal

RULE_CASES = json.loads((Path(__file__).parent / "fixtures/evaluation.json").read_text(encoding="utf-8"))["clause_cases"]


@pytest.mark.parametrize("case", RULE_CASES, ids=lambda row: row["id"])
def test_synthetic_rule_benchmark_cases(case):
    observation = review_clause(case["category"], case["text"])
    assert (observation is not None) == case["flag"]
    if observation:
        assert observation.excerpt in case["text"]


@pytest.mark.parametrize(("category", "flagged", "clear"), [
    ("deposit", "The deposit is refundable after handover.", "The landlord will refund the deposit within 14 days after handover."),
    ("penalty", "A reasonable late payment penalty may apply.", "A late payment penalty of INR 200 applies."),
    ("termination", "Either party may terminate with reasonable notice.", "Either party may terminate by giving 30 days' written notice."),
    ("liability", "The tenant is liable for all losses, regardless of cause.", "The tenant is liable for damage caused by the tenant's negligence."),
    ("renewal", "The lease automatically renews unless either party opts out.",
     "It automatically renews for 12 months unless either side gives 30 days' written notice."),
    ("maintenance", "Repairs will be arranged as needed.", "The landlord must arrange and pay for structural repairs."),
])
def test_six_rules_with_positive_and_negative_cases(category, flagged, clear):
    result = review_clause(category, flagged)
    assert result and result.excerpt in flagged and result.question.endswith("?")
    assert review_clause(category, clear) is None


@pytest.mark.parametrize("pages", [
    ["1. Rent\nRent is payable monthly.\n\n2. Deposit\nINR 12,000 is held."],
    ["An introduction\n\nNo numbered headings.\n\nMore text."],
    ["1. Rent\nRent is payable", "monthly.\n\n2. Deposit\nRefunded at handover."],
    ["", "रखरखाव\nकिरायेदार सामान्य मरम्मत करेगा।", ""],
    ["   Intro  \n\n", "  \n \n  ", " Conclusion   "],
    ["Term and premises\nSome wording.\nSecurity deposit:\nThe security deposit is due."],
])
def test_segment_spans_preserve_all_nonspacing_text(pages):
    source = TextMap.from_pages(pages)
    previous = 0
    parts = segment(source)
    for part in parts:
        assert part.text == source.text[part.start:part.end]
        assert part.start >= previous and part.page_end >= part.page_start >= 1
        previous = part.end
    assert re.sub(r"\s", "", source.text) == re.sub(r"\s", "", "".join(part.text for part in parts))


def test_rental_review_fixture_keeps_testing_notes_out_and_flags_material_concerns(settings):
    text = """RESIDENTIAL RENTAL AGREEMENT
4. Security Deposit
The Landlord may deduct documented bills. The balance shall be returned within thirty days after vacant possession.
5. Repairs and Maintenance
The Landlord shall arrange repairs to essential services. The Tenant is responsible for damage caused by the Tenant.
6. Entry and Inspection
The Landlord may enter for inspection or repairs. Except in an emergency, the Landlord shall give 24 hours' notice.
7. Unilateral Access and Possession
The Landlord may enter at any time, without notice or the Tenant's consent, and may change the locks or remove belongings without approaching any court.
9. Restrictions and Penalties
The Landlord may impose any penalty considered appropriate, including up to INR 50,000 for a minor disturbance, without giving reasons or an opportunity to respond.
10. Termination by Tenant
The Tenant may terminate by giving thirty days' written notice.
11. Termination by Landlord
The Landlord may terminate by giving one day's notice.
12. Indemnity and Liability
The Tenant is responsible for every loss regardless of cause, including the Landlord's negligence, and waives all claims.
16. Signatures
LANDLORD | TENANT
Testing Notes (not part of the agreement)
Expected test coverage includes rent, deposit, and repairs. This text mentions no clear deposit deadline.
"""
    page = Page(1, text, "docx", "good", text)
    result = analyze_pages([page], AnalyzeRequest(), None, lambda _: [], settings)
    by_id = {clause.clause_id: clause for clause in result.clauses}
    titles = {clause.title for clause in result.clauses}
    assert "Testing Notes (not part of the agreement)" not in titles
    assert not any("Expected test coverage" in clause.original_text for clause in result.clauses)

    flags = {item.title: item for item in result.observations}
    assert set(flags) == {
        "Unrestricted entry or possession", "Discretionary penalty terms",
        "Different termination notice periods", "Broad liability wording",
    }
    for item in flags.values():
        assert item.supporting_excerpt in by_id[item.clause_id].original_text
        assert item.page_number == 1
    deposit = next(clause for clause in result.clauses if clause.category == "deposit")
    assert "within thirty days" in deposit.original_text
    assert "Maintenance responsibility is unclear" not in flags


@pytest.mark.parametrize("index", range(len(DEMO["clauses"])))
def test_synthetic_clause_alignment_and_bilingual_examples(settings, index):
    pages = extract_pdf(SAMPLE.read_bytes(), settings, "en")
    source = TextMap.from_pages(page.text for page in pages)
    row = DEMO["clauses"][index]
    part = next(span for span in segment(source) if span.heading == row["heading"])
    assert part.page_start == part.page_end == row["page"]
    assert classify(part) == row["category"]
    assert compact(row["text"]) in compact(part.text)
    for language in ("en", "hi"):
        explanation = render_explanation(row["category"], part.text, language)
        assert explanation.plain_language == row[language] and not explanation.uncertain
        assert numbers(row["text"]) == numbers(explanation.plain_language)
    assert re.search(r"[\u0904-\u0939]", row["hi"])


@pytest.mark.parametrize(("query", "expected"), [
    ("What is a premium when rent is defined in the Act?", "in-tpa-1882-s105"),
    ("What is the notice period?", "in-tpa-1882-s106"),
    ("कितने दिन का नोटिस?", "in-tpa-1882-s106"),
    ("Does the law require a registered instrument?", "in-tpa-1882-s107"),
    ("Who must arrange structural repairs?", "in-tpa-1882-s108"),
    ("What is forfeiture or surrender to end my lease?", "in-tpa-1882-s111"),
    ("What is the weather on Mars?", None),
])
def test_public_retrieval_examples(client, app, query, expected):
    with app.state.runtime.db() as db:
        hits = retrieve_legal(db, query)
        assert (hits[0].source.source_id if hits else None) == expected
        assert retrieve_legal(db, query, jurisdiction="XX") == []
        assert retrieve_legal(db, query, document_type="employment") == []
        if hits:
            assert data(client.get(f"{API}/legal-sources/{expected}"))["jurisdiction"] == "IN"


def test_local_retry_and_output_validation():
    calls = []

    def request(req):
        calls.append(json.loads(req.content))
        model_answer = ["oops not JSON", '{"translated_text":"मकान मालिक", "uncertain":true}'][len(calls) - 1]
        return httpx.Response(200, json={"message": {"content": model_answer}})

    local = Ollama(Settings(), httpx.MockTransport(request))
    assert generate(local, TranslationInfo, "Translate en to hi", {"text": "landlord"}).translated_text == "मकान मालिक"
    assert len(calls) == 2 and calls[0]["stream"] is False and calls[0]["format"]["type"] == "object"
    with pytest.raises(InvalidModelOutput):
        generate(Ollama(Settings(), httpx.MockTransport(lambda _: httpx.Response(200, json={}))), TranslationInfo, "Translate", {})
    with pytest.raises(ModelUnavailable):
        generate(Ollama(Settings(), httpx.MockTransport(lambda _: httpx.Response(503))), TranslationInfo, "Translate", {})
    with pytest.raises(ValueError):
        LocalDraft.model_validate({"category": "invented", "explanations": {}, "supporting_excerpt": "some text", "observations": []})


@pytest.mark.parametrize("langs", [["en"], ["hi"], ["en", "hi"]])
def test_local_analysis_requires_requested_languages_and_grounded_numbers(settings, langs):
    text = "The tenant must pay INR 18000 before collecting the keys."
    quotes = {"en": "Pay INR 18000 before collecting the keys.", "hi": "चाबी लेने से पहले INR 18000 देना है।"}
    calls = []

    def request(req):
        body = json.loads(req.content)
        schema = body["format"]
        explanation_schema = schema["$defs"]["RequestedExplanations"]
        assert set(explanation_schema["required"]) == set(langs)
        assert explanation_schema["additionalProperties"] is False
        assert "observations" not in schema["properties"]
        assert json.loads(body["messages"][1]["content"])["clause"] == text
        calls.append(body)
        result = {"category": "rent", "supporting_excerpt": "collecting the keys",
                  "explanations": {lang: {"plain_language": quotes[lang].replace("18000", "19000") if len(calls) == 1
                                          else quotes[lang]} for lang in langs}}
        return httpx.Response(200, json={"message": {"content": json.dumps(result)}})

    model = Ollama(settings, httpx.MockTransport(request))
    output = analyze_pages([Page(1, text, "native_pdf", "good", text)],
                           AnalyzeRequest(languages=langs, include_risk_observations=False), model, lambda _: [], settings)
    assert len(calls) == 2 and output.model_provider == "local" and not output.used_fallback
    clause = output.clauses[0]
    assert clause.original_text == text and not output.observations
    assert {lang: item.plain_language for lang, item in clause.explanations.items()} == {lang: quotes[lang] for lang in langs}


def test_model_citation_and_observation_guard(client, app):
    register(client)
    doc = upload(client)["document_id"]
    path, _ = review(client, doc)
    pages = data(client.get(f"{API}/documents/{doc}/pages"))
    source = TextMap.from_pages(p["text"] for p in pages)
    clauses = [ClauseInfo.model_validate(clause) for clause in data(client.get(f"{path}/clauses"))]
    row = next(clause for clause in clauses if clause.category == "deposit")
    ident = str(row.clause_id)
    question = "What notice is needed to end the tenancy?"
    assert rank_clauses(clauses, question)[0].category == "termination"
    assert rank_clauses(clauses, "किरायेदारी समाप्त करने के लिए कितना नोटिस चाहिए?")[0].category == "termination"
    assert resolve_citations([DraftCitation(id=ident, excerpt="INR 24,000")], {ident: row}, {}, source)[0].page_number == 1
    assert resolve_citations([DraftCitation(id=ident, excerpt="INR 35,000")], {ident: row}, {}, source) is None
    assert resolve_citations([DraftCitation(id="not-in-retrieved-set", excerpt="INR 24,000")], {ident: row}, {}, source) is None
    valid = ModelObservation(clause_id=ident, category="contractual_ambiguity", level="medium", title="Review refund timing",
                             reason="The timing is not specific.", supporting_excerpt="refundable security deposit",
                             suggested_question="Can the timing be clarified?")
    assert len(model_observations([valid, valid, valid.model_copy(update={"supporting_excerpt": "this was not in the clause"}),
        valid.model_copy(update={"legal_source_ids": ["invented"]}), valid.model_copy(update={"reason": "It is illegal."})],
        ident, row.original_text, row.offset_start, source, {})) == 1
    with pytest.raises(ValueError):
        ModelObservation(**{**valid.model_dump(), "level": "critical"})


def test_cloud_consent_redaction_and_no_silent_routing(client, app, settings):
    class Down:
        name = "offline-local"
        calls = 0

        def raw(self, *_):
            self.calls += 1
            raise ModelUnavailable

    calls = []

    def cloud(req):
        calls.append(json.loads(req.content))
        assert req.url.host == "api.groq.com"
        result = {"explanations": {"en": {"plain_language": "The tenant pays rent."},
                                   "hi": {"plain_language": "किरायेदार किराया देता है।"}}}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

    rt = app.state.runtime
    local = rt.local = Down()
    register(client)
    doc_id = upload(client)["document_id"]
    doc_path = f"{API}/documents/{doc_id}"
    api = f"{doc_path}/analyze"
    cloud_options = {"inference": {"provider": "cloud", "cloud_consent": True}}
    expect_error(client.post(api, json=cloud_options), 503, "CLOUD_UNAVAILABLE")
    rt.cloud = CloudProvider(settings.model_copy(update={
        "cloud_provider": "groq",
        "cloud_provider_api_key": Settings(cloud_provider_api_key="placeholder").cloud_provider_api_key,
    }), httpx.MockTransport(cloud))
    expect_error(client.post(api, json={"inference": {"provider": "cloud"}}), 403, "CLOUD_CONSENT_REQUIRED")
    expect_error(client.post(api, json={"inference": {"provider": "cloud", "cloud_consent": "yes"}}), 422, "VALIDATION_ERROR")
    _, offline = review(client, doc_id)
    assert offline["model_provider"] == "fallback" and local.calls == 1 and not calls
    path, approved = review(client, doc_id, cloud_options)
    assert approved["model_provider"] == "cloud" and approved["options"]["inference"]["cloud_consent"]
    assert calls and local.calls == 1
    for sent in calls:
        payload = json.loads(sent["messages"][1]["content"])
        assert set(payload) == {"languages", "category_hint", "redacted_terms"}
        words = set(payload["redacted_terms"].split())
        assert words <= CLOUD_WORDS | {"[withheld]"}
        assert "[withheld]" in words and "max_tokens" in sent and "store" not in sent
    clause = data(client.get(f"{path}/clauses"))[0]
    assert all(item["uncertain"] for item in clause["explanations"].values())
    cloud_calls = len(calls)
    data(client.post(f"{doc_path}/chat", json={"message": "When is my deposit returned?"}))
    assert len(calls) == cloud_calls and local.calls == 2
