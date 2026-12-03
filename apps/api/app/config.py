from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    max_upload_bytes: int = int(os.getenv("DATAINSIGHT_MAX_UPLOAD_BYTES", 20 * 1024 * 1024))
    max_rows: int = int(os.getenv("DATAINSIGHT_MAX_ROWS", 250_000))
    max_columns: int = int(os.getenv("DATAINSIGHT_MAX_COLUMNS", 200))
    max_cells: int = int(os.getenv("DATAINSIGHT_MAX_CELLS", 5_000_000))
    dataset_ttl_seconds: int = int(os.getenv("DATAINSIGHT_DATASET_TTL_SECONDS", 1800))
    allowed_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("DATAINSIGHT_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    )


settings = Settings()
