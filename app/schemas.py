"""
Pydantic schemas for API request/response validation
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from datetime import date


class Citation(BaseModel):
    """Citation metadata for legal article reference"""
    source: str = Field(..., description="Legal code or law name")
    article_number: str = Field(..., description="Article identifier")
    effective_date: str = Field(..., description="Date when article became effective")
    language: Literal["fr", "ar"] = Field(..., description="Language of the article")
    excerpt: Optional[str] = Field(None, description="Relevant excerpt from the article")


class ChatRequest(BaseModel):
    """Request schema for /api/chat endpoint"""
    question: str = Field(..., min_length=3, description="User's legal question")
    language: Literal["fr", "ar", "en"] = Field(
        "fr", 
        description="Preferred response language"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "question": "Quelle est la durée maximale d'un CDD en Tunisie?",
                "language": "fr"
            }
        }


class CaseBrief(BaseModel):
    """Auto-generated brief for lawyer escalation"""
    summary: str
    key_facts: List[str] = Field(..., max_length=3)
    legal_areas: List[str]


class ChatResponse(BaseModel):
    """Response schema for /api/chat endpoint"""
    answer: str = Field(..., description="Plain-language legal answer")
    citations: List[Citation] = Field(..., description="Exact article references")
    risk_level: Literal["low", "medium", "high"] = Field(
        ..., 
        description="Assessed complexity/risk level"
    )
    needs_lawyer: bool = Field(..., description="Whether lawyer consultation is recommended")
    recommended_specialty: Optional[str] = Field(
        None, 
        description="Legal specialty if lawyer needed"
    )
    case_brief: Optional[CaseBrief] = Field(
        None, 
        description="Auto-generated brief if needs_lawyer=True"
    )
    disclaimer: str = Field(..., description="Legal disclaimer")
    
    class Config:
        json_schema_extra = {
            "example": {
                "answer": "Selon la loi 2025-9, la durée maximale d'un CDD est de 4 ans...",
                "citations": [
                    {
                        "source": "Loi 2025-9 (CDD/CDI)",
                        "article_number": "Article 6-4",
                        "effective_date": "2025-05-21",
                        "language": "fr"
                    }
                ],
                "risk_level": "low",
                "needs_lawyer": False,
                "recommended_specialty": None,
                "case_brief": None,
                "disclaimer": "Information juridique basée sur les textes tunisiens vérifiés..."
            }
        }


class FlaggedClause(BaseModel):
    """Flagged clause in contract analysis"""
    clause_text: str = Field(..., description="Exact text of the clause")
    severity: Literal["green", "yellow", "red"] = Field(
        ..., 
        description="Risk level: green=ok, yellow=review, red=problematic"
    )
    explanation: str = Field(..., description="Why this clause is flagged")
    cited_article: Optional[str] = Field(None, description="Relevant legal article")
    suggested_revision: Optional[str] = Field(
        None, 
        description="Recommended clause revision"
    )


class ContractAnalysisResponse(BaseModel):
    """Response schema for /api/analyze-contract endpoint"""
    flagged_clauses: List[FlaggedClause] = Field(..., description="List of flagged clauses")
    overall_risk: Literal["low", "medium", "high"] = Field(
        ..., 
        description="Overall contract risk assessment"
    )
    summary: str = Field(..., description="High-level contract analysis summary")
    disclaimer: str = Field(..., description="Legal disclaimer")
    
    class Config:
        json_schema_extra = {
            "example": {
                "flagged_clauses": [
                    {
                        "clause_text": "Le bailleur peut résilier le bail sans préavis",
                        "severity": "red",
                        "explanation": "Clause abusive contraire au COC Article 626",
                        "cited_article": "COC Article 626",
                        "suggested_revision": "Le bailleur doit respecter un préavis de 3 mois..."
                    }
                ],
                "overall_risk": "medium",
                "summary": "2 clauses problématiques détectées nécessitant révision",
                "disclaimer": "Information juridique basée sur les textes tunisiens vérifiés..."
            }
        }


class HealthResponse(BaseModel):
    """Response schema for /api/health endpoint"""
    status: str = Field(..., description="API health status")
    indexed_articles: int = Field(..., description="Number of articles in database")
    database_ready: bool = Field(..., description="ChromaDB connection status")
    version: str = Field(..., description="API version")
    ollama_model: Optional[str] = Field(None, description="Active Ollama chat model")
    embedding_model: Optional[str] = Field(None, description="Active embedding model")
    last_etl_run: Optional[str] = Field(None, description="Timestamp of last ETL run")


class IngestResponse(BaseModel):
    """Response schema for /api/ingest endpoint"""
    success: bool
    message: str
    articles_indexed: int
    sources_processed: List[str]


# ============================================================================
# Authentication Schemas
# ============================================================================

class SignupRequest(BaseModel):
    """Request schema for user signup"""
    email: str = Field(..., description="User email address")
    password: str = Field(..., min_length=8, description="Password (min 8 characters)")
    full_name: str = Field(..., min_length=2, max_length=200, description="Full name")
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "ahmed.benali@example.tn",
                "password": "SecurePass123!",
                "full_name": "Ahmed Ben Ali"
            }
        }


class LoginRequest(BaseModel):
    """Request schema for user login"""
    email: str = Field(..., description="User email address")
    password: str = Field(..., description="Password")
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "ahmed.benali@example.tn",
                "password": "SecurePass123!"
            }
        }


class AuthResponse(BaseModel):
    """Response schema for authentication endpoints"""
    user: dict = Field(..., description="User profile (excludes password_hash)")
    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")
    expires_in: int = Field(default=3600, description="Token expiration in seconds")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user": {
                    "id": 1,
                    "email": "ahmed.benali@example.tn",
                    "full_name": "Ahmed Ben Ali",
                    "role": "client",
                    "is_active": True,
                    "created_at": "2026-12-24T10:30:00"
                },
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "expires_in": 3600
            }
        }
