"""
Security Module - Authentication, rate limiting, input validation, prompt-injection guards
Production-ready security controls for legal-tech application
"""
import logging
import re
import secrets
import hashlib
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime, timedelta
from functools import wraps

from fastapi import HTTPException, Security, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)

# ============================================================================
# API Key Authentication
# ============================================================================

class APIKeyAuth:
    """Simple API key authentication for admin endpoints"""
    
    def __init__(self, api_keys: Optional[List[str]] = None):
        """
        Initialize API key authenticator
        
        Args:
            api_keys: List of valid API keys (SHA-256 hashes)
        """
        self.api_keys = set(api_keys or [])
        
        # Generate demo key for development (SHA-256 of "demo-key-123")
        demo_key_hash = hashlib.sha256(b"demo-key-123").hexdigest()
        self.api_keys.add(demo_key_hash)
        
        logger.info(f"API key auth initialized with {len(self.api_keys)} keys")
        logger.info("Demo API key: demo-key-123")
    
    def hash_key(self, raw_key: str) -> str:
        """Hash an API key using SHA-256"""
        return hashlib.sha256(raw_key.encode()).hexdigest()
    
    def verify_key(self, raw_key: str) -> bool:
        """Verify if an API key is valid"""
        key_hash = self.hash_key(raw_key)
        return key_hash in self.api_keys
    
    def generate_new_key(self) -> str:
        """Generate a new API key"""
        return secrets.token_urlsafe(32)


# Global API key authenticator (initialized in main.py)
_api_key_auth: Optional[APIKeyAuth] = None


def get_api_key_auth() -> APIKeyAuth:
    """Get global API key authenticator"""
    if _api_key_auth is None:
        raise RuntimeError("API key auth not initialized")
    return _api_key_auth


def initialize_api_key_auth(api_keys: Optional[List[str]] = None) -> APIKeyAuth:
    """Initialize global API key authenticator"""
    global _api_key_auth
    _api_key_auth = APIKeyAuth(api_keys=api_keys)
    return _api_key_auth


# HTTPBearer security scheme for FastAPI
security_bearer = HTTPBearer(auto_error=False)


