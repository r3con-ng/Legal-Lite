import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Iterable

from .schemas import Category, Confidence, Level, RiskCategory

TOPICS: dict[Category, tuple[str, str, str]] = {
    "rent": ("Rent", "किराया", r"\b(?:rent|rental payment)\b|किराया|किराए"),
    "deposit": ("Security deposit", "सुरक्षा जमा", r"\b(?:deposit|refund(?:able)?)\b|जमा|रिफंड|वापसी"),
    "maintenance": ("Maintenance", "रखरखाव", r"\b(?:maintenan\w*|repairs?|plumbing|upkeep)\b|मरम्मत|रखरखाव"),
    "termination": ("Termination", "समाप्ति", r"\b(?:terminat\w*|evict\w*|move out|vacat\w*)\b|समाप्ति|खाली"),
    "notice": ("Notice", "नोटिस", r"\b(?:notice|notification)\b|नोटिस|सूचना"),
    "penalty": ("Penalty", "जुर्माना", r"\b(?:penalt\w*|late (?:fee|charge|payment)|fine[ds]?)\b|जुर्माना|दंड"),
    "renewal": ("Renewal", "नवीनीकरण", r"\b(?:renew\w*|extension|extend\w*)\b|नवीनीकरण|बढ़ा"),
    "liability": ("Liability", "देयता", r"\b(?:liabilit\w*|liable|indemn\w*)\b|देयता|क्षतिपूर्ति"),
    "dispute_resolution": ("Dispute resolution", "विवाद समाधान", r"\b(?:disput\w*|arbitration|mediation|jurisdiction|courts?)\b|विवाद|मध्यस्थता"),
    "other": ("General terms", "सामान्य शर्तें", r"(?!)"),
}
NUMBERED = re.compile(r"^[ \t]*(?:clause\s+|धारा\s+)?(?:[1-9१-९]\d{0,2}(?:\.\d{1,2}){0,3}[.)।]|[1-9१-९]\d{0,2}\s*[-–:])[ \t]+(?=[^\W\d_])", re.I)
HEADING = re.compile(r"^(?:(?:monthly )?rent|(?:security )?deposit|maintenance(?: and repairs)?|termination(?: and notice)?|(?:written )?notice|(?:late payment )?penalt(?:y|ies)|renewal|liability|dispute resolution|term(?: and premises)?|permitted use|किराया|सुरक्षा जमा|रखरखाव|समाप्ति|नवीनीकरण)(?::|$)", re.I)
TOPIC_ORDER: tuple[Category, ...] = ("deposit", "penalty", "maintenance", "renewal", "liability",
                                    "dispute_resolution", "termination", "notice", "rent")


@dataclass(frozen=True)
class TextMap:
    text: str
    starts: tuple[int, ...]

    @classmethod
    def from_pages(cls, pages: Iterable[str]):
        starts, texts = [], []
        offset = 0
        for page in pages:
            starts.append(offset)
            texts.append(page)
            offset += len(page) + 2
        return cls("\n\n".join(texts), tuple(starts))

    def page_at(self, offset: int) -> int:
        return max(1, bisect_right(self.starts, offset))


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int
    page_start: int
    page_end: int
    heading: str
    analysis_excluded: bool = False


def segment(source: TextMap) -> list[Span]:
    boundaries: dict[int, str] = {}
    excluded_from: int | None = None
    for match in re.finditer(r"[^\n]+", source.text):
        line = match.group().strip()
        if not line:
            continue
        numbered = NUMBERED.match(line)
        title = line[numbered.end():] if numbered else line
        if (numbered or HEADING.match(line) or
                re.match(r"^testing notes\s*\(not part of the agreement\)", line, re.I) or
                (line.isupper() and 2 <= len(line.split()) <= 8 and len(line) < 76)):
            heading = title.split(":", 1)[0][:100] if len(title) <= 110 or ":" in title else ""
            boundaries[match.start()] = heading
            if re.match(r"^testing notes\s*\(not part of the agreement\)", line, re.I):
                excluded_from = match.start()
    if not boundaries or list(boundaries) == [0]:
        for match in re.finditer(r"\n[ \t]*\n+", source.text):
            boundaries.setdefault(match.end(), "")
    boundaries.setdefault(0, "")
    points = sorted(boundaries) + [len(source.text)]
    spans = []
    for start, end in zip(points, points[1:]):
        bit = source.text[start:end]
        if not (body := bit.strip()):
            continue
        first = start + len(bit) - len(bit.lstrip())
        last = first + len(body)
        spans.append(Span(body, first, last, source.page_at(first), source.page_at(last - 1),
                          boundaries[start], excluded_from is not None and first >= excluded_from))
    return spans


def categories_in(text: str) -> set[Category]:
    return {category for category in TOPIC_ORDER if re.search(TOPICS[category][2], text, re.I)}


def classify(span: Span) -> Category:
    for part in (span.heading, span.text):
        if found := categories_in(part):
            return next(category for category in TOPIC_ORDER if category in found)
    return "other"


def compact(text: str) -> str:
    return " ".join(text.split())


