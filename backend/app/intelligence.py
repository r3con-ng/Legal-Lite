import json
import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

from pydantic import ConfigDict, Field, create_model, with_config
from typing_extensions import TypedDict

from .clauses import (
    NUMBERED,
    TOPICS,
    TextMap,
    categories_in,
    classify,
    compact,
    quote_excerpt,
    review_clause,
    review_termination_asymmetry,
    segment,
)
from .config import Settings
from .db import new_id
from .extraction import Page
from .models import (
    GLOSSARY,
    PROMPT_VERSION,
    InvalidModelOutput,
    Model,
    ModelUnavailable,
    generate,
    numbers,
    redacted_terms,
)
from .schemas import (
    AnalyzeRequest,
    Category,
    Citation,
    ClauseInfo,
    Explanation,
    Input,
    Language,
    LegalSourceInfo,
    Level,
    ObservationInfo,
    RiskCategory,
    TranslationInfo,
    TranslationRequest,
)
from .sources import DATA, tokens

DISCLAIMER = "For document understanding only. Not legal advice or a determination of legality, validity, or enforceability."
DEMO = json.loads((DATA / "demo-agreement.json").read_text(encoding="utf-8"))
DEMO_TEXTS = {compact(f"{i}. {clause['heading']}\n{clause['text']}"): clause for i, clause in enumerate(DEMO["clauses"], 1)}
DEMO_QUESTIONS = {compact(row[lang]).casefold(): row["clause"] for row in DEMO["questions"] for lang in ("en", "hi")}
DEMO_PREAMBLE = compact(f"{DEMO['name']} {DEMO['intro']}")
DEMO_TEXTS[DEMO_PREAMBLE] = {
    "en": "This agreement is a fictional example. It does not describe real people, properties, or signatures.",
    "hi": "यह समझौता एक काल्पनिक उदाहरण है। इसमें वास्तविक लोगों, संपत्तियों या हस्ताक्षरों का उल्लेख नहीं है।",
}
REVIEW_REFERENCES = {
    "termination": {"in-tpa-1882-s106", "in-tpa-1882-s111"},
    "notice": {"in-tpa-1882-s106"},
    "maintenance": {"in-tpa-1882-s108"},
}
VERDICTS = re.compile(r"\b(?:illegal|unlawful|unenforceable|invalid contract|legally binding|always enforceable|you should sue)\b|अवैध|गैरकानूनी", re.I)
COMMON_TERMS = {"lessee", "lessor", "lease", "property", "party", "parties", "amount", "give", "pay", "payment", "term", "date", "time"}


class ModelObservation(Input):
    clause_id: str
    category: RiskCategory
    level: Level
    title: str = Field(min_length=5, max_length=100)
    reason: str = Field(min_length=8, max_length=650)
    supporting_excerpt: str = Field(min_length=12, max_length=500)
    suggested_question: str = Field(min_length=10, max_length=250)
    legal_source_ids: list[str] = Field(default_factory=list, max_length=3)


class CloudDraft(Input):
    explanations: dict[Language, Explanation]


class LocalClauseDraft(CloudDraft):
    category: Category
    supporting_excerpt: str = Field(min_length=5, max_length=500)


class LocalDraft(LocalClauseDraft):
    observations: list[ModelObservation] = Field(default_factory=list, max_length=2)


Draft = TypeVar("Draft", bound=CloudDraft)


@lru_cache(maxsize=12)
def draft_format(base: type[Draft], languages: tuple[Language, ...]) -> type[Draft]:
    # Ollama's schema grammar handles named required properties, not propertyNames on a free-form map.
    fields = with_config(ConfigDict(extra="forbid"))(
        TypedDict("RequestedExplanations", {language: Explanation for language in languages}))
    return create_model(base.__name__, __base__=base, explanations=(fields, ...))


@dataclass
class AnalysisResult:
    clauses: list[ClauseInfo]
    observations: list[ObservationInfo]
    summary: dict[Language, str]
    model_provider: str
    model_name: str
    used_fallback: bool


