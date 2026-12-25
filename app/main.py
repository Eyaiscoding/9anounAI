"""
QanounAI FastAPI Backend - Production Version
Secure, ETL-powered Tunisian LegalTech platform with Ollama LLM
"""
import json
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session
from fastapi import FastAPI, UploadFile, File, HTTPException, status, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app import __version__
from app.config import settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ContractAnalysisResponse,
    HealthResponse,
    IngestResponse,
    SignupRequest,
    LoginRequest,
    AuthResponse
)
from app.rag import LegalRAG
from app.triage import LawyerTriageClassifier
from app.contract_analyzer import ContractAnalyzer
from app.etl.load import LegalDocumentLoader
from app.llm import initialize_ollama_client, get_ollama_client
from app.security import (
    initialize_api_key_auth,
    verify_api_key,
    get_limiter,
    PDFValidator,
    PromptInjectionDetector,
    SecurityHeadersMiddleware,
    AuditLogger,
    validate_language,
    validate_question
)

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="QanounAI Legal API",
    description=(
        "Production-ready Tunisian LegalTech RAG Backend with Ollama LLM, "
        "article-based retrieval, strict citation enforcement, and lawyer triage classifier."
    ),
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# Configure CORS (use specific origins in production)
allowed_origins = settings.cors_origins.split(",") if hasattr(settings, 'cors_origins') else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rate limiting
limiter = get_limiter()
app.state.limiter = limiter

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    """Handle rate limit exceeded"""
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Rate limit exceeded. Please try again later."}
    )

# Initialize core services (will be set in startup)
rag_system: Optional[LegalRAG] = None
triage_classifier: Optional[LawyerTriageClassifier] = None
contract_analyzer: Optional[ContractAnalyzer] = None
loader: Optional[LegalDocumentLoader] = None


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global rag_system, triage_classifier, contract_analyzer, loader
    
    logger.info("=" * 70)
    logger.info("Starting QanounAI Legal API (Production Mode)")
    logger.info("=" * 70)
    
    try:
        # Initialize Ollama client
        logger.info("Initializing Ollama LLM client...")
        ollama_client = initialize_ollama_client(
            base_url=settings.ollama_base_url,
            chat_model_override=settings.ollama_chat_model_override,
            embedding_model_override=settings.ollama_embedding_model_override
        )
        
        model_info = ollama_client.get_model_info()
        logger.info(f"✓ Ollama initialized: {model_info['chat_model']}")
        
        # Initialize API key authentication
        logger.info("Initializing API key authentication...")
        api_keys = []
        if hasattr(settings, 'admin_api_keys') and settings.admin_api_keys:
            api_keys = settings.admin_api_keys.split(",")
        initialize_api_key_auth(api_keys=api_keys)
        logger.info("✓ API key auth initialized")
        
        # Initialize services
        logger.info("Initializing RAG system...")
        rag_system = LegalRAG()
        
        logger.info("Initializing triage classifier...")
        triage_classifier = LawyerTriageClassifier()
        
        logger.info("Initializing contract analyzer...")
        contract_analyzer = ContractAnalyzer()
        
        logger.info("Initializing document loader...")
        loader = LegalDocumentLoader()
        
        # Check database status
        stats = loader.get_collection_stats()
        if stats["total_articles"] == 0:
            logger.warning(
                "⚠️  No articles indexed! Run ETL pipeline: python scripts/run_etl.py"
            )
        else:
            logger.info(f"✓ Database ready with {stats['total_articles']} articles")
        
        logger.info("=" * 70)
        logger.info("QanounAI API startup complete ✓")
        logger.info("=" * 70)
    
    except Exception as e:
        logger.error(f"❌ Startup failed: {e}", exc_info=True)
        raise


