
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "AI Knowledge Assistant"
    app_env: str = "development"
    
    relevance_threshold: float = 0.65

    # File upload settings
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    max_file_size_mb: int = 10

    # Text chunking settings
    chunk_size: int = 1000
    chunk_overlap: int = 150

    # API security
    api_key: str | None = None
    
    # OpenAI embedding settings
    openai_api_key: str | None = None
    embedding_model: str = "text-embedding-3-small"
    embedding_batch_size: int = 64

    # ChromaDB settings
    chroma_dir: Path = PROJECT_ROOT / "data" / "chroma"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.chroma_dir.mkdir(parents=True, exist_ok=True)