def render_explanation(category: Category, source: str, lang: Language) -> Explanation:
    if demo := DEMO_TEXTS.get(compact(source)):
        return Explanation(plain_language=demo[lang])
    en, hi, _ = TOPICS[category]
    return Explanation(
        plain_language=(f"Topic: {en}. A reliable plain-language explanation is not available for this passage. "
                        "Check the quoted wording, including any dates, amounts, conditions, and exceptions.") if lang == "en"
        else (f"विषय: {hi}। इस अंश की विश्वसनीय सरल व्याख्या उपलब्ध नहीं है। तारीख, रकम, शर्तों और अपवादों के लिए मूल पाठ देखें।"),
        uncertain=True,
    )


def meaningful_languages(explanations: dict[Language, Explanation], languages: list[Language]) -> bool:
    if set(explanations) != set(languages):
        return False
    for language, item in explanations.items():
        script = r"[a-zA-Z]" if language == "en" else r"[\u0904-\u0939]"
        if (not item.plain_language.strip() or any(not point.strip() or len(point) > 350 for point in item.key_points)
            or len(re.findall(script, item.plain_language)) < 3):
            return False
    return True


def model_observations(items: list[ModelObservation], clause_id: str, original: str,
                       offset: int, source: TextMap, retrieved: dict[str, LegalSourceInfo]) -> list[ObservationInfo]:
    approved = []
    seen = set()
    for item in items:
        quote = item.supporting_excerpt
        language = f"{item.title} {item.reason} {item.suggested_question}"
        key = (item.category, compact(item.title).casefold(), quote)
        if (key in seen or item.clause_id != clause_id or not quote.strip() or quote not in original
            or not set(item.legal_source_ids) <= retrieved.keys() or VERDICTS.search(language)
            or not item.suggested_question.strip().endswith("?")
            or not numbers(language) <= numbers(original)):
            continue
        seen.add(key)
        approved.append(ObservationInfo(observation_id=new_id(), clause_id=clause_id,
            page_number=source.page_at(offset + original.index(quote)), category=item.category, level=item.level,
            title=item.title, reason=item.reason, supporting_excerpt=quote, suggested_question=item.suggested_question,
            legal_source_ids=list(dict.fromkeys(item.legal_source_ids)), confidence="low", origin="model"))
    return approved