@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information"""
    return {
        "name": "QanounAI Legal API",
        "version": __version__,
        "description": "Production-ready Tunisian LegalTech RAG Backend with Ollama",
        "docs": "/docs",
        "health": "/api/health",
        "status": "operational"
    }


@app.get(
    "/api/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="API Health Check",
    description="Check API status, database connection, Ollama status, and indexed articles count"
)
@limiter.limit("30/minute")
async def health_check(request: Request):
    """
    Health check endpoint
    Returns API status, database statistics, and Ollama model info
    """
    try:
        # Get database stats
        stats = loader.get_collection_stats()
        
        # Get Ollama info
        ollama = get_ollama_client()
        model_info = ollama.get_model_info()
        
        # Get last ETL run info
        last_etl = loader.get_last_etl_run()
        
        return HealthResponse(
            status="healthy",
            indexed_articles=stats["total_articles"],
            database_ready=stats["total_articles"] > 0,
            version=__version__,
            ollama_model=model_info["chat_model"],
            embedding_model=model_info["embedding_model"],
            last_etl_run=last_etl["timestamp"] if last_etl else None
        )
    
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return HealthResponse(
            status="unhealthy",
            indexed_articles=0,
            database_ready=False,
            version=__version__,
            ollama_model="unavailable",
            embedding_model="unavailable"
        )


# ========================================================================
# AUTHENTICATION ENDPOINTS - User Signup, Login, Profile
# ========================================================================

from app.auth import PasswordHasher, JWTManager, get_current_user as get_current_user_dep, verify_case_ownership
from app.database import User, get_db
from email_validator import validate_email, EmailNotValidError


@app.post(
    "/api/auth/signup",
    response_model=AuthResponse,
    tags=["Authentication"],
    summary="User Signup",
    description="Create a new user account with email and password"
)
@limiter.limit("5/hour")
async def signup(request: Request, signup_data: SignupRequest, db: Session = Depends(get_db)):
    """
    User registration endpoint
    
    - Validates email format and uniqueness
    - Requires minimum 8-character password
    - Hashes password with bcrypt (never stores plaintext)
    - Returns user profile + JWT access token
    - Password hash is NEVER included in response
    """
    try:
        # Validate email format
        try:
            email_info = validate_email(signup_data.email, check_deliverability=False)
            email = email_info.normalized
        except EmailNotValidError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid email format: {str(e)}"
            )
        
        # Check if email already exists
        existing_user = db.query(User).filter(User.email == email).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered"
            )
        
        # Validate password strength
        if len(signup_data.password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 8 characters long"
            )
        
        # Hash password
        password_hash = PasswordHasher.hash_password(signup_data.password)
        
        # Create new user
        new_user = User(
            email=email,
            password_hash=password_hash,
            full_name=signup_data.full_name,
            role="client",  # Default role
            is_active=True
        )
        
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        
        # Generate JWT token
        access_token = JWTManager.create_access_token(
            user_id=new_user.id,
            email=new_user.email,
            role=new_user.role
        )
        
        logger.info(f"New user registered: {email} (ID: {new_user.id})")
        
        # Return user profile (without password_hash) and token
        return AuthResponse(
            user=new_user.to_dict(include_password_hash=False),
            access_token=access_token,
            token_type="bearer",
            expires_in=3600
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Signup error: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user account"
        )


@app.post(
    "/api/auth/login",
    response_model=AuthResponse,
    tags=["Authentication"],
    summary="User Login",
    description="Authenticate with email and password, receive JWT token"
)
@limiter.limit("10/minute")
async def login(request: Request, login_data: LoginRequest, db: Session = Depends(get_db)):
    """
    User login endpoint
    
    - Verifies email and password
    - Returns JWT access token (60 min expiry)
    - Password hash is NEVER included in response
    """
    try:
        # Find user by email
        user = db.query(User).filter(User.email == login_data.email).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Verify password
        if not PasswordHasher.verify_password(login_data.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Check if account is active
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive. Contact support."
            )
        
        # Generate JWT token
        access_token = JWTManager.create_access_token(
            user_id=user.id,
            email=user.email,
            role=user.role
        )
        
        logger.info(f"User logged in: {user.email} (ID: {user.id})")
        
        # Return user profile (without password_hash) and token
        return AuthResponse(
            user=user.to_dict(include_password_hash=False),
            access_token=access_token,
            token_type="bearer",
            expires_in=3600
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed"
        )


@app.get(
    "/api/auth/me",
    tags=["Authentication"],
    summary="Get Current User Profile",
    description="Get the authenticated user's profile information"
)
@limiter.limit("30/minute")
async def get_me(
    request: Request,
    current_user: User = Depends(get_current_user_dep),
    db: Session = Depends(get_db)
):
    """
    Get current user profile (requires authentication)
    
    - Requires valid JWT token in Authorization header
    - Returns user profile (password_hash excluded)
    """
    try:
        return {
            "user": current_user.to_dict(include_password_hash=False)
        }
    except Exception as e:
        logger.error(f"Get profile error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve user profile"
        )


@app.post(
    "/api/chat",
    response_model=ChatResponse,
    tags=["Legal Q&A"],
    summary="Ask Legal Question",
    description=(
        "Submit a legal question and receive a grounded answer with exact article citations. "
        "Uses Ollama LLM with strict grounding. Includes automatic triage to determine if lawyer consultation is needed."
    )
)
@limiter.limit("10/minute")
async def chat(request: Request, chat_request: ChatRequest):
    """
    Main legal Q&A endpoint with Ollama LLM
    
    - Validates and sanitizes input
    - Retrieves relevant Tunisian legal articles
    - Generates grounded answer with strict citations
    - Classifies risk level and determines lawyer need
    - Auto-generates case brief if escalation required
    - Logs access (never logs question content for privacy)
    """
    try:
        # Validate language
        language = validate_language(chat_request.language)
        
        # Sanitize question (prompt injection detection)
        question = validate_question(chat_request.question)
        
        logger.info(f"Chat request from {request.client.host}: lang={language}, len={len(question)}")
        
        # Step 1: RAG - Retrieve and generate answer
        try:
            rag_result = rag_system.answer_question(
                question=question,
                language=language
            )
        except RuntimeError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"LLM service error: {str(e)}"
            )
        
        answer = rag_result["answer"]
        citations = rag_result["citations"]
        
        # Step 2: Triage - Classify risk and determine lawyer need
        try:
            triage_result = triage_classifier.analyze(
                question=question,
                citations=citations
            )
        except RuntimeError as e:
            logger.error(f"Triage failed: {e}")
            # Fallback: recommend lawyer consultation
            triage_result = {
                "risk_level": "medium",
                "needs_lawyer": True,
                "recommended_specialty": None,
                "case_brief": None
            }
        
        # Build response
        response = ChatResponse(
            answer=answer,
            citations=citations,
            risk_level=triage_result["risk_level"],
            needs_lawyer=triage_result["needs_lawyer"],
            recommended_specialty=triage_result["recommended_specialty"],
            case_brief=triage_result["case_brief"],
            disclaimer=settings.legal_disclaimer
        )
        
        # Audit log (never logs question content)
        AuditLogger.log_legal_query(
            client_ip=request.client.host,
            question_length=len(question),
            language=language,
            risk_level=response.risk_level,
            needs_lawyer=response.needs_lawyer,
            citations_count=len(citations)
        )
        
        logger.info(
            f"Chat response: risk={response.risk_level}, "
            f"needs_lawyer={response.needs_lawyer}, "
            f"citations={len(citations)}"
        )
        
        return response
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing question: {str(e)}"
        )


@app.post(
    "/api/analyze-contract",
    response_model=ContractAnalysisResponse,
    tags=["Contract Analysis"],
    summary="Analyze Contract PDF",
    description=(
        "Upload a contract PDF to analyze clauses for legal compliance. "
        "Validates PDF file (magic bytes, size limit). "
        "Flags problematic clauses with severity (green/yellow/red), "
        "cites relevant articles, and suggests revisions."
    )
)
@limiter.limit("5/minute")
async def analyze_contract(
    request: Request,
    file: UploadFile = File(..., description="Contract PDF file to analyze")
):
    """
    Contract analysis endpoint with security validation
    
    - Validates PDF file (magic bytes, 10MB limit, filename sanitization)
    - Extracts text from PDF
    - Splits into clauses
    - Analyzes each clause with Ollama + legal DB
    - Flags abusive or non-compliant clauses
    - Provides revision suggestions
    - Never logs contract content (privacy by design)
    """
    try:
        logger.info(f"Contract analysis from {request.client.host}: {file.filename}")
        
        # Read file content
        file_content = await file.read()
        
        # Validate PDF file (security check)
        PDFValidator.validate_pdf(file_content, file.filename)
        
        # Reset file pointer for analysis
        from io import BytesIO
        pdf_stream = BytesIO(file_content)
        
        # Analyze contract
        try:
            analysis_result = contract_analyzer.analyze_contract(pdf_stream)
        except RuntimeError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Analysis service error: {str(e)}"
            )
        
        # Build response
        response = ContractAnalysisResponse(
            flagged_clauses=analysis_result["flagged_clauses"],
            overall_risk=analysis_result["overall_risk"],
            summary=analysis_result["summary"],
            disclaimer=settings.legal_disclaimer
        )
        
        # Audit log (never logs contract content)
        AuditLogger.log_contract_analysis(
            client_ip=request.client.host,
            filename=file.filename,
            file_size=len(file_content),
            risk_level=response.overall_risk,
            flagged_clauses=len(response.flagged_clauses)
        )
        
        logger.info(
            f"Contract analysis complete: {len(response.flagged_clauses)} issues, "
            f"risk={response.overall_risk}"
        )
        
        return response
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error(f"Contract analysis error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error analyzing contract: {str(e)}"
        )


@app.get(
    "/api/etl/status",
    tags=["Admin"],
    summary="ETL Pipeline Status",
    description="Get status of last ETL run and database statistics (requires API key)"
)
@limiter.limit("20/minute")
async def etl_status(
    request: Request,
    authenticated: bool = Depends(verify_api_key)
):
    """
    ETL status endpoint (admin only)
    
    Returns:
    - Last ETL run timestamp and statistics
    - Article counts by source, language, status
    - Active Ollama model information
    """
    try:
        # Get collection stats
        stats = loader.get_collection_stats()
        
        # Get last ETL run
        last_run = loader.get_last_etl_run()
        
        # Get Ollama info
        ollama = get_ollama_client()
        model_info = ollama.get_model_info()
        
        return {
            "last_etl_run": last_run,
            "database_stats": stats,
            "ollama_models": model_info,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    except Exception as e:
        logger.error(f"ETL status error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving ETL status: {str(e)}"
        )


@app.post(
    "/api/ingest",
    response_model=IngestResponse,
    tags=["Admin"],
    summary="Re-index Legal Database",
    description=(
        "Admin endpoint to re-index legal articles from /data/ directory. "
        "Use after adding new lawyer-verified legal documents. "
        "Requires API key authentication."
    )
)
@limiter.limit("5/hour")
async def ingest_data(
    request: Request,
    reset: bool = False,
    authenticated: bool = Depends(verify_api_key)
):
    """
    Data ingestion endpoint (admin only, requires API key)
    
    - Loads all legal documents from /data/ directory
    - Chunks by article boundaries
    - Indexes in ChromaDB with full metadata
    - Optionally resets existing data
    """
    try:
        logger.info(f"Ingestion request from {request.client.host}: reset={reset}")
        
        # Import here to avoid circular dependency
        from app.etl.extract import LegalDocumentExtractor
        from app.etl.transform import LegalDocumentTransformer
        
        # Get data directory path
        data_dir = Path("./data/raw")
        
        if not data_dir.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Data directory not found: {data_dir}"
            )
        
        # Run ETL pipeline
        start_time = datetime.now()
        
        # Extract
        extractor = LegalDocumentExtractor(raw_data_dir=str(data_dir))
        extracted_docs = extractor.extract_all()
        
        if not extracted_docs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No documents found in data directory"
            )
        
        # Transform
        transformer = LegalDocumentTransformer(processed_data_dir="./data/processed")
        articles = transformer.transform_all(extracted_docs)
        
        if not articles:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No articles extracted from documents"
            )
        
        # Load
        if reset:
            loader.reset_collection()
        
        load_stats = loader.load_articles(articles, force_update=False)
        
        # Save audit log
        source_files = [doc.metadata.get('filename', 'unknown') for doc in extracted_docs]
        loader.save_audit_log(
            {
                "extract": extractor.get_extraction_stats(extracted_docs),
                "transform": transformer.get_transform_stats(articles),
                "load": load_stats
            },
            source_files
        )
        
        duration = (datetime.now() - start_time).total_seconds()
        
        # Audit log
        AuditLogger.log_etl_run(
            operation="ingest_api",
            articles_processed=load_stats["total_processed"],
            new_articles=load_stats["new_articles"],
            updated_articles=load_stats["updated_articles"],
            duration_seconds=duration
        )
        
        response = IngestResponse(
            success=True,
            message=f"Successfully indexed {load_stats['new_articles']} new articles",
            articles_indexed=load_stats["new_articles"] + load_stats["updated_articles"],
            sources_processed=source_files
        )
        
        logger.info(f"Ingestion complete: {response.articles_indexed} articles indexed in {duration:.2f}s")
        
        return response
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error(f"Ingestion error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error during ingestion: {str(e)}"
        )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler for unhandled errors"""
    logger.error(f"Unhandled exception from {request.client.host}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An unexpected error occurred. Please try again later.",
            "type": type(exc).__name__
        }
    )


