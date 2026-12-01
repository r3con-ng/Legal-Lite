from datetime import datetime
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, field_validator, model_validator

Language = Literal["en", "hi"]
Category = Literal[
    "rent", "deposit", "maintenance", "termination", "notice", "penalty", "renewal", "liability",
    "dispute_resolution", "other",
]
RiskCategory = Literal["legal_concern", "contractual_ambiguity", "commercial_concern"]
Level = Literal["high", "medium", "low"]
Confidence = Literal["high", "moderate", "low"]
DocumentStatus = Literal["uploaded", "processing", "ready", "failed"]
JobStatus = Literal["queued", "processing", "completed", "failed"]
ExtractionMethod = Literal["native_pdf", "ocr", "docx", "no_text"]
Quality = Literal["good", "low", "empty"]
T = TypeVar("T")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Meta(BaseModel):
    request_id: UUID
    api_version: Literal["v1"] = "v1"


class Envelope(BaseModel, Generic[T]):
    data: T
    meta: Meta


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list = Field(default_factory=list)


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
    meta: dict[str, UUID]


class Credentials(Input):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=12, max_length=128)


class UserInfo(BaseModel):
    user_id: UUID
    email: str
    created_at: datetime


class Capabilities(BaseModel):
    max_upload_mb: int
    max_document_pages: int
    cloud_available: bool
    cloud_display_name: str | None = None


class Uploaded(BaseModel):
    document_id: UUID
    status: DocumentStatus
    filename: str


class DocumentInfo(Uploaded):
    kind: Literal["pdf", "docx"]
    mime_type: str
    size_bytes: int
    page_count: int | None
    language_hint: Language | None
    created_at: datetime
    latest_analysis_id: UUID | None = None
    error_code: str | None = None


class DocumentList(BaseModel):
    items: list[DocumentInfo]
    next_cursor: UUID | None


class PageInfo(BaseModel):
    page_number: int
    text: str
    extraction_method: ExtractionMethod
    quality: Quality
    ocr_confidence: float | None = None


class InferenceOptions(Input):
    provider: Literal["local", "cloud"] = "local"
    cloud_consent: StrictBool = False


class AnalyzeRequest(Input):
    languages: list[Language] = Field(default_factory=lambda: ["en", "hi"], min_length=1, max_length=2)
    include_risk_observations: bool = True
    inference: InferenceOptions = Field(default_factory=InferenceOptions)

    @field_validator("languages")
    @classmethod
    def distinct_languages(cls, languages: list[Language]):
        if len(set(languages)) != len(languages):
            raise ValueError("Languages must be distinct")
        return languages


class Explanation(Input):
    plain_language: str = Field(min_length=1, max_length=1700)
    key_points: list[str] = Field(default_factory=list, max_length=7)
    uncertain: bool = False


class ClauseInfo(BaseModel):
    clause_id: UUID
    position: int
    title: str
    category: Category
    page_start: int
    page_end: int
    offset_start: int
    offset_end: int
    original_text: str
    explanations: dict[Language, Explanation]


class ObservationInfo(BaseModel):
    observation_id: UUID
    clause_id: UUID
    page_number: int
    category: RiskCategory
    level: Level
    title: str
    reason: str
    supporting_excerpt: str
    suggested_question: str
    legal_source_ids: list[str]
    confidence: Confidence
    origin: Literal["rule", "model"]


class LegalSourceInfo(BaseModel):
    source_id: str
    title: str
    publisher: str
    url: str
    jurisdiction: str
    document_type: str
    provision: str
    version_metadata: dict[str, str]
    overview: str


class AnalysisJob(BaseModel):
    analysis_id: UUID
    status: JobStatus


class AnalysisInfo(AnalysisJob):
    document_id: UUID
    created_at: datetime
    completed_at: datetime | None = None
    options: AnalyzeRequest
    model_provider: Literal["local", "cloud", "fallback"] | None = None
    model_name: str | None = None
    used_fallback: bool = False
    summary: dict[Language, str] | None = None
    clause_ids: list[UUID] = Field(default_factory=list)
    observations: list[ObservationInfo] = Field(default_factory=list)
    legal_source_ids: list[str] = Field(default_factory=list)
    error_code: str | None = None


class Citation(BaseModel):
    type: Literal["document_clause", "legal_source"]
    clause_id: UUID | None = None
    page_number: int | None = None
    source_id: str | None = None
    excerpt: str


class ChatRequest(Input):
    session_id: UUID | None = None
    analysis_id: UUID | None = None
    message: str = Field(min_length=2, max_length=2000)
    language: Language = "en"

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value):
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Messages may not contain null characters")
            return value.strip()
        return value


class ChatAnswer(BaseModel):
    session_id: UUID
    message_id: UUID
    analysis_id: UUID
    answer: str
    insufficient_evidence: bool
    citations: list[Citation]


class ChatSessionInfo(BaseModel):
    session_id: UUID
    analysis_id: UUID
    created_at: datetime
    updated_at: datetime


class ChatMessageInfo(BaseModel):
    message_id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    insufficient_evidence: bool
    citations: list[Citation]


class ChatHistory(ChatSessionInfo):
    messages: list[ChatMessageInfo]


class TranslationRequest(Input):
    text: str = Field(min_length=1, max_length=8000)
    source_language: Language
    target_language: Language
    context: Literal["rental_agreement"] = "rental_agreement"

    @model_validator(mode="after")
    def validate_languages(self):
        if self.source_language == self.target_language or not self.text.strip():
            raise ValueError("Provide text and two distinct languages")
        return self


class TranslationInfo(Input):
    translated_text: str = Field(min_length=1, max_length=16000)
    uncertain: bool = True


class ReportInfo(BaseModel):
    report_id: UUID
    status: JobStatus
    expires_at: datetime
    error_code: str | None = None
