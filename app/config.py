"""
Configuration management using pydantic-settings
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # API Configuration
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_reload: bool = True
    
    # Ollama Configuration
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model_override: Optional[str] = None  # Auto-detect if None
    ollama_embedding_model_override: Optional[str] = None  # Auto-detect if None
    
    # RAG Configuration
    chromadb_persist_dir: str = "./chroma_db"
    top_k_retrieval: int = 5
    min_similarity_threshold: float = 0.7
    
    # Security
    admin_api_keys: str = ""  # Comma-separated SHA-256 hashes
    cors_origins: str = "*"  # Comma-separated origins for production
    
    # Legal Disclaimer
    legal_disclaimer: str = (
        "Information juridique basée sur les textes tunisiens vérifiés — "
        "ne constitue pas un conseil d'avocat."
    )
    
    # Logging
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