# ========================================================================
# MATCHMAKING ENDPOINTS - Lawyer Discovery & Case Matching
# ========================================================================

from app.database import init_database, Lawyer, Case
from app.matchmaking import LawyerMatcher
from pydantic import BaseModel, Field

# Initialize database on startup
@app.on_event("startup")
async def init_matchmaking_db():
    """Initialize matchmaking database"""
    logger.info("Initializing matchmaking database...")
    init_database()
    logger.info("✓ Matchmaking database ready")


# Request/Response schemas
class MatchmakingRequest(BaseModel):
    """Request to create a case and match with a lawyer"""
    question: str = Field(..., min_length=10, max_length=2000)
    language: str = Field(default="fr", pattern="^(fr|ar|en)$")
    user_name: Optional[str] = Field(None, max_length=200)
    user_email: Optional[str] = Field(None, max_length=200)
    user_phone: Optional[str] = Field(None, max_length=50)
    city_preference: Optional[str] = Field(None, max_length=100)
    lawyer_id: Optional[int] = None  # Specific lawyer ID (optional)


class LawyerFilterRequest(BaseModel):
    """Request to filter lawyers"""
    specialty: Optional[str] = None
    city: Optional[str] = None
    limit: int = Field(default=20, ge=1, le=100)


@app.get("/api/lawyers", tags=["Matchmaking"])
@limiter.limit("30/minute")
async def get_lawyers(
    request: Request,
    specialty: Optional[str] = None,
    city: Optional[str] = None,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    """
    Get list of verified lawyers with optional filters
    
    **Filters:**
    - `specialty`: Filter by specialty (e.g., "Droit du Travail", "Droit Fiscal")
    - `city`: Filter by city (e.g., "Tunis", "Sousse")
    - `limit`: Maximum number of results (default: 20, max: 100)
    
    **Returns:** List of lawyer profiles with contact info and specialties
    """
    try:
        matcher = LawyerMatcher(db)
        lawyers = matcher.find_lawyers(
            specialty=specialty,
            city=city,
            verified_only=True,
            accepting_only=True,
            limit=min(limit, 100)
        )
        
        return {
            "count": len(lawyers),
            "lawyers": [lawyer.to_dict() for lawyer in lawyers],
            "filters_applied": {
                "specialty": specialty,
                "city": city
            }
        }
    
    except Exception as e:
        logger.error(f"Lawyer search failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search lawyers: {str(e)}"
        )


@app.post("/api/matchmaking/request", tags=["Matchmaking"])
@limiter.limit("10/hour")
async def create_matchmaking_request(
    request: Request,
    match_request: MatchmakingRequest,
    current_user: User = Depends(get_current_user_dep),
    db: Session = Depends(get_db)
):
    """
    Create a case and match with a lawyer
    
    **Process:**
    1. Run AI triage on the question
    2. Create a case linked to the authenticated user with triage results + citations
    3. Find best matching lawyer (or use specified lawyer_id)
    4. Create match request
    5. Return case details with share token and PDF export URL
    
    **Requires:** JWT Bearer authentication
    
    **Returns:** Case details, matched lawyer, share token, and PDF export link
    """
    try:
        # Validate question
        validate_question(match_request.question)
        
        # Run AI analysis
        logger.info(f"Running AI analysis for matchmaking request: {match_request.question[:50]}...")
        
        # Get RAG answer with citations
        rag_result = rag_system.answer_question(
            question=match_request.question,
            language=match_request.language
        )
        
        # Get triage classification
        triage_result = triage_classifier.analyze(
            question=match_request.question,
            citations=rag_result["citations"]
        )
        
        # Convert Citation objects to dicts for JSON serialization
        citations_dict = []
        for citation in rag_result["citations"]:
            if hasattr(citation, "dict"):
                citations_dict.append(citation.dict())
            elif isinstance(citation, dict):
                citations_dict.append(citation)
            else:
                # Fallback: extract attributes manually
                citations_dict.append({
                    "source": getattr(citation, "source", ""),
                    "article_number": getattr(citation, "article_number", ""),
                    "text": getattr(citation, "text", ""),
                    "relevance": getattr(citation, "relevance", "")
                })
        
        # Create case linked to authenticated user
        matcher = LawyerMatcher(db)
        case = matcher.create_case(
            original_question=match_request.question,
            language=match_request.language,
            triage_result=triage_result,
            citations=citations_dict,
            user_id=current_user.id,
            user_name=match_request.user_name or current_user.full_name,
            user_email=match_request.user_email or current_user.email,
            user_phone=match_request.user_phone
        )
        
        # Find lawyer
        if match_request.lawyer_id:
            # Use specified lawyer
            lawyer = db.query(Lawyer).filter(Lawyer.id == match_request.lawyer_id).first()
            if not lawyer:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Lawyer with ID {match_request.lawyer_id} not found"
                )
            
            match = matcher.create_match_request(case, lawyer)
        else:
            # Find best match
            best_matches = matcher.find_best_match(
                case,
                city_preference=match_request.city_preference,
                top_n=1
            )
            
            if not best_matches:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No suitable lawyers found for this case"
                )
            
            best_match = best_matches[0]
            match = matcher.create_match_request(
                case,
                best_match["lawyer"],
                match_reason=best_match["reason"]
            )
        
        # Build response with share token and PDF export URL
        base_url = str(request.base_url).rstrip('/')
        
        response = {
            "case_id": case.id,
            "share_token": case.share_token,
            "case": case.to_dict(include_share_token=True),
            "match": match.to_dict(),
            "ai_analysis": {
                "answer": rag_result["answer"],
                "risk_level": triage_result["risk_level"],
                "needs_lawyer": triage_result["needs_lawyer"],
                "recommended_specialty": triage_result.get("recommended_specialty")
            },
            "share_link": f"{base_url}/api/matchmaking/share/{case.share_token}",
            "pdf_export_url": f"{base_url}/api/matchmaking/cases/{case.id}/export-pdf"
        }
        
        # Audit log
        AuditLogger.log_matchmaking_request(
            request=request,
            case_id=case.id,
            lawyer_id=match.lawyer_id,
            specialty=case.detected_specialty,
            risk_level=case.risk_level
        )
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Matchmaking request failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Matchmaking failed: {str(e)}"
        )


