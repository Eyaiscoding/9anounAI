"""Wire contracts for the FastAPI routes."""
from typing import Literal
from pydantic import BaseModel, Field

Language = Literal["fr", "ar", "en"]
Risk = Literal["low", "medium", "high"]


class Citation(BaseModel):
    source: str
    article_number: str
    effective_date: str = "unknown"
    language: Literal["fr", "ar"]
    excerpt: str | None = None
    full_text: str | None = None
    source_id: str | None = None
    instrument: str | None = None
    instrument_date: str | None = None
    publication_date: str | None = None
    review_date: str | None = None
    source_url: str | None = None
    page: int | None = None
    pdf_page: int | None = None
    version_status: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=10, max_length=5000)
    language: Language = "fr"
    context: str | None = Field(default=None, max_length=5000)


class CaseBrief(BaseModel):
    summary: str
    key_facts: list[str] = Field(max_length=3)
    legal_areas: list[str]


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    risk_level: Risk
    needs_lawyer: bool
    recommended_specialty: str | None = None
    case_brief: CaseBrief | None = None
    disclaimer: str
    classification_available: bool = True
    analysis_ref: str | None = None

    model_config = {"json_schema_extra": {"example": {
        "answer": "La loi du 21 mai 2025 exclut la période d’essai dans les contrats de travail à durée déterminée.",
        "citations": [{"source": "Code du travail", "article_number": "Article 6-4",
                       "effective_date": "unknown", "instrument_date": "2025-05-21",
                       "publication_date": "2025-05-23", "page": 1296, "language": "fr"}],
        "risk_level": "medium", "needs_lawyer": False, "case_brief": None,
        "disclaimer": "Information juridique générale. Elle ne remplace pas un avis d’avocat.",
    }}}


class FlaggedClause(BaseModel):
    clause_text: str
    severity: Literal["green", "yellow", "red"]
    explanation: str
    cited_article: str | None = None
    suggested_revision: str | None = None
    clause_id: str | None = None
    page: int | None = None
    start: int | None = Field(default=None, description="Unicode code point offset in extracted page text")
    end: int | None = None
    label: str | None = None
    title: str | None = None
    evidence: list[Citation] = Field(default_factory=list)
    verification_method: Literal["statutory_check"] | None = None


class DocumentPage(BaseModel):
    page: int
    text: str


class ContractAnalysisResponse(BaseModel):
    flagged_clauses: list[FlaggedClause]
    overall_risk: Risk
    summary: str
    disclaimer: str
    pages: list[DocumentPage] = Field(default_factory=list)
    review_status: Literal["complete", "incomplete"] = "complete"
    unreviewed_count: int = 0


class HealthResponse(BaseModel):
    status: str
    indexed_articles: int
    database_ready: bool
    version: str
    ollama_model: str | None = None
    embedding_model: str | None = None
    last_etl_run: str | None = None


class IngestResponse(BaseModel):
    success: bool
    message: str
    articles_indexed: int
    sources_processed: list[str]


class SignupRequest(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=72)


class AuthResponse(BaseModel):
    user: dict
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600


class CaseDraft(BaseModel):
    statement: str = Field(min_length=1, max_length=6000)
    facts: str = Field(default="", max_length=6000)
    missing_dates: str = Field(default="", max_length=3000)
    questions: str = Field(default="", max_length=3000)
    documents: str = Field(default="", max_length=3000)
    contract_excerpt: str | None = Field(default=None, max_length=5000)
