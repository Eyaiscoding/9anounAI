"""FastAPI entry point for the legal workspace and its existing API clients."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from typing import Annotated

from email_validator import validate_email, EmailNotValidError
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi.errors import RateLimitExceeded
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import __version__, analysis_cache
from app.auth import JWTManager, PasswordHasher, get_current_user
from app.brief_export import CaseBriefExporter
from app.config import settings
from app.contract_analyzer import ContractAnalyzer, ContractFileError
from app.database import Case, Lawyer, User, get_db, init_database
from app.etl.load import ENCODER, LegalDocumentLoader
from app.llm import initialize_ollama_client
from app.matchmaking import LawyerMatcher
from app.rag import LegalRAG
from app.schemas import (AuthResponse, CaseDraft, ChatRequest, ChatResponse, ContractAnalysisResponse,
                         HealthResponse, IngestResponse, Language, LoginRequest, SignupRequest)
from app.security import (PDFValidator, PromptInjectionDetector, SecurityHeadersMiddleware,
                          get_limiter, initialize_api_key_auth, validate_question, verify_api_key)

logger = logging.getLogger(__name__)
logging.basicConfig(level=settings.log_level.upper())
limiter = get_limiter()
inference_slot = Lock()
etl_slot = Lock()
rag_system = None
contract_analyzer = None
loader = None
ollama_client = None


@asynccontextmanager
async def lifespan(_app):
    global loader, rag_system, contract_analyzer, ollama_client
    from starlette.concurrency import run_in_threadpool
    await run_in_threadpool(init_database)
    initialize_api_key_auth(api_keys=[key.strip() for key in settings.admin_api_keys.split(",") if key.strip()])

    def initialize():
        global loader, rag_system, contract_analyzer, ollama_client
        try:
            loader = LegalDocumentLoader()
        except Exception as exc:
            logger.warning("Index indisponible (%s)", type(exc).__name__)
        try:
            ollama_client = initialize_ollama_client(
                settings.ollama_base_url, chat_model_override=settings.ollama_chat_model_override,
            )
        except RuntimeError:
            logger.warning("Modèle Ollama indisponible au démarrage")
        if loader is not None and ollama_client is not None:
            rag_system = LegalRAG(loader, ollama_client)
            contract_analyzer = ContractAnalyzer(rag_system, ollama_client)
    await run_in_threadpool(initialize)
    yield
    loader = rag_system = contract_analyzer = ollama_client = None


app = FastAPI(title="9anounAI Legal API", version=__version__, lifespan=lifespan)
app.state.limiter = limiter
app.add_middleware(SecurityHeadersMiddleware)
origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials="*" not in origins,
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def no_api_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": "rate_limit"})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(issue["loc"]), "type": issue["type"]} for issue in exc.errors()
    ]})


@app.get("/")
def root():
    return {"name": "9anounAI Legal API", "version": __version__, "docs": "/docs",
            "health": "/api/health", "status": "operational"}


@app.get("/api/health", response_model=HealthResponse)
def health_check():
    stats = loader.get_collection_stats() if loader is not None else {"total_articles": 0}
    count = stats["total_articles"]
    model_ready = ollama_client is not None and ollama_client.health_check()
    last_run = loader.get_last_etl_run() if loader is not None else None
    return HealthResponse(status="healthy" if count and model_ready else "unhealthy",
                          indexed_articles=count, database_ready=count > 0, version=__version__,
                          ollama_model=ollama_client.chat_model if ollama_client else None,
                          embedding_model=ENCODER if loader else None,
                          last_etl_run=last_run["timestamp"] if last_run else None)


def normalized_email(raw):
    return validate_email(raw, check_deliverability=False).normalized.casefold()


def auth_response(user):
    return AuthResponse(user=user.to_dict(), access_token=JWTManager.create_access_token(
        user_id=user.id, email=user.email, role=user.role))


@app.post("/api/auth/signup", response_model=AuthResponse)
@limiter.limit("5/hour")
def signup(request: Request, signup_data: SignupRequest, db: Session = Depends(get_db)):
    try:
        email = normalized_email(signup_data.email)
    except EmailNotValidError:
        raise HTTPException(400, "invalid_email") from None
    name = signup_data.full_name.strip()
    if len(name) < 2 or len(signup_data.password.encode()) > 72:
        raise HTTPException(422, "invalid_signup")
    user = User(email=email, full_name=name, role="client", is_active=True,
                password_hash=PasswordHasher.hash_password(signup_data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "email_exists") from None
    return auth_response(user)


@app.post("/api/auth/login", response_model=AuthResponse)
@limiter.limit("10/minute")
def login(request: Request, login_data: LoginRequest, db: Session = Depends(get_db)):
    try:
        email = normalized_email(login_data.email)
    except EmailNotValidError:
        raise HTTPException(401, "bad_credentials") from None
    user = db.query(User).filter(func.lower(User.email) == email).first()
    if not user or len(login_data.password.encode()) > 72 or not PasswordHasher.verify_password(
        login_data.password, user.password_hash
    ):
        raise HTTPException(401, "bad_credentials")
    if not user.is_active:
        raise HTTPException(403, "inactive_account")
    return auth_response(user)


@app.get("/api/auth/me")
@limiter.limit("30/minute")
def me(request: Request, user: User = Depends(get_current_user)):
    return {"user": user.to_dict()}


def analyze_question(question, language, context=None):
    if rag_system is None:
        raise HTTPException(503, "analysis_unavailable")
    if not inference_slot.acquire(blocking=False):
        raise HTTPException(429, "model_busy")
    try:
        return rag_system.answer_question(question, language, context)
    except (RuntimeError, ValueError):
        logger.warning("Legal analysis service failed")
        raise HTTPException(503, "analysis_unavailable") from None
    finally:
        inference_slot.release()


@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit("10/minute")
def chat(request: Request, response: Response, chat_request: ChatRequest):
    question = validate_question(chat_request.question)
    context = chat_request.context
    if context:
        context = PromptInjectionDetector.sanitize_input(context, raise_on_suspicious=True)
    result = analyze_question(question, chat_request.language, context)
    session = request.cookies.get(analysis_cache.COOKIE) or token_urlsafe(24)
    ref = analysis_cache.remember(session, question, chat_request.language, settings.chroma_collection, result)
    response.set_cookie(analysis_cache.COOKIE, session, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=analysis_cache.TTL, path="/api")
    return ChatResponse(**result, analysis_ref=ref, disclaimer=settings.legal_disclaimer)


@app.post("/api/analyze-contract", response_model=ContractAnalysisResponse)
@limiter.limit("5/minute")
def analyze_contract(request: Request, file: UploadFile = File(...)):
    data = file.file.read(PDFValidator.MAX_FILE_SIZE + 1)
    PDFValidator.validate_pdf(data, file.filename or "")
    if contract_analyzer is None:
        raise HTTPException(503, "analysis_unavailable")
    if not inference_slot.acquire(blocking=False):
        raise HTTPException(429, "model_busy")
    try:
        result = contract_analyzer.analyze_contract(BytesIO(data))
    except ContractFileError as exc:
        raise HTTPException(422, exc.code) from None
    finally:
        inference_slot.release()
    return ContractAnalysisResponse(**result, disclaimer=settings.legal_disclaimer)


@app.get("/api/lawyers")
@limiter.limit("30/minute")
def get_lawyers(request: Request, specialty: str | None = None, city: str | None = None,
                limit: Annotated[int, Query(ge=1, le=100)] = 20, db: Session = Depends(get_db)):
    lawyers = LawyerMatcher(db).find_lawyers(specialty=specialty, city=city, limit=limit)
    return {"count": len(lawyers), "lawyers": [lawyer.to_dict() for lawyer in lawyers],
            "filters_applied": {"specialty": specialty, "city": city}}


class MatchmakingRequest(BaseModel):
    question: str = Field(min_length=10, max_length=2000)
    language: Language = "fr"
    user_name: str | None = Field(default=None, max_length=200)
    user_email: str | None = Field(default=None, max_length=200)
    user_phone: str | None = Field(default=None, max_length=50)
    city_preference: str | None = Field(default=None, max_length=100)
    lawyer_id: int | None = None
    analysis_ref: str | None = Field(default=None, max_length=100)
    request_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{16,80}$")
    draft: CaseDraft | None = None
    include_ai_summary: bool = True


def match_response(case, match, request):
    origin = str(request.base_url).rstrip("/")
    return {"case_id": case.id, "share_token": case.share_token,
            "case": case.to_dict(include_share_token=True), "match": match.to_dict(),
            "ai_analysis": {"answer": case.ai_answer or case.ai_summary, "risk_level": case.risk_level,
                            "needs_lawyer": case.needs_lawyer, "recommended_specialty": case.detected_specialty},
            "share_link": f"{origin}/api/matchmaking/share/{case.share_token}",
            "pdf_export_url": f"{origin}/api/matchmaking/cases/{case.id}/export-pdf"}


@app.post("/api/matchmaking/request")
@limiter.limit("10/hour")
def create_matchmaking_request(request: Request, match_request: MatchmakingRequest,
                               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payload = match_request
    question = validate_question(payload.question)
    existing = None
    digest = None
    if payload.request_id:
        digest = sha256(payload.model_dump_json(exclude={"analysis_ref", "request_id"}).encode()).hexdigest()
        existing = db.query(Case).filter_by(user_id=user.id, request_key=payload.request_id).first()
    if existing:
        if existing.request_digest != digest:
            raise HTTPException(409, "request_changed")
        return match_response(existing, existing.match_requests[0], request)

    selected = db.get(Lawyer, payload.lawyer_id) if payload.lawyer_id else None
    if payload.lawyer_id and (not selected or not selected.verified or not selected.accepting_cases):
        raise HTTPException(404, "lawyer_unavailable")
    if selected and payload.city_preference and selected.city.casefold() != payload.city_preference.casefold():
        raise HTTPException(422, "lawyer_city_mismatch")
    # End the read transaction before model inference. Recheck eligibility before the write.
    db.rollback()
    analysis = analysis_cache.recover(payload.analysis_ref, request.cookies.get(analysis_cache.COOKIE),
                                      question, payload.language, settings.chroma_collection)
    if analysis is None:
        analysis = analyze_question(question, payload.language)
    matcher = LawyerMatcher(db)
    try:
        selected = db.get(Lawyer, payload.lawyer_id) if payload.lawyer_id else None
        if payload.lawyer_id and (not selected or not selected.verified or not selected.accepting_cases):
            raise HTTPException(404, "lawyer_unavailable")
        case = matcher.create_case(
            original_question=question, language=payload.language, triage_result=analysis,
            citations=[c.model_dump(exclude_none=True) for c in analysis["citations"]],
            user_id=user.id, user_name=payload.user_name or user.full_name, user_email=payload.user_email or user.email,
            user_phone=payload.user_phone,
        )
        case.reviewed_draft = payload.draft.model_dump_json() if payload.draft else None
        case.request_key, case.request_digest = payload.request_id, digest
        case.ai_answer = analysis["answer"] if payload.include_ai_summary else None
        if not payload.include_ai_summary:
            case.ai_summary = None
        if selected is None:
            candidates = matcher.find_best_match(case, city_preference=payload.city_preference, top_n=1)
            if not candidates:
                raise HTTPException(404, "lawyer_unavailable")
            selected = candidates[0]["lawyer"]
        match = matcher.create_match_request(case, selected)
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = db.query(Case).filter_by(user_id=user.id, request_key=payload.request_id).first() if payload.request_id else None
        if previous and previous.request_digest == digest:
            return match_response(previous, previous.match_requests[0], request)
        raise HTTPException(409, "request_conflict") from None
    except Exception:
        db.rollback()
        raise
    return match_response(case, match, request)


def accessible_case(db, case_id, user):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "case_unknown")
    assigned = user.role == "lawyer" and user.lawyer_profile_id and any(
        match.lawyer_id == user.lawyer_profile_id for match in case.match_requests
    )
    if user.role != "admin" and case.user_id != user.id and not assigned:
        raise HTTPException(403, "case_forbidden")
    return case


@app.get("/api/matchmaking/cases/{case_id}")
@limiter.limit("60/minute")
def get_case(request: Request, case_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = accessible_case(db, case_id, user)
    return {"case": case.to_dict(include_share_token=True), "matches": [m.to_dict() for m in case.match_requests]}


@app.get("/api/matchmaking/cases/{case_id}/export-pdf")
@limiter.limit("20/minute")
def export_case(request: Request, case_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = accessible_case(db, case_id, user)
    return Response(CaseBriefExporter().generate_pdf(case).getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="dossier-{case_id}.pdf"'})


@app.get("/api/matchmaking/share/{share_token}")
@limiter.limit("60/minute")
def shared_case(request: Request, share_token: str, db: Session = Depends(get_db)):
    case = LawyerMatcher(db).get_case_by_share_token(share_token)
    if not case:
        raise HTTPException(404, "case_unknown")
    match = case.match_requests[0] if case.match_requests else None
    return {"case": {"id": case.id, "status": case.status, "created_at": case.created_at,
                     "ai_summary": None, "cited_articles": [], "risk_level": None, "detected_specialty": None},
            "match": {"status": match.status} if match else None, "matched_lawyer": None,
            "disclaimer": settings.legal_disclaimer, "note": "Vue en lecture seule."}


@app.get("/api/etl/status")
@limiter.limit("20/minute")
def etl_status(request: Request, _key=Depends(verify_api_key)):
    if loader is None:
        raise HTTPException(503, "index_unavailable")
    stats = loader.get_collection_stats()
    models = ollama_client.get_model_info() if ollama_client else {}
    models["embedding_model"] = ENCODER
    return {"last_etl_run": loader.get_last_etl_run(), "collection": stats,
            "database_stats": stats, "ollama_models": models, "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/api/ingest", response_model=IngestResponse)
@limiter.limit("5/hour")
def ingest_data(request: Request, reset: bool = False, _key=Depends(verify_api_key)):
    from scripts.run_etl import run_etl_pipeline
    if reset:
        raise HTTPException(409, "new_snapshot_required")
    if not etl_slot.acquire(blocking=False):
        raise HTTPException(429, "etl_busy")
    try:
        result = run_etl_pipeline()
    except ValueError:
        raise HTTPException(409, "new_snapshot_required") from None
    finally:
        etl_slot.release()
    return IngestResponse(success=True, message="Collection validée.",
                          articles_indexed=result["collection"]["total_articles"],
                          sources_processed=result["source_files"])


dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (dist / "assets").is_dir():
    app.mount("/app/assets", StaticFiles(directory=dist / "assets"), name="app-assets")


@app.get("/app", include_in_schema=False)
@app.get("/app/{path:path}", include_in_schema=False)
def frontend(path: str = ""):
    index = dist / "index.html"
    if not index.is_file():
        raise HTTPException(404, "frontend_not_built")
    if path == "Contrat_exemple.pdf":
        return FileResponse(dist / path, media_type="application/pdf")
    if Path(path).suffix:
        raise HTTPException(404)
    return FileResponse(index)
