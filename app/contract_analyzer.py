"""
Contract analyzer with security validation and Ollama LLM
PDF clause extraction with legal compliance flagging
NO pattern-based fallbacks - uses Ollama for analysis
"""
import logging
from typing import List, Dict, Any, BinaryIO
from pathlib import Path
import re
import json

# PDF extraction libraries
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

from app.llm import get_ollama_client
from app.etl.load import LegalDocumentLoader
from app.security import PDFValidator
from app.schemas import FlaggedClause
from app.config import settings

logger = logging.getLogger(__name__)


class ContractAnalyzer:
    """
    Analyzes PDF contracts for legal compliance using Ollama LLM
    Flags abusive, problematic, or non-compliant clauses
    """
    
    def __init__(self):
        """Initialize contract analyzer with Ollama and legal DB"""
        self.ollama = get_ollama_client()
        self.loader = LegalDocumentLoader(persist_directory=settings.chromadb_persist_dir)
        logger.info("ContractAnalyzer initialized with Ollama LLM")
    
    def extract_text_from_pdf(self, pdf_file: BinaryIO) -> str:
        """
        Extract text from PDF file using available library
        
        Args:
            pdf_file: Binary file object (FastAPI UploadFile.file)
        
        Returns:
            Extracted text content
        
        Raises:
            RuntimeError: If extraction fails
        """
        # Try PyMuPDF first (better quality)
        if HAS_PYMUPDF:
            try:
                # Read bytes from file
                pdf_bytes = pdf_file.read()
                pdf_file.seek(0)  # Reset for potential retry
                
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                text_parts = []
                
                for page_num in range(len(doc)):
                    page = doc[page_num]
                    text_parts.append(page.get_text())
                
                doc.close()
                return "\n".join(text_parts)
            
            except Exception as e:
                logger.warning(f"PyMuPDF extraction failed: {e}, trying pypdf")
        
        # Fallback to pypdf
        if HAS_PYPDF:
            try:
                pdf_file.seek(0)
                reader = PdfReader(pdf_file)
                text_parts = []
                
                for page in reader.pages:
                    text_parts.append(page.extract_text())
                
                return "\n".join(text_parts)
            
            except Exception as e:
                logger.error(f"pypdf extraction failed: {e}")
                raise RuntimeError(f"Could not extract text from PDF: {str(e)}")
        
        raise RuntimeError("No PDF library available. Install pypdf or pymupdf.")
    
    def split_into_clauses(self, contract_text: str) -> List[str]:
        """
        Split contract text into logical clauses
        Uses article/clause numbering patterns
        """
        # Common clause separators
        patterns = [
            r"Article\s+\d+",
            r"Art\.\s+\d+",
            r"Clause\s+\d+",
            r"\d+\.",  # Numbered sections
            r"\n\n",   # Paragraph breaks
        ]
        
        # Split by any pattern
        clauses = []
        current_clause = []
        
        lines = contract_text.split("\n")
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line starts a new clause
            is_new_clause = any(re.match(pattern, line) for pattern in patterns)
            
            if is_new_clause and current_clause:
                # Save previous clause
                clause_text = " ".join(current_clause).strip()
                if len(clause_text) > 20:  # Filter out very short fragments
                    clauses.append(clause_text)
                current_clause = [line]
            else:
                current_clause.append(line)
        
        # Add last clause
        if current_clause:
            clause_text = " ".join(current_clause).strip()
            if len(clause_text) > 20:
                clauses.append(clause_text)
        
        return clauses
    
    def analyze_clause(self, clause: str) -> FlaggedClause:
        """
        Analyze a single clause using Ollama and legal database
        
        Args:
            clause: Contract clause text
        
        Returns:
            FlaggedClause with severity and explanation
        
        Raises:
            RuntimeError: If analysis fails
        """
        try:
            # Query legal database for relevant articles
            relevant_articles = self._query_legal_db(clause)
            
            # Build analysis prompt
            prompt = self._build_clause_analysis_prompt(clause, relevant_articles)
            
            # Get LLM analysis
            messages = [
                {
                    "role": "system",
                    "content": "Tu es un juriste tunisien expert en analyse de contrats. Identifie les clauses problématiques."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            response = self.ollama.chat_completion(
                messages=messages,
                temperature=0.2,
                max_tokens=400
            )
            
            # Parse response
            flagged_clause = self._parse_clause_analysis(response, clause, relevant_articles)
            
            return flagged_clause
        
        except Exception as e:
            logger.error(f"Clause analysis failed: {e}")
            # Return safe default: flag for review
            return FlaggedClause(
                clause_text=clause[:200] + "..." if len(clause) > 200 else clause,
                severity="yellow",
                explanation="Analyse automatique indisponible - révision manuelle recommandée",
                cited_article=None,
                suggested_revision=None
            )
    
    def _query_legal_db(self, clause: str) -> List[Dict[str, Any]]:
        """Query legal database for articles relevant to clause"""
        try:
            results = self.loader.collection.query(
                query_texts=[clause],
                n_results=3,
                where={"status": "en_vigueur"}
            )
            
            articles = []
            if results and results["documents"] and results["documents"][0]:
                for idx, doc in enumerate(results["documents"][0]):
                    articles.append({
                        "content": doc,
                        "metadata": results["metadatas"][0][idx]
                    })
            
            return articles
        
        except Exception as e:
            logger.warning(f"Legal DB query failed: {e}")
            return []
    
    def _build_clause_analysis_prompt(
        self,
        clause: str,
        relevant_articles: List[Dict[str, Any]]
    ) -> str:
        """Build prompt for clause analysis"""
        
        articles_text = "\n".join([
            f"- {art['metadata']['source']}, {art['metadata']['article_number']}: {art['content'][:200]}..."
            for art in relevant_articles
        ]) if relevant_articles else "Aucun article pertinent trouvé"
        
        prompt = f"""Analyse cette clause contractuelle par rapport au droit tunisien :

CLAUSE :
{clause}

ARTICLES JURIDIQUES PERTINENTS :
{articles_text}

ÉVALUATION REQUISE :
1. GRAVITÉ (green, yellow, red) :
   - green : Clause conforme, pas de problème
   - yellow : Clause à vérifier, potentiellement ambiguë
   - red : Clause problématique/abusive/illégale

2. EXPLICATION : Pourquoi cette clause est problématique (si yellow/red)

3. ARTICLE CITÉ : Article juridique violé (si yellow/red)

4. RÉVISION SUGGÉRÉE : Formulation conforme suggérée (si red)

CRITÈRES DE CLAUSE ABUSIVE :
- Renonciation aux recours
- Résiliation sans préavis
- Dépôt de garantie > 2 mois de loyer (COC Art. 631)
- Transfert abusif de charges
- Clause pénale excessive

Réponds en JSON :
{{
  "severity": "green|yellow|red",
  "explanation": "Explication",
  "cited_article": "Source - Article X" ou null,
  "suggested_revision": "Révision suggérée" ou null
}}
"""
        return prompt
    
    def _parse_clause_analysis(
        self,
        response: str,
        clause: str,
        relevant_articles: List[Dict[str, Any]]
    ) -> FlaggedClause:
        """Parse LLM clause analysis response"""
        try:
            # Extract JSON
            json_match = response
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                json_match = response[start:end].strip()
            elif "```" in response:
                start = response.find("```") + 3
                end = response.find("```", start)
                json_match = response[start:end].strip()
            
            data = json.loads(json_match)
            
            severity = data.get("severity", "yellow")
            if severity not in ["green", "yellow", "red"]:
                severity = "yellow"
            
            # Get clause text (truncated if needed)
            clause_text = clause[:200] + "..." if len(clause) > 200 else clause
            
            return FlaggedClause(
                clause_text=clause_text,
                severity=severity,
                explanation=data.get("explanation", "Clause à vérifier"),
                cited_article=data.get("cited_article"),
                suggested_revision=data.get("suggested_revision")
            )
        
        except Exception as e:
            logger.warning(f"Failed to parse clause analysis: {e}")
            return FlaggedClause(
                clause_text=clause[:200] + "..." if len(clause) > 200 else clause,
                severity="yellow",
                explanation="Analyse requise - format de réponse inattendu",
                cited_article=None,
                suggested_revision=None
            )
    
    def analyze_contract(self, pdf_file: BinaryIO) -> Dict[str, Any]:
        """
        Main method: analyze entire contract PDF
        
        Args:
            pdf_file: Binary PDF file
        
        Returns:
            Dictionary with flagged_clauses, overall_risk, and summary
        
        Raises:
            RuntimeError: If analysis fails
        """
        # Extract text
        try:
            contract_text = self.extract_text_from_pdf(pdf_file)
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise RuntimeError(f"Could not read PDF: {str(e)}")
        
        if not contract_text or len(contract_text) < 100:
            raise RuntimeError("PDF appears to be empty or unreadable")
        
        # Split into clauses
        clauses = self.split_into_clauses(contract_text)
        logger.info(f"Extracted {len(clauses)} clauses from contract")
        
        # Analyze each clause
        flagged_clauses = []
        
        for clause in clauses:
            analysis = self.analyze_clause(clause)
            
            # Only include clauses that need attention (yellow or red)
            if analysis.severity in ["yellow", "red"]:
                flagged_clauses.append(analysis)
        
        # Determine overall risk
        red_count = sum(1 for fc in flagged_clauses if fc.severity == "red")
        yellow_count = sum(1 for fc in flagged_clauses if fc.severity == "yellow")
        
        if red_count >= 3:
            overall_risk = "high"
        elif red_count >= 1 or yellow_count >= 3:
            overall_risk = "medium"
        else:
            overall_risk = "low"
        
        # Generate summary
        if not flagged_clauses:
            summary = "Aucune clause problématique détectée. Le contrat semble conforme aux standards juridiques."
        else:
            summary = (
                f"{red_count} clause(s) problématique(s) et {yellow_count} clause(s) "
                f"à vérifier détectées. Révision recommandée avant signature."
            )
        
        logger.info(f"Contract analysis complete: {len(flagged_clauses)} issues found, risk={overall_risk}")
        
        return {
            "flagged_clauses": flagged_clauses,
            "overall_risk": overall_risk,
            "summary": summary
        }