def quote_excerpt(text: str, cue: str = "", limit: int = 420) -> str:
    """Return a contiguous verbatim slice, preferably centered on a matching sentence."""
    if len(text) <= limit:
        return text
    start = 0
    if cue and (match := re.search(cue, text, re.I)):
        lower = max(0, match.start() - limit // 3)
        start = max(lower, text.rfind("\n", lower, match.start()) + 1,
                    text.rfind(". ", lower, match.start()) + 2 if ". " in text[lower:match.start()] else 0)
    return text[start:start + limit].strip()


@dataclass(frozen=True)
class Review:
    category: RiskCategory
    level: Level
    title: str
    reason: str
    excerpt: str
    question: str
    confidence: Confidence = "moderate"


DURATION = r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|fifteen|twenty|thirty|forty-five|sixty|ninety)\s*(?:business |working |calendar )?(?:days?|weeks?|months?|years?)\b|\d+\s*(?:दिन|सप्ताह|महीने|माह|साल)"
NOTICE_PERIOD = rf"(?:{DURATION}).{{0,40}}\bnotice\b|\bnotice\b.{{0,55}}(?:{DURATION})|(?:नोटिस|सूचना).{{0,35}}(?:{DURATION})|(?:{DURATION}).{{0,25}}(?:नोटिस|सूचना)"
FEE = r"(?:penalt\w*|late (?:fee|charge)|जुर्माना|दंड)"
AMOUNT = r"(?:\d+(?:[.,]\d+)*\s*%|(?:₹|\binr\s*|\brs\.?\s*)\s*\d[\d,.]*|\d+\s*(?:rupees?|रुपये))"


def review_clause(category: Category, text: str) -> Review | None:
    body = compact(text)
    sentences = re.split(r"(?<!\bRs\.)(?<=[.!?।])\s+", body, flags=re.I)

    def has(pattern: str) -> bool:
        return bool(re.search(pattern, body, re.I))

    def in_sentence(pattern: str) -> bool:
        return any(re.search(pattern, sentence, re.I) for sentence in sentences)

    def result(title: str, reason: str, question: str, cue: str, level: Level = "medium",
               kind: RiskCategory = "contractual_ambiguity") -> Review:
        return Review(kind, level, title, reason, quote_excerpt(text, cue), question)

    if has(r"\b(?:landlord|owner|lessor)\b.{0,90}\b(?:enter|access|change the locks?|remove the tenant['’]?s belongings)\b") and has(
        r"\b(?:without (?:notice|consent|court|a court order)|at any time|change the locks?|remove the tenant['’]?s belongings)\b"):
        return result("Unrestricted entry or possession", "The wording allows entry or changes to possession without notice, consent, or a stated process.",
                      "What notice and process should apply before entry or changing the locks?",
                      r"enter|change the locks?|remove the tenant['’]?s belongings", "high", "commercial_concern")

    if category == "penalty" and has(r"\b(?:any penalty|penalty considered appropriate|at (?:the )?landlord['’]?s discretion|without (?:giving )?reasons|without (?:an )?opportunity to respond)\b"):
        return result("Discretionary penalty terms", "The wording gives one party broad discretion to set or impose penalties without a clear process.",
                      "Can the penalty amount, reasons, and response process be stated clearly?",
                      r"penalt|without (?:giving )?reasons|opportunity to respond", "high", "commercial_concern")

    if category == "deposit" and not in_sentence(
        rf"(?:refund\w*|return\w*|वापस\w*).{{0,70}}(?:{DURATION}|\bimmediately\b|on the date of|on handover|at handover|upon handover)|"
        rf"(?:{DURATION}).{{0,45}}(?:refund\w*|return\w*|वापस)|\bnon[- ]?refundable\b|वापस नहीं"
    ):
        return result("No clear deposit refund deadline", "This deposit passage does not give a clear deadline for the refund.",
                      "Can we agree on a refund deadline after handover?", r"refund|deposit|जमा")
    if category == "penalty" and has(FEE) and not in_sentence(
        rf"{FEE}.{{0,45}}{AMOUNT}|{AMOUNT}\s+(?:(?:as|in|for)\s+(?:a |the )?)?{FEE}|\bno {FEE}\b|{FEE} (?:is|will be) waived[.!]?$"
    ):
        return result("No clear penalty amount or formula", "A charge is mentioned, but this passage does not show a clear way to calculate it.",
                      "What is the exact charge, calculation, or maximum?", r"penalt|late (?:fee|charge)|जुर्माना")
    if (category == "termination" or (category == "notice" and has(r"reasonable|advance|before|prior|पहले"))) and not in_sentence(
        rf"{NOTICE_PERIOD}|\bwithout (?:prior )?notice\b|\bno notice (?:is )?required\b|\b(?:immediate termination|terminate immediately)\b"
    ):
        return result("Notice period is not clear", "The passage does not clearly state how much advance notice is needed.",
                      "How many days' written notice does each side need to give?", r"notice|terminat|नोटिस")
    if category == "liability" and has(r"\b(?:all|any and all) (?:loss|damage|cost|claim)|whatsoever|regardless of cause|किसी भी कारण"):
        actor = re.search(r"\b(tenant|landlord|lessor|lessee) (?:is|shall be|will be) liable\b", body, re.I)
        same_actor = actor and in_sentence(rf"liable.{{0,65}}(?:caused by (?:the )?{actor[1]}\b|"
                                          rf"arising from (?:the )?{actor[1]}['’]s (?:breach|negligence))")
        broad_exception = has(r"regardless of cause|whatsoever|(?:even |including )(?:(?:those )?caused|when)|किसी भी कारण")
        if broad_exception or not (has(r"\bonly to the extent\b") or same_actor):
            return result("Broad liability wording", "The wording covers a wide range of losses without a clear limit for cause or responsibility.",
                          "Which losses are covered, and when does this responsibility apply?", r"all (?:loss|damage|cost|claim)|regardless|liable|देयता",
                          "high", "commercial_concern")
    if category == "renewal" and has(r"\b(?:automat\w*|auto[- ]renew\w*)\b|स्वतः|अपने आप") and not (
        in_sentence(NOTICE_PERIOD) and has(rf"\b(?:same terms|same period)\b|(?:renew\w*|exten\w*)(?: automatically)? for (?:an? (?:additional )?)?(?:{DURATION})")
    ):
        return result("Automatic renewal details are unclear", "This passage mentions automatic renewal without clearly specifying both the renewed terms or period and how to opt out.",
                      "What changes on renewal, and when and how can either side opt out?", r"automat|renew|नवीनीकरण")
    has_repair_commitment = has(r"\b(?:repairs?|maintenance|upkeep)\b.{0,65}\b(?:arrang\w*|discuss\w*|necessary|as needed|expense|cost|pay\w*)\b|"
                                r"\b(?:arrang\w*|discuss\w*|pay\w*)\b.{0,65}\b(?:repairs?|maintenance|upkeep)\b")
    if category == "maintenance" and has_repair_commitment and not in_sentence(
        r"\b(?:tenant|landlord|owner|lessor|lessee)\b .{0,18}?\b(?:shall |must |will )?(?:is responsible for|arrang\w*|mak\w*|pay\w* for|"
        r"handl\w*|perform\w*|cover\w*|carry out)\b.{0,65}\b(?:repairs?|maintenance|upkeep)|"
        r"\b(?:tenant|landlord|owner|lessor|lessee) (?:shall|must|will) (?:maintain|repair)\b|"
        r"\b(?:repairs?|maintenance)\b.{0,25}\b(?:paid|handled|carried out|arranged) by (?:the )?(?:tenant|landlord|owner)|किरायेदार.{0,30}(?:करेगा|देगा)|मकान मालिक.{0,30}(?:करेगा|देगा)"
    ):
        return result("Maintenance responsibility is unclear", "This passage does not clearly say who should arrange or pay for the work.",
                      "Who arranges and pays for routine upkeep and major repairs?", r"maintenan|repairs?|मरम्मत")
    return None


