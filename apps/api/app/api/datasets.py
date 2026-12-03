from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.analytics.ingest import IngestError, load_dataframe
from app.analytics.profile import preview_rows, profile_frame
from app.auth import get_current_user_id
from app.config import settings
from app.models import CleaningOptions, CleaningPreview, DatasetInspection

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


@dataclass
class TransientDataset:
    filename: str
    frame: pd.DataFrame
    expires_at: datetime
    owner_id: str | None


_datasets: dict[str, TransientDataset] = {}


def _purge_expired() -> None:
    now = datetime.now(timezone.utc)
    for dataset_id in [key for key, value in _datasets.items() if value.expires_at <= now]:
        del _datasets[dataset_id]


def purge_expired_datasets() -> None:
    _purge_expired()


def clear_transient_datasets() -> None:
    _datasets.clear()


def _get_dataset(dataset_id: str, owner_id: str | None = None) -> TransientDataset:
    _purge_expired()
    dataset = _datasets.get(dataset_id)
    if dataset is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "dataset_expired",
                "message": "This temporary dataset expired. Upload it again to continue.",
            },
        )
    if dataset.owner_id != owner_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "dataset_not_found", "message": "This temporary dataset is unavailable in your workspace."},
        )
    return dataset


def get_transient_dataset(dataset_id: str, owner_id: str | None = None) -> TransientDataset:
    return _get_dataset(dataset_id, owner_id)


def _cleaned(frame: pd.DataFrame, options: CleaningOptions) -> tuple[pd.DataFrame, int, int, int]:
    result = frame.copy()
    duplicate_count = int(result.duplicated().sum()) if options.drop_duplicate_rows else 0
    if options.drop_duplicate_rows:
        result = result.drop_duplicates()
    empty_count = int(result.isna().all(axis=1).sum()) if options.drop_empty_rows else 0
    if options.drop_empty_rows:
        result = result.dropna(how="all")
    trimmed_cells = 0
    if options.trim_strings:
        for column in result.select_dtypes(include=["object", "string"]).columns:
            original = result[column]
            trimmed = original.map(lambda value: value.strip() if isinstance(value, str) else value)
            trimmed_cells += int((original != trimmed).fillna(False).sum())
            result[column] = trimmed
    return result, duplicate_count, empty_count, trimmed_cells


@router.post("/inspect", response_model=DatasetInspection)
async def inspect_dataset(
    file: UploadFile = File(...), user_id: str | None = Depends(get_current_user_id)
) -> DatasetInspection:
    _purge_expired()
    filename = (file.filename or "").replace("\\", "/").split("/")[-1][:200]
    try:
        data = await file.read(settings.max_upload_bytes + 1)
        frame = load_dataframe(filename, data)
    except IngestError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}
        ) from exc
    finally:
        await file.close()

    dataset_id = str(uuid.uuid4())
    _datasets[dataset_id] = TransientDataset(
        filename=filename,
        frame=frame,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.dataset_ttl_seconds),
        owner_id=user_id,
    )
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else "unknown"
    return DatasetInspection(
        dataset_id=dataset_id,
        filename=filename,
        format=suffix,
        profile=profile_frame(frame),
        preview=preview_rows(frame),
        expires_in_seconds=settings.dataset_ttl_seconds,
    )


@router.post("/{dataset_id}/cleaning-preview", response_model=CleaningPreview)
def cleaning_preview(
    dataset_id: str, options: CleaningOptions, user_id: str | None = Depends(get_current_user_id)
) -> CleaningPreview:
    dataset = _get_dataset(dataset_id, user_id)
    cleaned, duplicates, empty_rows, trimmed_cells = _cleaned(dataset.frame, options)
    return CleaningPreview(
        before=profile_frame(dataset.frame),
        after=profile_frame(cleaned),
        removed_duplicate_rows=duplicates,
        removed_empty_rows=empty_rows,
        trimmed_cells=trimmed_cells,
        preview=preview_rows(cleaned),
    )


@router.post("/{dataset_id}/clean")
def apply_cleaning(
    dataset_id: str, options: CleaningOptions, user_id: str | None = Depends(get_current_user_id)
) -> DatasetInspection:
    dataset = _get_dataset(dataset_id, user_id)
    cleaned, _, _, _ = _cleaned(dataset.frame, options)
    dataset.frame = cleaned
    return DatasetInspection(
        dataset_id=dataset_id,
        filename=dataset.filename,
        format=dataset.filename.rsplit(".", 1)[-1].lower()
        if "." in dataset.filename
        else "unknown",
        profile=profile_frame(cleaned),
        preview=preview_rows(cleaned),
        expires_in_seconds=max(
            0, int((dataset.expires_at - datetime.now(timezone.utc)).total_seconds())
        ),
    )
