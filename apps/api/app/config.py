from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    max_upload_bytes: int = int(os.getenv("DATAINSIGHT_MAX_UPLOAD_BYTES", 20 * 1024 * 1024))
    max_rows: int = int(os.getenv("DATAINSIGHT_MAX_ROWS", 250_000))
    max_columns: int = int(os.getenv("DATAINSIGHT_MAX_COLUMNS", 200))
    max_cells: int = int(os.getenv("DATAINSIGHT_MAX_CELLS", 5_000_000))
    dataset_ttl_seconds: int = int(os.getenv("DATAINSIGHT_DATASET_TTL_SECONDS", 1800))
    upload_requests_per_minute: int = int(os.getenv("DATAINSIGHT_UPLOADS_PER_MINUTE", 10))
    analysis_requests_per_minute: int = int(os.getenv("DATAINSIGHT_ANALYSES_PER_MINUTE", 30))
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    supabase_url: str = os.getenv("DATAINSIGHT_SUPABASE_URL", "")
    supabase_publishable_key: str = os.getenv("DATAINSIGHT_SUPABASE_PUBLISHABLE_KEY", "")
    gemini_model: str = os.getenv("DATAINSIGHT_GEMINI_MODEL", "gemini-3.5-flash-lite")
    ollama_base_url: str = os.getenv("DATAINSIGHT_OLLAMA_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("DATAINSIGHT_OLLAMA_MODEL", "llama3.2")
    allowed_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("DATAINSIGHT_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    )


settings = Settings()