def review_termination_asymmetry(spans: list[Span]) -> tuple[Span, Review] | None:
    """Compare explicit landlord and tenant notice periods across termination passages."""
    word_numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
                    "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20,
                    "thirty": 30, "forty-five": 45, "sixty": 60, "ninety": 90}

    def period(text: str, actor: str) -> tuple[int, str] | None:
        for sentence in re.split(r"(?<=[.!?])\s+", compact(text)):
            if not re.search(rf"\b{actor}\b", sentence, re.I) or not re.search(r"terminat|vacat|move out", sentence, re.I):
                continue
            match = re.search(rf"({DURATION})(?:['’]s?)?\s+(?:of\s+)?(?:written\s+)?notice|notice\s+(?:of\s+)?({DURATION})", sentence, re.I)
            if not match:
                continue
            phrase = match.group(1) or match.group(2)
            count = re.match(r"\d+", phrase)
            if count:
                value = int(count.group())
            else:
                word = phrase.split()[0].casefold()
                value = word_numbers.get(word, -1)
            if value >= 0:
                unit = re.search(r"(?:days?|weeks?|months?|years?)\b", phrase, re.I)
                multiplier = {"day": 1, "days": 1, "week": 7, "weeks": 7,
                              "month": 30, "months": 30, "year": 365, "years": 365}
                normalized = value * multiplier.get(unit.group().casefold(), 1) if unit else value
                return normalized, sentence
        return None

    landlord = tenant = None
    landlord_span = None
    for span in spans:
        if span.analysis_excluded:
            continue
        landlord_period = period(span.text, "landlord")
        tenant_period = period(span.text, "tenant")
        if landlord_period:
            landlord, landlord_span = landlord_period, span
        if tenant_period:
            tenant = tenant_period
    if landlord and tenant and landlord[0] != tenant[0] and landlord_span:
        review = Review(
            "contractual_ambiguity", "medium", "Different termination notice periods",
            f"The landlord's notice period differs from the tenant's ({landlord[0]} versus {tenant[0]} days).",
            quote_excerpt(landlord_span.text, r"\b(?:landlord|terminat)\b"),
            "Can the termination notice period and process be made consistent for both parties?",
        )
        return landlord_span, review
    return None