def analyze_pages(pages: list[Page], opts: AnalyzeRequest, selected_model: Model | None,
                  lookup: Callable[[str], list[LegalSourceInfo]], settings: Settings) -> AnalysisResult:
    source = TextMap.from_pages(p.text for p in pages)
    clauses, observations = [], []
    route = opts.inference.provider
    cloud = route == "cloud"
    if cloud and not opts.inference.cloud_consent:
        raise ModelUnavailable
    # A cloud route without a configured provider is deliberately rules-only.
    # Never silently switch a cloud-consented document to a different AI provider.
    languages = tuple(sorted(opts.languages))
    language_names = ", ".join("en (English)" if lang == "en" else "hi (Hindi in Devanagari)" for lang in languages)
    language_instruction = (f"Use these keys in explanations: {language_names}. Write a short paragraph in each "
                            "plain_language field, not just topic labels. Omit key_points unless they add detail. ")
    glossary = GLOSSARY if "hi" in languages else ""
    local_format = draft_format(LocalDraft if opts.include_risk_observations else LocalClauseDraft, languages)
    local_instruction = ("Restate the supplied clause in plain language, using only what the clause says. "
                         "Preserve who does what, all conditions and exceptions, and copy every amount, date and number "
                         "(except the clause index). Set uncertain when the wording is unclear. Choose the primary category. "
                         "Copy one short, exact phrase from the clause as supporting_excerpt. " + language_instruction)
    if opts.include_risk_observations:
        local_instruction += ("Leave observations empty unless there is a specific review concern. Each concern needs "
                              "the given clause ID, a contiguous exact quote, and a neutral question ending with ?. "
                              "References are only general background. ")
    deadline = time.monotonic() + settings.model_budget_seconds
    available, model_used, fallback = selected_model, False, False
    spans = segment(source)
    for index, span in enumerate(spans, 1):
        if span.analysis_excluded:
            continue
        clause_id = new_id()
        category = classify(span)
        explanations = None
        extra: list[ObservationInfo] = []
        shaky = any(p.extraction_method == "ocr" or p.quality != "good" for p in pages[span.page_start - 1:span.page_end])
        remaining = deadline - time.monotonic()
        if available is not None and remaining > 1 and index <= settings.model_max_clauses and len(span.text) <= 3700:
            payload = {"languages": opts.languages, "category_hint": category}
            try:
                if cloud:
                    terms = redacted_terms(span.text)
                    if not terms or terms == "[withheld]":
                        raise InvalidModelOutput
                    payload["redacted_terms"] = terms
                    cloud_draft = generate(available, draft_format(CloudDraft, languages),
                        "Explain only the surviving rental terms in the requested languages. No reconstructing withheld "
                        "details, guessing names, inferring numbers or claiming completeness. " + language_instruction + glossary, payload,
                        lambda result: meaningful_languages(result.explanations, opts.languages) and all(
                            not numbers(combined) and not VERDICTS.search(combined)
                            for combined in (" ".join([item.plain_language, *item.key_points])
                                             for item in result.explanations.values())), timeout=remaining)
                    explanations = {lang: expl.model_copy(update={"uncertain": True}) for lang, expl in cloud_draft.explanations.items()}
                else:
                    refs = {ref.source_id: ref for ref in lookup(span.text)} if opts.include_risk_observations else {}
                    payload["clause"] = span.text
                    if opts.include_risk_observations:
                        payload.update(clause_id=clause_id, references=[{"source_id": ref.source_id, "overview": ref.overview}
                                                                      for ref in refs.values()])
                    stated_numbers = numbers(NUMBERED.sub("", span.text, count=1))

                    def valid(draft: LocalClauseDraft) -> bool:
                        return (draft.supporting_excerpt.strip() and draft.supporting_excerpt in span.text
                            and meaningful_languages(draft.explanations, opts.languages) and all(
                                numbers(item.plain_language + " " + " ".join(item.key_points)) == stated_numbers
                                and not VERDICTS.search(item.plain_language + " ".join(item.key_points))
                                for item in draft.explanations.values()))

                    draft = generate(available, local_format, local_instruction + glossary, payload, valid, timeout=remaining)
                    if category == "other":
                        category = draft.category
                    explanations = draft.explanations
                    if isinstance(draft, LocalDraft):
                        extra = model_observations(draft.observations, clause_id, span.text, span.start, source, refs)
                model_used = True
            except InvalidModelOutput:
                if cloud:
                    available = None
                    fallback = True
            except ModelUnavailable:
                # Provider outages, quota exhaustion and network errors must not
                # block the review. Cloud requests fall back to deterministic rules,
                # never to another hosted provider or local model without consent.
                available = None
                fallback = True
        if explanations is None:
            fallback = True
            explanations = {lang: render_explanation(category, span.text, lang) for lang in opts.languages}
        if shaky:
            explanations = {lang: expl.model_copy(update={"uncertain": True}) for lang, expl in explanations.items()}
        title = ("Agreement introduction" if compact(span.text) == DEMO_PREAMBLE else
                 span.heading if span.heading and len(span.heading.split()) <= 12 else TOPICS[category][0])
        clauses.append(ClauseInfo(clause_id=clause_id, position=index, title=title, category=category,
                      page_start=span.page_start, page_end=span.page_end, offset_start=span.start, offset_end=span.end,
                      original_text=span.text, explanations=explanations))
        if opts.include_risk_observations and (review := review_clause(category, span.text)):
            allowed = REVIEW_REFERENCES.get(category, set())
            refs = [ref for ref in lookup(review.excerpt) if ref.source_id in allowed] if allowed else []
            observations.append(ObservationInfo(observation_id=new_id(), clause_id=clause_id,
                page_number=source.page_at(span.start + span.text.index(review.excerpt)), category=review.category,
                level=review.level, title=review.title, reason=review.reason, supporting_excerpt=review.excerpt,
                suggested_question=review.question, legal_source_ids=[ref.source_id for ref in refs[:1]],
                confidence="low" if shaky else review.confidence, origin="rule"))
            extra = [item for item in extra if item.title.casefold() != review.title.casefold()]
        observations.extend(extra)
    if opts.include_risk_observations and (asymmetry := review_termination_asymmetry(spans)):
        span, review = asymmetry
        clause = next((item for item in clauses if item.offset_start == span.start), None)
        if clause:
            excerpt_offset = span.text.index(review.excerpt)
            refs = [ref for ref in lookup(review.excerpt) if ref.source_id in REVIEW_REFERENCES["termination"]]
            observations.append(ObservationInfo(
                observation_id=new_id(), clause_id=clause.clause_id,
                page_number=source.page_at(span.start + excerpt_offset), category=review.category,
                level=review.level, title=review.title, reason=review.reason,
                supporting_excerpt=review.excerpt, suggested_question=review.question,
                legal_source_ids=[ref.source_id for ref in refs[:1]], confidence=review.confidence, origin="rule"))
    counted = Counter(c.category for c in clauses if c.category != "other")
    en_topics = ", ".join(TOPICS[k][0].lower() for k, _ in counted.most_common(6))
    hi_topics = ", ".join(TOPICS[k][1] for k, _ in counted.most_common(6))
    summary = {
        "en": f"Found {len(clauses)} sections across {len(pages)} source pages." +
        (f" Key topics: {en_topics}." if en_topics else "") + f" {len(observations)} items marked for review.",
        "hi": f"स्रोत के {len(pages)} पृष्ठों में {len(clauses)} अंश मिले।" +
        (f" मुख्य विषय: {hi_topics}।" if hi_topics else "") + f" समीक्षा के लिए {len(observations)} बिंदु चिह्नित हैं।",
    }
    if any(not p.text for p in pages):
        summary["en"] += " Some pages had no readable text; check those pages visually."
        summary["hi"] += " कुछ पृष्ठों से पाठ नहीं मिला; उन पृष्ठों को मूल दस्तावेज़ में देखें।"
    return AnalysisResult(clauses, observations, {lang: summary[lang] for lang in opts.languages},
                          route if model_used else "fallback",
                          f"{selected_model.name} / {PROMPT_VERSION}" if model_used and selected_model else "rules-and-demo-v1", fallback)


