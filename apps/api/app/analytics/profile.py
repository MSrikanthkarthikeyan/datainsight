from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.models import ColumnProfile, DatasetProfile


def json_safe(value: Any) -> Any:
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value if isinstance(value, (str, int)) else str(value)


def _type_for(series: pd.Series) -> str:
    if series.dropna().empty:
        return "empty"
    if pd.api.types.is_bool_dtype(series.dtype):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series.dtype):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return "datetime"
    # Detect dates only when nearly all populated values parse as dates and the
    # column has a sufficiently date-like name or an ISO-like string pattern.
    name_hint = any(token in str(series.name).lower() for token in ("date", "time", "day", "month"))
    is_text_dtype = pd.api.types.is_object_dtype(series.dtype) or pd.api.types.is_string_dtype(
        series.dtype
    )
    if is_text_dtype and (name_hint or _looks_iso_date(series.dropna().head(100))):
        parsed = pd.to_datetime(series.dropna().head(500), errors="coerce", utc=True)
        if len(parsed) and parsed.notna().mean() >= 0.9:
            return "datetime"
    distinct = series.nunique(dropna=True)
    return "categorical" if distinct <= min(50, max(10, int(len(series) * 0.2))) else "text"


def _looks_iso_date(values: pd.Series) -> bool:
    if values.empty:
        return False
    return bool(
        values.astype(str).str.match(r"^\d{4}-\d{2}-\d{2}(?:[T ].*)?$", na=False).mean() >= 0.8
    )


def profile_frame(frame: pd.DataFrame) -> DatasetProfile:
    columns: list[ColumnProfile] = []
    row_count = len(frame)
    for name in frame.columns:
        series = frame[name]
        populated = series.dropna()
        unique_count = int(series.nunique(dropna=True))
        inferred_type = _type_for(series)
        samples = [json_safe(value) for value in populated.drop_duplicates().head(4).tolist()]
        normalized_name = str(name).strip().lower().replace(" ", "_")
        likely_id = (
            normalized_name
            in {"id", "uuid", "sku", "order_id", "customer_id", "user_id", "transaction_id"}
            or normalized_name.endswith(("_id", "_key", "_uuid"))
            or (row_count >= 20 and unique_count / max(row_count, 1) >= 0.98)
        )
        columns.append(
            ColumnProfile(
                name=str(name),
                inferred_type=inferred_type,
                null_count=int(series.isna().sum()),
                null_percent=round(float(series.isna().mean() * 100) if row_count else 0.0, 2),
                unique_count=unique_count,
                sample_values=samples,
                likely_identifier=likely_id,
                constant=unique_count <= 1,
            )
        )
    return DatasetProfile(
        row_count=row_count,
        column_count=len(frame.columns),
        duplicate_rows=int(frame.duplicated().sum()) if row_count else 0,
        columns=columns,
    )


def preview_rows(frame: pd.DataFrame, limit: int = 30) -> list[dict[str, Any]]:
    records = frame.head(limit).to_dict(orient="records")
    return [{str(key): json_safe(value) for key, value in row.items()} for row in records]
