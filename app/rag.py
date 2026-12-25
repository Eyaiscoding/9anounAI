"""
RAG (Retrieval-Augmented Generation) with strict citation enforcement
Uses Ollama LLM - NO mock/fallback modes
Generates grounded answers with exact article references - NO hallucinations
"""
import logging
from typing import List, Dict, Any

from app.config import settings
from app.etl.load import LegalDocumentLoader
from app.llm import get_ollama_client
from app.security import CitationVerifier
from app.schemas import Citation

logger = logging.getLogger(__name__)


class LegalRAG:
    """
    RAG system for Tunisian legal questions
    Uses Ollama LLM - requires working Ollama instance
    Enforces strict grounding in retrieved articles with exact citations
    """
    
    def __init__(self):
        """Initialize RAG system with Ollama client and ChromaDB loader"""
        self.loader = LegalDocumentLoader(persist_directory=settings.chromadb_persist_dir)
        self.ollama = get_ollama_client()  # Will raise if not initialized
        
        logger.info("LegalRAG initialized with Ollama LLM")
    
    def retrieve_relevant_articles(
        self,
        question: str,
        top_k: int = None,
        status_filter: str = "en_vigueur"
    ) -> List[Dict[str, Any]]:
        """
        Retrieve top-k relevant legal articles from ChromaDB
        
        Args:
            question: User's legal question
            top_k: Number of articles to retrieve (default from config)
            status_filter: Only retrieve articles with this status
        
        Returns:
            List of dictionaries with 'content', 'metadata', and 'distance'
        """
        top_k = top_k or settings.top_k_retrieval
        
        try:
            # Query ChromaDB collection
            results = self.loader.collection.query(
                query_texts=[question],
                n_results=top_k,
                where={"status": status_filter} if status_filter else None
            )
            
            # Format results
            articles = []
            if results and results["documents"] and results["documents"][0]:
                for idx, doc in enumerate(results["documents"][0]):
                    articles.append({
                        "content": doc,
                        "metadata": results["metadatas"][0][idx],
                        "distance": results["distances"][0][idx] if results.get("distances") else None
                    })
            
            logger.info(f"Retrieved {len(articles)} articles for question")
            return articles
        
        except Exception as e:
            logger.error(f"Article retrieval failed: {e}")
            raise RuntimeError(f"Failed to retrieve legal articles: {str(e)}")
    
    def _build_grounded_prompt(
        self,
        question: str,
        articles: List[Dict[str, Any]],
        language: str = "fr"
    ) -> str:
        """Build a prompt that enforces strict grounding in retrieved articles"""
        # Build context from retrieved articles
        context_parts = []
        for idx, article in enumerate(articles, 1):
            meta = article["metadata"]
            context_parts.append(
                f"[Article {idx}]\n"
                f"Source: {meta['source']}\n"
                f"Article: {meta['article_number']}\n"
                f"Date d'entrée en vigueur: {meta['effective_date']}\n"
                f"Statut: {meta['status']}\n"
                f"Contenu: {article['content']}\n"
            )
        
        context = "\n".join(context_parts)
        
        # Language-specific instructions
        lang_instructions = {
            "fr": "Répondez en français de manière claire et accessible pour des citoyens ou entrepreneurs.",
            "ar": "أجب باللغة العربية بطريقة واضحة وسهلة الفهم للمواطنين أو رواد الأعمال.",
            "en": "Respond in English in a clear and accessible manner for citizens or entrepreneurs."
        }
        
        instruction = lang_instructions.get(language, lang_instructions["fr"])
        
        prompt = f"""Tu es un assistant juridique spécialisé dans le droit tunisien. Ta mission est de fournir des réponses STRICTEMENT basées sur les articles de loi fournis ci-dessous.

RÈGLES ABSOLUES :
1. Base ta réponse UNIQUEMENT sur les articles fournis dans le contexte
2. Cite EXACTEMENT la source, le numéro d'article, et la date d'entrée en vigueur
3. Si l'information n'est PAS dans les articles fournis, dis-le clairement : "Je n'ai pas trouvé d'information sur ce point dans les textes tunisiens disponibles. Je recommande de consulter un avocat."
4. N'invente JAMAIS d'information juridique
5. Si la question nécessite une analyse complexe ou dépasse les articles fournis, recommande explicitement de consulter un avocat

CONTEXTE JURIDIQUE VÉRIFIÉ :
{context}

QUESTION DE L'UTILISATEUR :
{question}

{instruction}

STRUCTURE DE RÉPONSE ATTENDUE :
1. Réponse claire et directe
2. Citations exactes : [Source - Article X - Date]
3. Si incomplet ou complexe : recommandation de consulter un avocat
"""
        return prompt
    
    def generate_answer(
        self,
        question: str,
        articles: List[Dict[str, Any]],
        language: str = "fr"
    ) -> Dict[str, Any]:
        """
        Generate a grounded answer with strict citations using Ollama
        
        Args:
            question: User's legal question
            articles: Retrieved legal articles
            language: Response language (fr, ar, en)
        
        Returns:
            Dictionary with 'answer' and 'citations'
        
        Raises:
            RuntimeError: If LLM generation fails or no articles provided
        """
        if not articles:
            # NO fallback - return structured error
            return {
                "answer": self._get_no_articles_message(language),
                "citations": []
            }
        
        # Build grounded prompt
        prompt = self._build_grounded_prompt(question, articles, language)
        
        # Generate answer using Ollama
        try:
            messages = [
                {
                    "role": "system",
                    "content": "Tu es un assistant juridique tunisien rigoureux. IMPORTANT: Réponds DIRECTEMENT sans montrer ton raisonnement interne. Commence immédiatement par ta réponse basée sur les articles fournis."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            answer = self.ollama.chat_completion(
                messages=messages,
                temperature=0.1,  # Low temperature for factual responses
                max_tokens=1500  # Adequate tokens for detailed legal responses
            )
            
            # Clean up Qwen3 thinking artifacts (model may output reasoning even with think=False)
            answer = self._strip_thinking_artifacts(answer)
            
            if not answer or len(answer.strip()) < 20:
                logger.warning(f"LLM returned short response: '{answer}'")
                raise RuntimeError("LLM generated empty or too short response")
        
        except Exception as e:
            logger.error(f"Ollama answer generation failed: {e}")
            raise RuntimeError(f"Failed to generate answer: {str(e)}")
        
        # Extract citations from retrieved articles
        raw_citations = self._extract_citations(articles)
        
        # Verify citations (remove any hallucinated ones)
        verified_citations = CitationVerifier.verify_citations(
            raw_citations,
            [art["metadata"] for art in articles]
        )
        
        return {
            "answer": answer,
            "citations": verified_citations
        }
    
    def _strip_thinking_artifacts(self, text: str) -> str:
        """
        Remove Qwen3 thinking artifacts from response
        Qwen3 sometimes outputs reasoning even with think=False
        """
        if not text:
            return text
        
        # Common patterns indicating start of actual answer after thinking
        markers = [
            "</think>",
            "\n\nRéponse:",
            "\n\nAnswer:",
            "\n\nFinal answer:",
            "\n\n**Réponse**:",
        ]
        
        # Try to find where actual answer starts
        for marker in markers:
            if marker in text:
                parts = text.split(marker, 1)
                if len(parts) > 1:
                    return parts[1].strip()
        
        # If text starts with common thinking patterns, try to extract answer
        lines = text.split('\n')
        
        # Check if first line looks like thinking
        first_line = lines[0].strip() if lines else ""
        thinking_patterns = [
            "Looking at the context",
            "Okay, let's",
            "Alright, let's",
            "Let me",
            "First,",
            "Hmm,",
            "<think>",
            "I need to",
            "The user is asking"
        ]
        
        if any(first_line.startswith(pattern) for pattern in thinking_patterns):
            # Find first line that looks like an answer (starts with capital, doesn't contain meta-language)
            answer_patterns = ["Je n'ai pas", "Selon", "D'après", "Les articles", "Article"]
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                if any(line_stripped.startswith(pattern) for pattern in answer_patterns):
                    return '\n'.join(lines[i:]).strip()
            
            # If no clear answer marker, skip first few thinking lines
            if len(lines) > 3:
                return '\n'.join(lines[2:]).strip()
        
        return text
    
    def _extract_citations(self, articles: List[Dict[str, Any]]) -> List[Citation]:
        """Extract Citation objects from retrieved articles"""
        citations = []
        
        for article in articles:
            meta = article["metadata"]
            
            # Get excerpt (first 200 chars of content)
            excerpt = article["content"][:200] + "..." if len(article["content"]) > 200 else article["content"]
            
            citation = Citation(
                source=meta["source"],
                article_number=meta["article_number"],
                effective_date=meta["effective_date"],
                language=meta["language"],
                excerpt=excerpt
            )
            citations.append(citation)
        
        return citations
    
    def _get_no_articles_message(self, language: str) -> str:
        """Return appropriate error message when no articles are found"""
        messages = {
            "fr": "Aucune source juridique vérifiée trouvée dans la base pour répondre à votre question. Je vous recommande de consulter un avocat spécialisé.",
            "ar": "لم يتم العثور على مصدر قانوني موثق في القاعدة للإجابة على سؤالك. أنصحك باستشارة محامٍ متخصص.",
            "en": "No verified legal source found in the database to answer your question. I recommend consulting a specialized lawyer."
        }
        return messages.get(language, messages["fr"])
    
    def answer_question(
        self,
        question: str,
        language: str = "fr"
    ) -> Dict[str, Any]:
        """
        Main method: retrieve articles and generate grounded answer
        
        Args:
            question: User's legal question
            language: Response language (fr, ar, en)
        
        Returns:
            Dictionary with 'answer' and 'citations'
        
        Raises:
            RuntimeError: If retrieval or generation fails
        """
        # Retrieve relevant articles
        articles = self.retrieve_relevant_articles(question)
        
        logger.info(f"Retrieved {len(articles)} articles for question: {question[:50]}...")
        
        # Generate grounded answer
        result = self.generate_answer(question, articles, language)
        
        return result