def rank_clauses(clauses: list[ClauseInfo], query: str, limit: int = 4) -> list[ClauseInfo]:
    terms = tokens(query) - COMMON_TERMS
    topics = categories_in(query)
    termination_notice = "notice" in terms and "terminate" in terms
    scores = []
    for clause in clauses:
        overlap = terms & tokens(clause.original_text)
        score = len(overlap) + 2 * len(terms & tokens(clause.title)) + (4 if clause.category in topics else 0)
        if termination_notice and clause.category == "termination" and {"notice", "terminate"} <= overlap:
            score += 5
        if score:
            scores.append((score, clause))
    return [c for _, c in sorted(scores, key=lambda pair: (-pair[0], pair[1].position))[:limit]]


class DraftCitation(Input):
    id: str
    excerpt: str = Field(min_length=8, max_length=500)


class AnswerDraft(Input):
    answer: str = Field(min_length=6, max_length=2400)
    insufficient_evidence: bool
    citations: list[DraftCitation] = Field(default_factory=list, max_length=6)


def resolve_citations(items: list[DraftCitation], clauses: dict[str, ClauseInfo], legal: dict[str, LegalSourceInfo],
                      source: TextMap) -> list[Citation] | None:
    citations = []
    seen = set()
    for item in items:
        if not item.excerpt.strip():
            return None
        key = (item.id, item.excerpt)
        if key in seen:
            continue
        seen.add(key)
        if (clause := clauses.get(item.id)) and item.excerpt in clause.original_text:
            offset = clause.offset_start + clause.original_text.index(item.excerpt)
            citations.append(Citation(type="document_clause", clause_id=clause.clause_id,
                                      page_number=source.page_at(offset), excerpt=item.excerpt))
        elif (ref := legal.get(item.id)) and item.excerpt in ref.overview:
            citations.append(Citation(type="legal_source", source_id=ref.source_id, excerpt=item.excerpt))
        else:
            return None
    return citations


