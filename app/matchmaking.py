"""
Lawyer Matchmaking Logic for QanounAI
Finds lawyers, creates cases, generates matches
"""
import json
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app.database import Lawyer, Case, MatchRequest

logger = logging.getLogger(__name__)


class LawyerMatcher:
    """Match legal cases with appropriate lawyers"""
    
    def __init__(self, db: Session):
        """
        Initialize matcher
        
        Args:
            db: SQLAlchemy database session
        """
        self.db = db
    
    def find_lawyers(
        self,
        specialty: Optional[str] = None,
        city: Optional[str] = None,
        verified_only: bool = True,
        accepting_only: bool = True,
        limit: int = 20
    ) -> List[Lawyer]:
        """
        Find lawyers matching filters
        
        Args:
            specialty: Filter by specialty (partial match in comma-separated list)
            city: Filter by city (exact match)
            verified_only: Only return verified lawyers
            accepting_only: Only return lawyers accepting cases
            limit: Maximum number of results
        
        Returns:
            List of Lawyer objects
        """
        query = self.db.query(Lawyer)
        
        # Apply filters
        if verified_only:
            query = query.filter(Lawyer.verified == True)
        
        if accepting_only:
            query = query.filter(Lawyer.accepting_cases == True)
        
        if city:
            query = query.filter(Lawyer.city == city)
        
        if specialty:
            # Match specialty in comma-separated list (case-insensitive)
            query = query.filter(Lawyer.specialties.ilike(f"%{specialty}%"))
        
        # Order by experience (most experienced first)
        query = query.order_by(Lawyer.years_experience.desc())
        
        lawyers = query.limit(limit).all()
        
        logger.info(f"Found {len(lawyers)} lawyers (specialty={specialty}, city={city})")
        return lawyers
    
    def create_case(
        self,
        original_question: str,
        language: str,
        triage_result: Dict[str, Any],
        citations: List[Dict[str, Any]],
        user_id: Optional[int] = None,
        user_name: Optional[str] = None,
        user_email: Optional[str] = None,
        user_phone: Optional[str] = None
    ) -> Case:
        """
        Create a new case from AI triage results
        
        Args:
            original_question: User's original legal question
            language: Question language (fr, ar, en)
            triage_result: AI triage output (risk_level, needs_lawyer, etc.)
            citations: List of cited articles from RAG
            user_id: Optional authenticated user ID (for ownership enforcement)
            user_name: Optional user name
            user_email: Optional user email
            user_phone: Optional user phone
        
        Returns:
            Created Case object
        """
        # Build AI summary from triage
        ai_summary = self._build_ai_summary(triage_result)
        
        # Create case
        case = Case(
            user_id=user_id,
            user_name=user_name,
            user_email=user_email,
            user_phone=user_phone,
            original_question=original_question,
            language=language,
            detected_specialty=triage_result.get("recommended_specialty"),
            risk_level=triage_result.get("risk_level", "medium"),
            needs_lawyer=triage_result.get("needs_lawyer", False),
            ai_summary=ai_summary,
            cited_articles=json.dumps(citations, ensure_ascii=False),
            status="open"
        )
        
        self.db.add(case)
        self.db.commit()
        self.db.refresh(case)
        
        logger.info(f"Created case #{case.id} - {case.detected_specialty} - Risk: {case.risk_level}")
        return case
    
    def create_match_request(
        self,
        case: Case,
        lawyer: Lawyer,
        match_reason: Optional[str] = None
    ) -> MatchRequest:
        """
        Create a match request linking a case to a lawyer
        
        Args:
            case: Case object
            lawyer: Lawyer object
            match_reason: Explanation of why this lawyer was matched
        
        Returns:
            Created MatchRequest object
        """
        # Calculate match score based on specialty alignment
        match_score = self._calculate_match_score(case, lawyer)
        
        # Build match reason if not provided
        if not match_reason:
            match_reason = self._build_match_reason(case, lawyer, match_score)
        
        match_request = MatchRequest(
            case_id=case.id,
            lawyer_id=lawyer.id,
            match_score=match_score,
            match_reason=match_reason,
            status="pending"
        )
        
        self.db.add(match_request)
        
        # Update case status
        case.status = "matched"
        
        self.db.commit()
        self.db.refresh(match_request)
        
        logger.info(f"Created match: Case#{case.id} -> Lawyer#{lawyer.id} (score={match_score:.2f})")
        return match_request
    
    def find_best_match(
        self,
        case: Case,
        city_preference: Optional[str] = None,
        top_n: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Find best lawyer matches for a case
        
        Args:
            case: Case object to match
            city_preference: Preferred city (optional)
            top_n: Number of top matches to return
        
        Returns:
            List of lawyer match dictionaries with scores
        """
        # Find lawyers with matching specialty
        lawyers = self.find_lawyers(
            specialty=case.detected_specialty,
            city=city_preference,
            verified_only=True,
            accepting_only=True,
            limit=20
        )
        
        # If no matches with city preference, search nationally
        if not lawyers and city_preference:
            logger.info(f"No lawyers in {city_preference}, searching nationally")
            lawyers = self.find_lawyers(
                specialty=case.detected_specialty,
                verified_only=True,
                accepting_only=True,
                limit=20
            )
        
        # Score and rank lawyers
        matches = []
        for lawyer in lawyers:
            score = self._calculate_match_score(case, lawyer)
            reason = self._build_match_reason(case, lawyer, score)
            
            matches.append({
                "lawyer": lawyer,
                "score": score,
                "reason": reason
            })
        
        # Sort by score (descending)
        matches.sort(key=lambda x: x["score"], reverse=True)
        
        return matches[:top_n]
    
    def get_case_by_share_token(self, share_token: str) -> Optional[Case]:
        """
        Get case by share token
        
        Args:
            share_token: UUID share token
        
        Returns:
            Case object or None
        """
        case = self.db.query(Case).filter(Case.share_token == share_token).first()
        return case
    
    def _calculate_match_score(self, case: Case, lawyer: Lawyer) -> float:
        """
        Calculate match score between case and lawyer
        
        Returns score between 0.0 and 1.0
        """
        score = 0.5  # Base score
        
        # Specialty match (most important)
        if case.detected_specialty:
            lawyer_specs = [s.strip().lower() for s in lawyer.specialties.split(',')]
            case_spec_lower = case.detected_specialty.lower()
            
            if any(case_spec_lower in spec for spec in lawyer_specs):
                score += 0.4  # Strong match
            elif any(case_spec_lower.split()[0] in spec for spec in lawyer_specs):
                score += 0.2  # Partial match (e.g., "Droit" matches)
        
        # Experience bonus
        if lawyer.years_experience:
            # Cap at 20 years, give up to 0.1 bonus
            exp_bonus = min(lawyer.years_experience / 20, 1.0) * 0.1
            score += exp_bonus
        
        return min(score, 1.0)
    
    def _build_match_reason(self, case: Case, lawyer: Lawyer, score: float) -> str:
        """Build human-readable match reason"""
        reasons = []
        
        if case.detected_specialty and case.detected_specialty.lower() in lawyer.specialties.lower():
            reasons.append(f"Spécialité: {case.detected_specialty}")
        
        if lawyer.years_experience:
            reasons.append(f"{lawyer.years_experience} ans d'expérience")
        
        if lawyer.city:
            reasons.append(f"Basé à {lawyer.city}")
        
        if not reasons:
            reasons.append("Avocat qualifié")
        
        return " • ".join(reasons)
    
    def _build_ai_summary(self, triage_result: Dict[str, Any]) -> str:
        """Build AI summary from triage result"""
        parts = []
        
        risk = triage_result.get("risk_level", "medium")
        parts.append(f"Niveau de risque: {risk}")
        
        if triage_result.get("recommended_specialty"):
            parts.append(f"Spécialité recommandée: {triage_result['recommended_specialty']}")
        
        # Handle case_brief (can be dict or CaseBrief object)
        case_brief = triage_result.get("case_brief")
        if case_brief:
            # If it's a Pydantic model, convert to dict
            if hasattr(case_brief, "dict"):
                case_brief = case_brief.dict()
            
            # Extract summary points
            if isinstance(case_brief, dict) and case_brief.get("summary_points"):
                points = case_brief["summary_points"]
                if points:
                    parts.append("Points clés:")
                    for point in points[:3]:  # First 3 points
                        parts.append(f"• {point}")
        
        return "\n".join(parts)
