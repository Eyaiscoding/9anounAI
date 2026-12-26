"""Configuration shared by the API and offline scripts."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    api_reload: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model_override: str | None = None
    ollama_embedding_model_override: str | None = None
    chromadb_persist_dir: str = "./chroma_db/v2"
    chroma_collection: str = "tunisia_legal_v2"
    processed_data_dir: str = "./chroma_db/processed"
    sqlite_path: str = "./data/qanounai.db"
    top_k_retrieval: int = 5
    min_similarity_threshold: float = 0.7
    admin_api_keys: str = ""
    cors_origins: str = ""
    legal_disclaimer: str = "Information juridique générale sur les textes tunisiens disponibles. Elle ne remplace pas un avis d’avocat."
    log_level: str = "INFO"


settings = Settings()