def answer_question(question: str, language: Language, clauses: list[ClauseInfo], legal: list[LegalSourceInfo],
                    source: TextMap, local: Model | None, prior_question: str | None = None) -> tuple[str, bool, list[Citation]]:
    search = question
    ranked = rank_clauses(clauses, search)
    if not ranked and prior_question and re.match(r"^(?:and\b|what if\b|what about it\b|और|तो)", question, re.I):
        search = f"{prior_question}\n{question}"
        ranked = rank_clauses(clauses, search)
    by_id = {str(clause.clause_id): clause for clause in ranked}
    refs = {ref.source_id: ref for ref in legal}
    legal_question = bool(re.search(r"\b(?:law|legal|act|section|statutory|statute|legally)\b|कानून|कानूनी|अधिनियम", question, re.I))
    no_evidence = ("I couldn’t find enough evidence to answer that in this agreement. Try asking about wording in a specific clause."
                   if language == "en" else "इस समझौते में जवाब देने के लिए पर्याप्त आधार नहीं मिला। किसी खास धारा के शब्दों के बारे में पूछें।")
    if not by_id and not (legal_question and refs):
        return no_evidence, True, []
    if local:
        try:
            def valid(draft: AnswerDraft) -> bool:
                accepted = resolve_citations(draft.citations, by_id, refs, source)
                return (accepted is not None and bool(accepted) and (draft.insufficient_evidence or any(
                         citation.type == "document_clause" for citation in accepted))
                        and "\x00" not in draft.answer
                        and not VERDICTS.search(draft.answer)
                        and numbers(draft.answer) <= numbers(" ".join(c.excerpt for c in accepted))
                        and (language == "en" or bool(re.search(r"[\u0904-\u0939]", draft.answer))))

            draft = generate(local, AnswerDraft,
                "Answer the question in the requested language using only listed passages. Cite each factual claim "
                "using exact contiguous evidence with a listed ID. Distinguish agreement wording from general legal "
                "background; do not infer applicable law, dates, amounts or rights. If the question cannot be answered, "
                "mark insufficient_evidence and explain what is missing. Do not include raw IDs in answer prose. " + GLOSSARY,
                {"question": question, "follow_up_context": prior_question if search != question else None, "language": language,
                 "clauses": [{"id": key, "text": val.original_text[:2600]} for key, val in by_id.items()],
                 "references": [{"id": key, "overview": val.overview} for key, val in refs.items()]}, valid)
            return draft.answer, draft.insufficient_evidence, resolve_citations(draft.citations, by_id, refs, source) or []
        except (ModelUnavailable, InvalidModelOutput):
            pass
    citations = []
    if legal_question:
        citations.extend(Citation(type="legal_source", source_id=ref.source_id, excerpt=ref.overview) for ref in legal[:2])
    if ranked:
        best = ranked[0]
        quote = quote_excerpt(best.original_text, TOPICS[best.category][2])
        citations.insert(0, Citation(type="document_clause", clause_id=best.clause_id,
                         page_number=source.page_at(best.offset_start + best.original_text.index(quote)), excerpt=quote))
        demo = DEMO_TEXTS.get(compact(best.original_text))
        question_clause = DEMO_QUESTIONS.get(compact(question).casefold())
        if demo and question_clause is not None and demo is DEMO["clauses"][question_clause - 1]:
            return demo[language], True, citations  # All three prepared questions demonstrate missing details.
        note = ("I found a related passage, but it may not answer the question in full. Here is the wording:"
                if language == "en" else "इससे जुड़ा एक अंश मिला, लेकिन इसमें पूरा जवाब न भी हो सकता है। मूल शब्द देखें:")
        return f"{note}\n\n“{quote}”", True, citations
    return no_evidence, True, citations


def translate_text(opts: TranslationRequest, local: Model | None) -> TranslationInfo:
    if local is None:
        raise ModelUnavailable
    result = generate(local, TranslationInfo,
        "Translate the supplied text without commentary, preserving every name, number, obligation, condition and exception. " + GLOSSARY,
        opts.model_dump(), lambda item: numbers(item.translated_text) == numbers(opts.text) and (
            opts.target_language == "en" or bool(re.search(r"[\u0904-\u0939]", item.translated_text))),
    )
    return result.model_copy(update={"uncertain": True})  # Human review is always recommended.