@app.get("/api/matchmaking/cases/{case_id}", tags=["Matchmaking"])
@limiter.limit("60/minute")
async def get_case(
    request: Request,
    case_id: int,
    current_user: User = Depends(get_current_user_dep),
    db: Session = Depends(get_db)
):
    """
    Get case details by ID
    
    **Requires:** JWT Bearer authentication (clients can only access their own cases; lawyers/admins can access any)
    
    **Returns:** Full case details including matches and citations
    """
    try:
        case = db.query(Case).filter(Case.id == case_id).first()
        
        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case #{case_id} not found"
            )
        
        if not verify_case_ownership(case.user_id, current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you do not have permission to view this case"
            )
        
        # Get associated matches
        matches = [match.to_dict() for match in case.match_requests]
        
        response = {
            "case": case.to_dict(include_share_token=True),
            "matches": matches
        }
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get case failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve case: {str(e)}"
        )


@app.get("/api/matchmaking/cases/{case_id}/export-pdf", tags=["Matchmaking"])
@limiter.limit("20/minute")
async def export_case_pdf(
    request: Request,
    case_id: int,
    current_user: User = Depends(get_current_user_dep),
    db: Session = Depends(get_db)
):
    """
    Export case brief as branded PDF
    
    **Requires:** JWT Bearer authentication (clients can only export their own cases; lawyers/admins can export any)
    
    **Returns:** PDF file with 9anounAI branding (Content-Disposition: attachment)
    """
    try:
        from fastapi.responses import StreamingResponse
        from app.brief_export import CaseBriefExporter
        
        # Get case
        case = db.query(Case).filter(Case.id == case_id).first()
        
        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case #{case_id} not found"
            )
        
        if not verify_case_ownership(case.user_id, current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you do not have permission to export this case"
            )
        
        # Generate PDF (exporter only needs case object)
        exporter = CaseBriefExporter()
        pdf_buffer = exporter.generate_pdf(case)
        
        # Reset buffer position
        pdf_buffer.seek(0)
        
        # Generate safe filename
        from app.security import sanitize_filename
        safe_filename = sanitize_filename(f"case_{case_id}_{datetime.now().strftime('%Y%m%d')}.pdf")
        
        logger.info(f"PDF export for case #{case_id}: {safe_filename}")
        
        # Return streaming response
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={safe_filename}"
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF export failed for case #{case_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate PDF: {str(e)}"
        )


