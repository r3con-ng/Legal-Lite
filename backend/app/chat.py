from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import select

from .auth import Owner
from .clauses import TextMap
from .db import ChatMessage, ChatSession, DocumentPage, as_utc, new_id, utcnow
from .intelligence import answer_question, rank_clauses
from .models import ModelUnavailable
from .runtime import CapacityError, get_clauses, latest_analysis
from .schemas import ChatAnswer, ChatHistory, ChatMessageInfo, ChatRequest, ChatSessionInfo, Envelope
from .sources import has_vectors, retrieve_legal
from .web import RT, APIError, ok, require_analysis, require_document

router = APIRouter(prefix="/documents/{document_id}/chat", tags=["Document chat"])


def owned_session(db, owner_id, doc_id, session_id) -> ChatSession:
    row = db.scalar(select(ChatSession).where(ChatSession.id == str(session_id), ChatSession.document_id == str(doc_id),
                             ChatSession.owner_id == owner_id))
    if row is None:
        raise APIError("NOT_FOUND")
    return row


def session_info(row: ChatSession) -> ChatSessionInfo:
    return ChatSessionInfo(session_id=row.id, analysis_id=row.analysis_id, created_at=as_utc(row.created_at),
                           updated_at=as_utc(row.updated_at))


@router.get("", response_model=Envelope[list[ChatSessionInfo]])
def sessions(document_id: UUID, request: Request, runtime: RT, owner: Owner, analysis_id: UUID | None = None):
    with runtime.db() as db:
        doc = require_document(db, document_id, owner.id)
        query = select(ChatSession).where(ChatSession.owner_id == owner.id, ChatSession.document_id == doc.id)
        if analysis_id:
            query = query.where(ChatSession.analysis_id == str(analysis_id))
        rows = db.scalars(query.order_by(ChatSession.updated_at.desc()).limit(40)).all()
        return ok(request, [session_info(row) for row in rows])


@router.get("/{session_id}", response_model=Envelope[ChatHistory])
def history(document_id: UUID, session_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        require_document(db, document_id, owner.id)
        session = owned_session(db, owner.id, document_id, session_id)
        rows = db.scalars(select(ChatMessage).where(ChatMessage.session_id == session.id)
                          .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(200)).all()
        return ok(request, ChatHistory(**session_info(session).model_dump(), messages=[
            ChatMessageInfo(message_id=row.id, role=row.role, content=row.content,
                            created_at=as_utc(row.created_at), insufficient_evidence=row.insufficient_evidence,
                            citations=row.citations) for row in reversed(rows)
        ]))


@router.post("", response_model=Envelope[ChatAnswer])
def ask(document_id: UUID, data: ChatRequest, request: Request, runtime: RT, owner: Owner):
    runtime.rate.check("chat", owner.id, 15)
    if not runtime.gate.acquire(blocking=False):
        raise CapacityError
    try:
        with runtime.db() as db:
            doc = require_document(db, document_id, owner.id)
            existing = owned_session(db, owner.id, doc.id, data.session_id) if data.session_id else None
            target_id = existing.analysis_id if existing else data.analysis_id
            if existing and data.analysis_id and str(data.analysis_id) != existing.analysis_id:
                raise APIError("NOT_FOUND")
            target = require_analysis(db, target_id, owner.id) if target_id else latest_analysis(db, doc.id, completed=True)
            if not target or target.status != "completed":
                raise APIError("ANALYSIS_NOT_READY")
            if target.document_id != doc.id:
                raise APIError("NOT_FOUND")
            session_id = existing.id if existing else new_id()
            prior = db.scalar(select(ChatMessage.content).where(ChatMessage.session_id == session_id, ChatMessage.role == "user")
                              .order_by(ChatMessage.created_at.desc()).limit(1)) if existing else None
            clauses = get_clauses(db, target.id)
            source = TextMap.from_pages(db.scalars(select(DocumentPage.text).where(DocumentPage.document_id == doc.id)
                                                   .order_by(DocumentPage.page_number)))
            vector_enabled = runtime.settings.vector_retrieval_enabled and runtime.local is not None and has_vectors(
                db, runtime.settings.ollama_embedding_model)
        context = rank_clauses(clauses, data.message, 1)
        query = data.message if context or not prior else f"{data.message}\n{prior}"
        vector = None
        if vector_enabled:
            try:
                vector_query = query + (f"\n{context[0].title}: {context[0].original_text[:400]}" if context else "")
                vector = runtime.ollama.embed([vector_query], timeout=5)[0]
            except ModelUnavailable:
                pass  # keyword retrieval remains available; no network fallback.
        with runtime.db() as db:
            refs = [hit.source for hit in retrieve_legal(db, query, vector=vector,
                    embedding_model=runtime.settings.ollama_embedding_model)]
        text, insufficient, citations = answer_question(data.message, data.language, clauses, refs, source, runtime.local, prior)
        with runtime.lock, runtime.db.begin() as db:
            require_document(db, doc.id, owner.id, lock=True)
            if existing:
                session = owned_session(db, owner.id, doc.id, session_id)
                session.updated_at = utcnow()
            else:
                db.add(ChatSession(id=session_id, document_id=doc.id, analysis_id=target.id, owner_id=owner.id))
                db.flush()
            db.add(ChatMessage(session_id=session_id, role="user", content=data.message))
            db.flush()  # preserve user/assistant ordering
            msg = ChatMessage(id=new_id(), session_id=session_id, role="assistant", content=text,
                insufficient_evidence=insufficient, citations=[citation.model_dump(mode="json") for citation in citations])
            db.add(msg)
        return ok(request, ChatAnswer(session_id=session_id, message_id=msg.id, analysis_id=target.id,
                   answer=text, insufficient_evidence=insufficient, citations=citations))
    finally:
        runtime.gate.release()