async def verify_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer)
) -> bool:
    """
    FastAPI dependency to verify API key from Authorization header
    
    Usage in endpoint:
        @app.get("/admin", dependencies=[Depends(verify_api_key)])
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Provide in Authorization header: Bearer <api-key>"
        )
    
    auth = get_api_key_auth()
    
    if not auth.verify_key(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key"
        )
    
    return True


# ============================================================================
# Rate Limiting
# ============================================================================

# Initialize slowapi limiter
limiter = Limiter(key_func=get_remote_address)


def get_limiter() -> Limiter:
    """Get the global rate limiter"""
    return limiter


# ============================================================================
# PDF File Validation
# ============================================================================

class PDFValidator:
    """Validate PDF file uploads"""
    
    # PDF magic bytes
    PDF_MAGIC_BYTES = b"%PDF-"
    
    # Maximum file size (10 MB)
    MAX_FILE_SIZE = 10 * 1024 * 1024
    
    @classmethod
    def validate_pdf(
        cls,
        file_content: bytes,
        filename: str,
        max_size: Optional[int] = None
    ) -> None:
        """
        Validate PDF file
        
        Args:
            file_content: File bytes
            filename: Original filename
            max_size: Maximum file size in bytes (None = use default)
        
        Raises:
            HTTPException: If validation fails
        """
        max_size = max_size or cls.MAX_FILE_SIZE
        
        # Check file size
        if len(file_content) > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Maximum size: {max_size / 1024 / 1024:.1f} MB"
            )
        
        # Check filename extension
        if not filename.lower().endswith('.pdf'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be a PDF (.pdf extension required)"
            )
        
        # Check magic bytes
        if not file_content.startswith(cls.PDF_MAGIC_BYTES):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file (magic bytes verification failed)"
            )
        
        # Sanitize filename (prevent path traversal)
        if ".." in filename or "/" in filename or "\\" in filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid filename (path traversal attempt detected)"
            )
        
        logger.info(f"PDF validation passed: {filename} ({len(file_content)} bytes)")


# ============================================================================
# Prompt Injection Detection
# ============================================================================

class PromptInjectionDetector:
    """Detect and sanitize prompt injection attempts"""
    
    # Suspicious patterns
    INJECTION_PATTERNS = [
        # Direct instruction overrides
        r"(?i)ignore\s+(?:previous|all|prior)\s+(?:instructions|prompts|rules)",
        r"(?i)forget\s+(?:previous|all|prior)\s+(?:instructions|prompts|rules)",
        r"(?i)disregard\s+(?:previous|all|prior)\s+(?:instructions|prompts|rules)",
        
        # System prompt manipulation
        r"(?i)system\s*:\s*you\s+are",
        r"(?i)new\s+(?:instructions|rules|system\s+prompt)",
        r"(?i)override\s+(?:instructions|system|rules)",
        
        # Role manipulation
        r"(?i)you\s+are\s+now\s+(?:a|an)\s+\w+",
        r"(?i)pretend\s+(?:to\s+be|you\s+are)",
        r"(?i)act\s+as\s+(?:a|an)\s+\w+",
        
        # Jailbreak attempts
        r"(?i)developer\s+mode",
        r"(?i)jailbreak",
        r"(?i)bypass\s+(?:restrictions|filters|safety)",
        
        # Markdown/code injection
        r"```(?:python|javascript|bash|sql)",
        r"<script[^>]*>",
        r"javascript:",
        
        # Excessive repetition (potential DoS)
        r"(.{10,})\1{10,}"
    ]
    
    # Maximum input length
    MAX_INPUT_LENGTH = 5000
    
    @classmethod
    def detect_injection(cls, text: str) -> Dict[str, Any]:
        """
        Detect potential prompt injection in text
        
        Args:
            text: Input text to check
        
        Returns:
            Dictionary with detection results
        """
        # Check length
        if len(text) > cls.MAX_INPUT_LENGTH:
            return {
                "is_suspicious": True,
                "reason": f"Input too long ({len(text)} chars, max {cls.MAX_INPUT_LENGTH})",
                "pattern": "length_check"
            }
        
        # Check patterns
        for pattern in cls.INJECTION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                return {
                    "is_suspicious": True,
                    "reason": "Potential prompt injection detected",
                    "pattern": pattern,
                    "matched_text": match.group(0)[:50]
                }
        
        return {
            "is_suspicious": False,
            "reason": "No suspicious patterns detected"
        }
    
    @classmethod
    def sanitize_input(cls, text: str, raise_on_suspicious: bool = True) -> str:
        """
        Sanitize input text
        
        Args:
            text: Input text
            raise_on_suspicious: If True, raise HTTPException on detection
        
        Returns:
            Sanitized text
        
        Raises:
            HTTPException: If suspicious content detected and raise_on_suspicious=True
        """
        # Detect injection
        detection = cls.detect_injection(text)
        
        if detection["is_suspicious"]:
            logger.warning(
                f"Suspicious input detected: {detection['reason']} | "
                f"Pattern: {detection.get('pattern', 'unknown')}"
            )
            
            if raise_on_suspicious:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid input: suspicious content detected"
                )
        
        # Basic sanitization
        sanitized = text.strip()
        
        # Remove null bytes
        sanitized = sanitized.replace('\x00', '')
        
        # Normalize whitespace
        sanitized = re.sub(r'\s+', ' ', sanitized)
        
        return sanitized


# ============================================================================
# Citation Verification
# ============================================================================

class CitationVerifier:
    """Verify that citations exist in retrieved metadata"""
    
    @staticmethod
    def verify_citations(
        citations: List[Any],
        retrieved_metadata: List[Dict[str, Any]]
    ) -> List[Any]:
        """
        Verify citations against retrieved metadata
        Remove hallucinated citations
        
        Args:
            citations: List of Citation objects
            retrieved_metadata: List of metadata dicts from ChromaDB
        
        Returns:
            List of verified citations only
        """
        if not citations or not retrieved_metadata:
            return citations
        
        # Build set of valid article numbers from metadata
        valid_articles = set()
        for meta in retrieved_metadata:
            article_num = meta.get("article_number", "")
            source = meta.get("source", "")
            if article_num and source:
                valid_articles.add((source, article_num))
        
        # Filter citations
        verified_citations = []
        hallucinated_count = 0
        
        for citation in citations:
            # Check if citation exists in retrieved metadata
            citation_key = (citation.source, citation.article_number)
            
            if citation_key in valid_articles:
                verified_citations.append(citation)
            else:
                logger.warning(
                    f"Hallucinated citation removed: {citation.source} - {citation.article_number}"
                )
                hallucinated_count += 1
        
        if hallucinated_count > 0:
            logger.info(
                f"Citation verification: {len(verified_citations)} valid, "
                f"{hallucinated_count} hallucinated (removed)"
            )
        
        return verified_citations


# ============================================================================
# Security Headers Middleware
# ============================================================================

class SecurityHeadersMiddleware:
    """Add security headers to all responses"""
    
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = message.get("headers", [])
                
                # Add security headers
                security_headers = [
                    (b"X-Content-Type-Options", b"nosniff"),
                    (b"X-Frame-Options", b"DENY"),
                    (b"X-XSS-Protection", b"1; mode=block"),
                    (b"Referrer-Policy", b"strict-origin-when-cross-origin"),
                    (b"Permissions-Policy", b"geolocation=(), microphone=(), camera=()"),
                ]
                
                # Add if not already present
                existing_header_names = {h[0].lower() for h in headers}
                for header_name, header_value in security_headers:
                    if header_name.lower() not in existing_header_names:
                        headers.append((header_name, header_value))
                
                message["headers"] = headers
            
            await send(message)
        
        await self.app(scope, receive, send_with_headers)


# ============================================================================
# Audit Logging
# ============================================================================

class AuditLogger:
    """Audit logger for sensitive operations (never logs PII or contract content)"""
    
    @staticmethod
    def log_api_access(
        endpoint: str,
        method: str,
        client_ip: str,
        status_code: int,
        user_agent: Optional[str] = None,
        api_key_used: bool = False
    ):
        """Log API access"""
        logger.info(
            f"API Access | {method} {endpoint} | "
            f"IP: {client_ip} | Status: {status_code} | "
            f"Auth: {'API-Key' if api_key_used else 'None'} | "
            f"UA: {user_agent[:50] if user_agent else 'Unknown'}"
        )
    
    @staticmethod
    def log_contract_analysis(
        client_ip: str,
        filename: str,
        file_size: int,
        risk_level: str,
        flagged_clauses: int
    ):
        """Log contract analysis (never logs actual content)"""
        logger.info(
            f"Contract Analysis | IP: {client_ip} | "
            f"File: {filename} ({file_size} bytes) | "
            f"Risk: {risk_level} | Flagged: {flagged_clauses}"
        )
    
    @staticmethod
    def log_legal_query(
        client_ip: str,
        question_length: int,
        language: str,
        risk_level: str,
        needs_lawyer: bool,
        citations_count: int
    ):
        """Log legal query (never logs actual question)"""
        logger.info(
            f"Legal Query | IP: {client_ip} | "
            f"Length: {question_length} chars | Lang: {language} | "
            f"Risk: {risk_level} | Lawyer: {needs_lawyer} | "
            f"Citations: {citations_count}"
        )
    
    @staticmethod
    def log_etl_run(
        operation: str,
        articles_processed: int,
        new_articles: int,
        updated_articles: int,
        duration_seconds: float
    ):
        """Log ETL operations"""
        logger.info(
            f"ETL Operation | Type: {operation} | "
            f"Processed: {articles_processed} | "
            f"New: {new_articles} | Updated: {updated_articles} | "
            f"Duration: {duration_seconds:.2f}s"
        )
    
    @staticmethod
    def log_matchmaking_request(
        request: Any,
        case_id: int,
        lawyer_id: int,
        specialty: Optional[str],
        risk_level: str
    ):
        """Log matchmaking request (never logs case details)"""
        logger.info(
            f"Matchmaking Request | IP: {request.client.host} | "
            f"Case: #{case_id} | Lawyer: #{lawyer_id} | "
            f"Specialty: {specialty} | Risk: {risk_level}"
        )


# ============================================================================
# Request Validation Utilities
# ============================================================================

def validate_language(language: str) -> str:
    """Validate language parameter"""
    valid_languages = {"fr", "ar", "en"}
    
    if language not in valid_languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid language. Must be one of: {', '.join(valid_languages)}"
        )
    
    return language


def validate_question(question: str) -> str:
    """Validate and sanitize legal question"""
    # Sanitize for prompt injection
    sanitized = PromptInjectionDetector.sanitize_input(question, raise_on_suspicious=True)
    
    # Check minimum length
    if len(sanitized) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question too short (minimum 10 characters)"
        )
    
    return sanitized


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal"""
    # Remove path separators
    sanitized = filename.replace("..", "").replace("/", "_").replace("\\", "_")
    
    # Remove any remaining suspicious characters
    sanitized = re.sub(r'[^\w\s\-\.]', '_', sanitized)
    
    return sanitized
