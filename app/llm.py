"""
Ollama LLM Client with automatic model detection
NO mock/fallback modes - requires working Ollama instance
"""
import logging
import requests
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class OllamaModel:
    """Represents an Ollama model"""
    name: str
    size: int
    modified_at: str
    is_embedding: bool = False
    is_chat: bool = True


class OllamaClient:
    """
    Local Ollama client with automatic model detection
    Queries GET http://localhost:11434/api/tags at startup
    """
    
    # Models to skip (embedding-only models)
    EMBEDDING_ONLY_MODELS = [
        "nomic-embed-text",
        "mxbai-embed-large",
        "all-minilm",
        "bge-m3",
        "snowflake-arctic-embed",
        "embeddinggemma"
    ]
    
    # Preferred chat models (in priority order)
    PREFERRED_CHAT_MODELS = [
        "qwen2.5",
        "llama3.2",
        "llama3.1",
        "llama3",
        "mistral",
        "mixtral",
        "gemma2",
        "phi3"
    ]
    
    # Preferred embedding models
    PREFERRED_EMBEDDING_MODELS = [
        "nomic-embed-text",
        "mxbai-embed-large",
        "all-minilm",
        "bge-m3"
    ]
    
    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        chat_model_override: Optional[str] = None,
        embedding_model_override: Optional[str] = None,
        timeout: int = 30
    ):
        """
        Initialize Ollama client with auto-detection
        
        Args:
            base_url: Ollama API base URL
            chat_model_override: Force specific chat model (skips auto-detection)
            embedding_model_override: Force specific embedding model
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        
        # Detect installed models
        installed_models = self._fetch_installed_models()
        
        if not installed_models:
            raise RuntimeError(
                f"No Ollama models found at {self.base_url}. "
                "Install models with: ollama pull llama3.2"
            )
        
        # Select chat model
        self.chat_model = chat_model_override or self._select_best_chat_model(installed_models)
        if not self.chat_model:
            raise RuntimeError(
                f"No suitable chat model found. Installed: {[m.name for m in installed_models]}. "
                "Install a chat model: ollama pull llama3.2"
            )
        
        # Select embedding model (or use sentence-transformers fallback)
        self.embedding_model = embedding_model_override or self._select_best_embedding_model(installed_models)
        self.use_sentence_transformers = self.embedding_model is None
        
        # Initialize sentence-transformers if needed
        if self.use_sentence_transformers:
            try:
                from sentence_transformers import SentenceTransformer
                self.sentence_transformer = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
                logger.info("Using sentence-transformers for embeddings (no Ollama embedding model found)")
            except ImportError:
                raise RuntimeError(
                    "No Ollama embedding model found and sentence-transformers not installed. "
                    "Install: pip install sentence-transformers OR ollama pull nomic-embed-text"
                )
        
        logger.info(f"Ollama client initialized:")
        logger.info(f"  Chat model: {self.chat_model}")
        logger.info(f"  Embedding model: {self.embedding_model or 'sentence-transformers (local)'}")
        logger.info(f"  Base URL: {self.base_url}")
    
    def _fetch_installed_models(self) -> List[OllamaModel]:
        """Query Ollama API to get list of installed models"""
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            
            models = []
            for model_data in data.get("models", []):
                name = model_data.get("name", "")  # Keep full name with tag
                base_name = name.split(":")[0]  # Extract base for comparison
                
                # Determine if embedding-only model
                is_embedding = any(
                    embed_name in base_name.lower() 
                    for embed_name in self.EMBEDDING_ONLY_MODELS
                )
                
                models.append(OllamaModel(
                    name=name,  # Store full name with tag (e.g., "qwen3:4b")
                    size=model_data.get("size", 0),
                    modified_at=model_data.get("modified_at", ""),
                    is_embedding=is_embedding,
                    is_chat=not is_embedding
                ))
            
            logger.info(f"Found {len(models)} installed Ollama models")
            return models
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to connect to Ollama at {self.base_url}: {e}")
            return []
    
    def _select_best_chat_model(self, models: List[OllamaModel]) -> Optional[str]:
        """Select the best available chat model"""
        chat_models = [m for m in models if m.is_chat]
        
        if not chat_models:
            return None
        
        # Try preferred models first (in order)
        for preferred in self.PREFERRED_CHAT_MODELS:
            for model in chat_models:
                base_name = model.name.split(":")[0]
                if preferred in base_name.lower():
                    return model.name  # Return full name with tag
        
        # Fall back to first available chat model
        return chat_models[0].name
    
    def _select_best_embedding_model(self, models: List[OllamaModel]) -> Optional[str]:
        """Select the best available embedding model"""
        embedding_models = [m for m in models if m.is_embedding]
        
        if not embedding_models:
            return None
        
        # Try preferred models first (in order)
        for preferred in self.PREFERRED_EMBEDDING_MODELS:
            for model in embedding_models:
                base_name = model.name.split(":")[0]
                if preferred in base_name.lower():
                    return model.name  # Return full name with tag
        
        # Fall back to first available embedding model
        return embedding_models[0].name
    
    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        format: Optional[str] = None  # "json" for structured output
    ) -> str:
        """
        Generate chat completion using Ollama
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (0.0-1.0)
            max_tokens: Max tokens to generate (None = model default)
        
        Returns:
            Generated text response
        
        Raises:
            RuntimeError: If Ollama request fails
        """
        try:
            # Build prompt from messages
            prompt = self._build_prompt_from_messages(messages)
            
            payload = {
                "model": self.chat_model,
                "prompt": prompt,
                "stream": False,
                "think": False,  # TOP-LEVEL: Disable Qwen3 thinking mode to prevent token exhaustion
                "options": {
                    "temperature": temperature,
                    "num_ctx": 8192,
                    "num_predict": max_tokens or 1024
                }
            }
            
            # Add format if specified (for structured output like JSON)
            if format:
                payload["format"] = format
            
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=120  # Longer timeout for LLM generation
            )
            response.raise_for_status()
            
            result = response.json()
            response_text = result.get("response", "").strip()
            
            # Strict <think>...</think> removal for Qwen3
            response_text = self._strip_think_tags(response_text)
            
            return response_text
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama chat completion failed: {e}")
            raise RuntimeError(f"LLM service unavailable: {str(e)}")
    
    def _strip_think_tags(self, text: str) -> str:
        """
        Strip <think>...</think> tags from Qwen3 responses
        Uses regex to remove all thinking blocks
        """
        import re
        # Remove <think>...</think> blocks (non-greedy, DOTALL for multiline)
        cleaned = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL | re.IGNORECASE)
        return cleaned.strip()
    
    def _build_prompt_from_messages(self, messages: List[Dict[str, str]]) -> str:
        """Convert OpenAI-style messages to Ollama prompt format"""
        prompt_parts = []
        
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            
            if role == "system":
                prompt_parts.append(f"System: {content}\n")
            elif role == "user":
                prompt_parts.append(f"User: {content}\n")
            elif role == "assistant":
                prompt_parts.append(f"Assistant: {content}\n")
        
        prompt_parts.append("Assistant:")
        return "\n".join(prompt_parts)

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for texts
        
        Args:
            texts: List of text strings to embed
        
        Returns:
            List of embedding vectors
        
        Raises:
            RuntimeError: If embedding generation fails
        """
        if self.use_sentence_transformers:
            try:
                embeddings = self.sentence_transformer.encode(texts, convert_to_numpy=True)
                return embeddings.tolist()
            except Exception as e:
                logger.error(f"Sentence-transformers embedding failed: {e}")
                raise RuntimeError(f"Embedding generation failed: {str(e)}")
        
        # Use Ollama embedding model
        try:
            embeddings = []
            
            for text in texts:
                payload = {
                    "model": self.embedding_model,
                    "prompt": text
                }
                
                response = requests.post(
                    f"{self.base_url}/api/embeddings",
                    json=payload,
                    timeout=self.timeout
                )
                response.raise_for_status()
                
                result = response.json()
                embeddings.append(result.get("embedding", []))
            
            return embeddings
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama embedding generation failed: {e}")
            raise RuntimeError(f"Embedding service unavailable: {str(e)}")
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about active models"""
        return {
            "chat_model": self.chat_model,
            "embedding_model": self.embedding_model or "sentence-transformers (local)",
            "base_url": self.base_url,
            "status": "connected"
        }
    
    def health_check(self) -> bool:
        """Check if Ollama service is reachable"""
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=5
            )
            return response.status_code == 200
        except:
            return False


# Global client instance (initialized in main.py startup)
_ollama_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    """Get the global Ollama client instance"""
    if _ollama_client is None:
        raise RuntimeError("Ollama client not initialized. Call initialize_ollama_client() first.")
    return _ollama_client


def initialize_ollama_client(
    base_url: str = "http://localhost:11434",
    chat_model_override: Optional[str] = None,
    embedding_model_override: Optional[str] = None
) -> OllamaClient:
    """Initialize the global Ollama client"""
    global _ollama_client
    _ollama_client = OllamaClient(
        base_url=base_url,
        chat_model_override=chat_model_override,
        embedding_model_override=embedding_model_override
    )
    return _ollama_client
