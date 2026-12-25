"""
Triage classifier for lawyer escalation using Ollama LLM
NO rule-based fallbacks - requires working Ollama instance
Analyzes questions to determine risk level and whether lawyer consultation is needed
"""
import logging
import json
import re
from typing import Dict, Any, List

from app.llm import get_ollama_client
from app.schemas import CaseBrief

logger = logging.getLogger(__name__)


class LawyerTriageClassifier:
    """
    Classifies legal queries by risk level using Ollama LLM
    Determines if lawyer consultation is needed
    Automatically generates case briefs for high-risk cases
    """
    
    def __init__(self):
        """Initialize triage classifier with Ollama client"""
        self.ollama = get_ollama_client()  # Will raise if not initialized
        logger.info("LawyerTriageClassifier initialized with Ollama LLM")
    
    def analyze(
        self,
        question: str,
        citations: List[Any]
    ) -> Dict[str, Any]:
        """
        Main triage analysis method using Ollama
        
        Args:
            question: User's legal question
            citations: Retrieved legal article citations
        
        Returns:
            Dictionary with risk_level, needs_lawyer, recommended_specialty, case_brief
        
        Raises:
            RuntimeError: If LLM analysis fails
        """
        try:
            # Build triage prompt
            prompt = self._build_triage_prompt(question, citations)
            
            # Get LLM analysis
            messages = [
                {
                    "role": "system",
                    "content": "Tu es un expert en triage juridique tunisien. Analyse les questions légales et détermine le niveau de risque et si un avocat est nécessaire."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            response = self.ollama.chat_completion(
                messages=messages,
                temperature=0.3,  # Some creativity for analysis
                max_tokens=500,
                format="json"  # Force JSON output from Ollama
            )
            
            if not response:
                raise RuntimeError("LLM returned empty response")
            
            # Strip thinking artifacts before parsing
            response = self._strip_thinking_artifacts(response)
            
            # Parse structured response
            result = self._parse_triage_response(response, question, citations)
            
            logger.info(
                f"Triage result: risk={result['risk_level']}, "
                f"needs_lawyer={result['needs_lawyer']}, "
                f"specialty={result['recommended_specialty']}"
            )
            
            return result
        
        except Exception as e:
            logger.error(f"Triage analysis failed: {e}")
            raise RuntimeError(f"Failed to analyze legal query: {str(e)}")
    
    def _strip_thinking_artifacts(self, text: str) -> str:
        """
        Remove Qwen3 thinking artifacts from response
        Qwen3 sometimes outputs reasoning even with think=False
        """
        if not text:
            return text
        
        # Try to extract JSON using regex first
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text, re.DOTALL)
        if json_match:
            potential_json = json_match.group(0)
            # Quick validation
            try:
                json.loads(potential_json)
                return potential_json
            except:
                pass
        
        # Common patterns indicating start of actual answer after thinking
        markers = [
            "</think>",
            "\n\n{",  # JSON often starts after thinking
            "\n```json",  # Code block
        ]
        
        # Try to find where actual answer starts
        for marker in markers:
            if marker in text:
                parts = text.split(marker, 1)
                if len(parts) > 1:
                    # For JSON markers, include the marker itself
                    if marker.startswith("\n"):
                        return marker.lstrip() + parts[1].strip()
                    return parts[1].strip()
        
        # If response contains JSON structure, extract it
        if "{" in text and "}" in text:
            start = text.find("{")
            end = text.rfind("}") + 1
            potential_json = text[start:end]
            # Basic validation that it looks like JSON
            if potential_json.count("{") == potential_json.count("}"):
                return potential_json
        
        return text
    
    def _build_triage_prompt(
        self,
        question: str,
        citations: List[Any]
    ) -> str:
        """Build structured triage prompt for LLM"""
        
        # Format citations
        citations_text = "\n".join([
            f"- {c.source}, {c.article_number}" 
            for c in citations[:3]
        ]) if citations else "Aucun article trouvé"
        
        prompt = f"""Analyse cette question juridique et fournis une évaluation structurée :

QUESTION :
{question}

ARTICLES PERTINENTS TROUVÉS :
{citations_text}

ANALYSE REQUISE :
1. NIVEAU DE RISQUE (low, medium, high) :
   - low : Question simple, réponse claire dans les textes
   - medium : Question complexe mais pas urgente
   - high : Situation urgente, litige, droits menacés

2. BESOIN D'AVOCAT (true/false) :
   - true si : litige, menace de droits, montants financiers, délais urgents
   - false si : question informative simple

3. SPÉCIALITÉ RECOMMANDÉE (si avocat nécessaire) :
   - Droit du Travail
   - Droit Immobilier
   - Droit des Sociétés
   - Droit Commercial
   - Droit Fiscal
   - null si pas d'avocat nécessaire

INDICATEURS DE HAUT RISQUE :
- Mots comme : licenciement, procès, tribunal, urgent, expulsion, saisie
- Délais courts ou dates limites
- Montants d'argent mentionnés
- Conflits avec employeur/bailleur/associé

Réponds en JSON :
{{
  "risk_level": "low|medium|high",
  "needs_lawyer": true|false,
  "recommended_specialty": "Spécialité" ou null,
  "reasoning": "Brève explication de ton analyse"
}}
"""
        return prompt
    
    def _parse_triage_response(
        self,
        response: str,
        question: str,
        citations: List[Any]
    ) -> Dict[str, Any]:
        """
        Parse LLM triage response
        
        Args:
            response: LLM response (expected JSON)
            question: Original question
            citations: Retrieved citations
        
        Returns:
            Structured triage result
        """
        try:
            # Try to extract JSON from response
            # LLM might wrap JSON in markdown code blocks
            json_match = response
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                json_match = response[start:end].strip()
            elif "```" in response:
                start = response.find("```") + 3
                end = response.find("```", start)
                json_match = response[start:end].strip()
            
            # Parse JSON
            data = json.loads(json_match)
            
            risk_level = data.get("risk_level", "medium")
            needs_lawyer = data.get("needs_lawyer", False)
            specialty = data.get("recommended_specialty")
            
            # Validate values
            if risk_level not in ["low", "medium", "high"]:
                risk_level = "medium"
            
            # Generate case brief if lawyer needed
            case_brief = None
            if needs_lawyer:
                case_brief = self._generate_case_brief(
                    question, risk_level, specialty, citations, data.get("reasoning", "")
                )
            
            return {
                "risk_level": risk_level,
                "needs_lawyer": needs_lawyer,
                "recommended_specialty": specialty,
                "case_brief": case_brief
            }
        
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse JSON from LLM response: {e}")
            # Default safe triage
            return {
                "risk_level": "medium",
                "needs_lawyer": True,  # Safe default: recommend lawyer
                "recommended_specialty": None,
                "case_brief": self._generate_fallback_case_brief(question, citations)
            }
    
    def _generate_case_brief(
        self,
        question: str,
        risk_level: str,
        specialty: str,
        citations: List[Any],
        reasoning: str
    ) -> CaseBrief:
        """
        Generate structured case brief using LLM
        
        Args:
            question: User's question
            risk_level: Assessed risk level
            specialty: Recommended specialty
            citations: Retrieved citations
            reasoning: LLM's reasoning
        
        Returns:
            CaseBrief object
        """
        try:
            prompt = f"""Génère un brief juridique pour transmission à un avocat tunisien.

QUESTION DU CLIENT :
{question}

NIVEAU DE RISQUE : {risk_level}
SPÉCIALITÉ : {specialty or "À déterminer"}
ANALYSE : {reasoning}

ARTICLES PERTINENTS :
{self._format_citations_for_brief(citations)}

Génère un brief concis en JSON :
{{
  "summary": "1 phrase synthétique du problème",
  "key_facts": ["fait 1", "fait 2", "fait 3"],
  "legal_areas": ["domaine 1", "domaine 2"]
}}

Les key_facts doivent être EXACTEMENT 3 faits, chacun en 1 phrase courte.
"""
            
            messages = [
                {
                    "role": "system",
                    "content": "Tu prépares des briefs juridiques concis pour avocats tunisiens."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            response = self.ollama.chat_completion(
                messages=messages,
                temperature=0.3,
                max_tokens=400
            )
            
            # Parse JSON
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
            
            # Ensure exactly 3 key facts
            key_facts = data.get("key_facts", [])[:3]
            while len(key_facts) < 3:
                key_facts.append("Détail supplémentaire à préciser avec l'avocat")
            
            return CaseBrief(
                summary=data.get("summary", question[:150]),
                key_facts=key_facts,
                legal_areas=data.get("legal_areas", [specialty] if specialty else ["Droit Général"])
            )
        
        except Exception as e:
            logger.warning(f"Failed to generate detailed case brief: {e}")
            return self._generate_fallback_case_brief(question, citations)
    
    def _generate_fallback_case_brief(
        self,
        question: str,
        citations: List[Any]
    ) -> CaseBrief:
        """Generate simple fallback case brief when LLM fails"""
        summary = question[:150] if len(question) <= 150 else question[:147] + "..."
        
        key_facts = [
            f"Question posée : {summary}",
            f"Articles pertinents trouvés : {len(citations)}",
            "Consultation d'un avocat recommandée pour analyse détaillée"
        ]
        
        legal_areas = ["Droit Général"]
        if citations:
            # Extract areas from citation sources
            for citation in citations[:2]:
                if hasattr(citation, "source"):
                    if "Travail" in citation.source:
                        legal_areas.append("Droit du Travail")
                    elif "COC" in citation.source:
                        legal_areas.append("Droit Immobilier")
                    elif "Commerce" in citation.source or "Société" in citation.source:
                        legal_areas.append("Droit des Sociétés")
            
            # Remove duplicates
            legal_areas = list(dict.fromkeys(legal_areas))
        
        return CaseBrief(
            summary=summary,
            key_facts=key_facts,
            legal_areas=legal_areas
        )
    
    def _format_citations_for_brief(self, citations: List[Any]) -> str:
        """Format citations for case brief"""
        if not citations:
            return "Aucun article trouvé"
        
        formatted = []
        for citation in citations[:3]:  # Top 3 citations
            if hasattr(citation, "source"):
                formatted.append(f"- {citation.source}, {citation.article_number}")
        
        return "\n".join(formatted) if formatted else "Aucun article trouvé"
