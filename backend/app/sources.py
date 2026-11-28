import json
import re
from dataclasses import dataclass
from pathlib import Path

from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, select
from sqlalchemy.orm import Session

from .db import LegalChunk, LegalSource
from .models import Ollama
from .schemas import LegalSourceInfo

DATA = Path(__file__).with_name("data")
STOP = set("a an and are as at be by can could did do does for from how i in is it me my of on or our shall should the their them they this to was what when where which who why will with would you your agreement clause can क्या कब कैसे की का के क्या मुझे को है में से और कौन कितने".split())
ALIASES = {
    "apartment": "property", "premises": "property", "flat": "property", "unit": "property",
    "eviction": "terminate", "quit": "terminate", "ending": "terminate", "end": "terminate",
    "ends": "terminate", "terminating": "terminate", "termination": "terminate", "terminated": "terminate",
    "tenancy": "lease", "leasing": "lease", "leases": "lease", "landlord": "lessor", "tenant": "lessee",
    "repairs": "repair", "upkeep": "maintenance", "repairing": "repair", "refundable": "refund",
    "refunded": "refund", "returned": "return", "returning": "return", "handover": "handover",
    "deducted": "deduct", "deductions": "deduct", "renewal": "renew", "renews": "renew",
    "penalties": "penalty", "charges": "charge", "fees": "fee", "liable": "liability",
    "अवधि": "period", "दिन": "days", "किराया": "rent", "किराए": "rent", "किरायेदार": "lessee",
    "किरायेदारी": "lease", "जमा": "deposit", "रिफंड": "refund", "वापस": "refund", "वापसी": "refund",
    "नोटिस": "notice", "सूचना": "notice", "खाली": "terminate", "समाप्त": "terminate",
    "समाप्ति": "terminate", "समर्पण": "surrender", "जब्ती": "forfeiture", "ज़ब्ती": "forfeiture",
    "मरम्मत": "repair", "रखरखाव": "maintenance", "जुर्माना": "penalty",
    "नवीनीकरण": "renew", "देयता": "liability", "विवाद": "dispute", "कानून": "law", "कानूनी": "legal",
    "रकम": "amount", "समय": "time", "अंतिम": "deadline", "तारीख": "date", "देरी": "late",
}
GENERIC_SOURCE_TERMS = {"act", "lease", "property", "lessor", "lessee", "legal", "law", "section", "india", "rental"}


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+|[\u0900-\u0963\u0966-\u097f]+", text.lower())
    return {ALIASES.get(word, word) for word in words if word not in STOP and len(word) > 1}


def seed_sources(session: Session) -> None:
    for item in json.loads((DATA / "legal-sources.json").read_text(encoding="utf-8")):
        fields = {key: value for key, value in item.items() if key not in {"overview", "keywords"}}
        session.merge(LegalSource(**fields))
        chunk = session.get(LegalChunk, item["id"])
        if chunk is None:
            session.add(LegalChunk(id=item["id"], source_id=item["id"], content=item["overview"], keywords=item["keywords"]))
        else:
            if chunk.content != item["overview"]:
                chunk.embedding = None
                chunk.embedding_model = None
            chunk.content, chunk.keywords = item["overview"], item["keywords"]


@dataclass(frozen=True)
class LegalHit:
    source: LegalSourceInfo
    method: str
    score: float


def source_info(source: LegalSource, chunk: LegalChunk) -> LegalSourceInfo:
    return LegalSourceInfo(source_id=source.id, title=source.title, publisher=source.publisher, url=source.url,
                           jurisdiction=source.jurisdiction, document_type=source.document_type,
                           provision=source.provision, version_metadata=source.version_metadata,
                           overview=chunk.content)


def filtered_sources(jurisdiction: str, document_type: str):
    return (select(LegalSource, LegalChunk).join(LegalChunk, LegalChunk.source_id == LegalSource.id)
            .where(LegalSource.jurisdiction == jurisdiction, LegalSource.document_type == document_type))


def has_vectors(session: Session, model: str, jurisdiction: str = "IN", document_type: str = "rental_agreement") -> bool:
    if session.get_bind().dialect.name != "postgresql":
        return False
    return session.execute(filtered_sources(jurisdiction, document_type).where(
        LegalChunk.embedding_model == model, LegalChunk.embedding.is_not(None)).limit(1)).first() is not None


def retrieve_legal(session: Session, query: str, *, jurisdiction: str = "IN", document_type: str = "rental_agreement",
                   limit: int = 3, vector: list[float] | None = None, embedding_model: str = "bge-m3") -> list[LegalHit]:
    terms = tokens(query) - GENERIC_SOURCE_TERMS
    base = filtered_sources(jurisdiction, document_type)
    hits = {}
    for source, chunk in session.execute(base):
        # Curated English/Hindi keywords gate lexical retrieval; general tenancy words alone aren't enough.
        score = len(terms & tokens(" ".join(chunk.keywords)))
        if score:
            hits[source.id] = LegalHit(source_info(source, chunk), "keyword", float(score))
    if vector is not None and session.get_bind().dialect.name == "postgresql":
        distance = cast(LegalChunk.embedding, Vector(1024)).cosine_distance(vector)
        ranked = (base.add_columns(distance.label("distance"))
                  .where(LegalChunk.embedding.is_not(None), LegalChunk.embedding_model == embedding_model)
                  .order_by(distance).limit(max(limit * 2, 5)))
        for source, chunk, cosine_distance in session.execute(ranked):
            if cosine_distance is None:
                continue
            prior = hits.get(source.id)
            if prior or cosine_distance <= 0.35:
                hits[source.id] = LegalHit(source_info(source, chunk), "hybrid" if prior else "vector",
                                           (prior.score if prior else 0) + max(0, 1 - cosine_distance))
    return sorted(hits.values(), key=lambda hit: (-hit.score, hit.source.source_id))[:limit]


def build_embeddings(session: Session, model: Ollama) -> int:
    if session.get_bind().dialect.name != "postgresql":
        raise ValueError("Vector ingestion requires PostgreSQL with pgvector")
    rows = session.execute(select(LegalSource, LegalChunk).join(LegalChunk).order_by(LegalChunk.id)).all()
    if not rows:
        return 0
    docs = [f"{src.title}, {src.provision}: {chunk.content}\nKeywords: {', '.join(chunk.keywords)}" for src, chunk in rows]
    vectors = model.embed(docs, timeout=180)
    for (_, chunk), vector in zip(rows, vectors, strict=True):
        chunk.embedding, chunk.embedding_model = vector, model.embedding_name
    return len(vectors)