@app.get("/api/matchmaking/share/{share_token}", tags=["Matchmaking"])
@limiter.limit("60/minute")
async def get_case_by_share_token(
    request: Request,
    share_token: str,
    db: Session = Depends(get_db)
):
    """
    Get case details by share token (public, no auth required)
    
    **Public endpoint** - No API key required
    
    **Purpose:** Share case details with clients via secure link
    
    **Returns:** Read-only case details (redacted sensitive info)
    """
    try:
        # Validate token format (UUID4)
        import uuid
        try:
            uuid.UUID(share_token, version=4)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid share token format"
            )
        
        # Get case
        matcher = LawyerMatcher(db)
        case = matcher.get_case_by_share_token(share_token)
        
        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Case not found or share link expired"
            )
        
        # Get matched lawyer (redact contact info for privacy)
        matched_lawyer = None
        match_info = None
        if case.match_requests:
            match = case.match_requests[0]
            matched_lawyer = {
                "full_name": match.lawyer.full_name,
                "specialties": match.lawyer.get_specialties(),
                "city": match.lawyer.city,
                "is_verified": match.lawyer.verified,
                "bar_number": match.lawyer.bar_number if match.lawyer.verified else None
            }
            match_info = {
                "status": match.status,
                "created_at": match.created_at.isoformat() if match.created_at else None
            }
        
        # Build read-only response (redact user contact info)
        response = {
            "case": {
                "id": case.id,
                "created_at": case.created_at.isoformat() if case.created_at else None,
                "risk_level": case.risk_level,
                "detected_specialty": case.detected_specialty,
                "ai_summary": case.ai_summary,
                "cited_articles": json.loads(case.cited_articles) if case.cited_articles else [],
                "status": case.status
            },
            "matched_lawyer": matched_lawyer,
            "match": match_info,
            "disclaimer": settings.legal_disclaimer,
            "note": "This is a read-only view. Contact information is redacted for privacy."
        }
        
        logger.info(f"Share link accessed: case #{case.id} via token {share_token[:8]}...")
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Share link access failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve case: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level=settings.log_level.lower()
    )
