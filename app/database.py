"""
Database Models for QanounAI Lawyer Matchmaking
SQLAlchemy models for lawyers, cases, match requests, and users (authentication)
"""
from sqlalchemy import create_engine, Column, Integer, String, Text, Float, DateTime, ForeignKey, Boolean, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime, timezone
import uuid
from pathlib import Path
from app.config import settings
from sqlalchemy import URL

Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    """User accounts for authentication and authorization"""
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Authentication
    email = Column(String(200), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    
    # Profile
    full_name = Column(String(200), nullable=False)
    
    # Authorization
    role = Column(String(50), default="client")  # client, lawyer, admin
    is_active = Column(Boolean, default=True)
    lawyer_profile_id = Column(Integer, ForeignKey("lawyers.id"), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    cases = relationship("Case", back_populates="user")
    
    def __repr__(self):
        return f"<User #{self.id} - {self.email}>"
    
    def to_dict(self, include_password_hash=False):
        """Convert to dictionary (NEVER include password_hash by default)"""
        result = {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }
        
        # NEVER expose password_hash unless explicitly requested (for internal use only)
        if include_password_hash:
            result["password_hash"] = self.password_hash
        
        return result


class Lawyer(Base):
    """Verified lawyer profile"""
    __tablename__ = 'lawyers'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(200), nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    phone = Column(String(50))
    
    # Specialties (comma-separated for simplicity)
    specialties = Column(Text, nullable=False)  # e.g., "Droit du Travail,Droit Fiscal"
    
    # Location
    city = Column(String(100), nullable=False)
    address = Column(Text)
    
    # Professional info
    bar_number = Column(String(100), unique=True, nullable=False)  # Ordre des Avocats number
    years_experience = Column(Integer)
    hourly_rate_tnd = Column(Float)  # Hourly rate in Tunisian Dinars
    
    # Verification
    verified = Column(Boolean, default=False, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)  # Mark demo profiles
    
    # Availability
    accepting_cases = Column(Boolean, default=True, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    match_requests = relationship("MatchRequest", back_populates="lawyer")
    
    def __repr__(self):
        return f"<Lawyer {self.full_name} - {self.city}>"
    
    def get_specialties(self):
        """Return specialties as a cleaned list"""
        return [s.strip() for s in self.specialties.split(',') if s.strip()] if self.specialties else []

    def to_dict(self):
        """Convert to dictionary for API responses"""
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "specialties": self.get_specialties(),
            "city": self.city,
            "address": self.address,
            "bar_number": self.bar_number,
            "years_experience": self.years_experience,
            "hourly_rate_tnd": self.hourly_rate_tnd,
            "verified": self.verified,
            "is_demo": self.is_demo,
            "accepting_cases": self.accepting_cases,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }


class Case(Base):
    """Legal case/consultation request"""
    __tablename__ = 'cases'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    share_token = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    
    # Link to authenticated user (nullable for backwards compatibility with demo data)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=True, index=True)
    
    # User info (optional - can be anonymous or for non-authenticated requests)
    user_name = Column(String(200))
    user_email = Column(String(200))
    user_phone = Column(String(50))
    
    # Case details
    original_question = Column(Text, nullable=False)
    language = Column(String(10), default="fr")
    
    # AI triage results
    detected_specialty = Column(String(100))
    risk_level = Column(String(20))  # low, medium, high
    needs_lawyer = Column(Boolean, default=False)
    ai_summary = Column(Text)  # Triage summary from AI
    
    # Legal citations (stored as JSON text)
    cited_articles = Column(Text)  # JSON array of citation objects
    
    # Status
    status = Column(String(50), default="open")  # open, matched, closed
    
    reviewed_draft = Column(Text)
    ai_answer = Column(Text)
    request_key = Column(String(80))
    request_digest = Column(String(64))

    # Timestamps
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    match_requests = relationship("MatchRequest", back_populates="case")
    user = relationship("User", back_populates="cases")
    
    def __repr__(self):
        return f"<Case #{self.id} - {self.detected_specialty}>"
    
    def to_dict(self, include_share_token=False):
        """Convert to dictionary for API responses"""
        import json
        
        result = {
            "id": self.id,
            "user_name": self.user_name,
            "user_email": self.user_email,
            "user_phone": self.user_phone,
            "original_question": self.original_question,
            "language": self.language,
            "detected_specialty": self.detected_specialty,
            "risk_level": self.risk_level,
            "needs_lawyer": self.needs_lawyer,
            "ai_summary": self.ai_summary,
            "reviewed_draft": json.loads(self.reviewed_draft) if self.reviewed_draft else None,
            "cited_articles": json.loads(self.cited_articles) if self.cited_articles else [],
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
        
        if include_share_token:
            result["share_token"] = self.share_token
        
        return result


class MatchRequest(Base):
    """Match between a case and a lawyer"""
    __tablename__ = 'match_requests'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Foreign keys
    case_id = Column(Integer, ForeignKey('cases.id'), nullable=False)
    lawyer_id = Column(Integer, ForeignKey('lawyers.id'), nullable=False)
    
    # Match details
    match_score = Column(Float)  # Similarity score (0-1)
    match_reason = Column(Text)  # Why this lawyer was matched
    
    # Status
    status = Column(String(50), default="pending")  # pending, accepted, declined, completed
    lawyer_notes = Column(Text)  # Lawyer's internal notes
    
    # Timestamps
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    case = relationship("Case", back_populates="match_requests")
    lawyer = relationship("Lawyer", back_populates="match_requests")
    
    def __repr__(self):
        return f"<MatchRequest Case#{self.case_id} -> Lawyer#{self.lawyer_id}>"
    
    def to_dict(self):
        """Convert to dictionary for API responses"""
        return {
            "id": self.id,
            "case_id": self.case_id,
            "lawyer_id": self.lawyer_id,
            "lawyer": self.lawyer.to_dict() if self.lawyer else None,
            "match_score": self.match_score,
            "match_reason": self.match_reason,
            "status": self.status,
            "lawyer_notes": self.lawyer_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }


# Database initialization
def get_engine(db_path=None):
    path = Path(db_path or settings.sqlite_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(URL.create("sqlite", database=str(path)), echo=False, hide_parameters=True)


def init_database(db_path=None):
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    additions = {
        "users": {"lawyer_profile_id": "INTEGER REFERENCES lawyers(id)"},
        "cases": {"user_id": "INTEGER REFERENCES users(id)", "reviewed_draft": "TEXT",
                  "ai_answer": "TEXT", "request_key": "VARCHAR(80)", "request_digest": "VARCHAR(64)"},
    }
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, columns in additions.items():
            existing = {col["name"] for col in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_cases_user_id ON cases (user_id)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_cases_request ON cases (user_id, request_key)"))
    return engine


def get_session(engine=None):
    """Get database session"""
    if engine is None:
        engine = get_engine()
    Session = sessionmaker(bind=engine)
    return Session()


# Convenience function for FastAPI dependency injection
def get_db():
    """FastAPI dependency for database sessions"""
    db = get_session()
    try:
        yield db
    finally:
        db.close()
