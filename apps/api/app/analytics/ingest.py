from __future__ import annotations

from io import BytesIO, StringIO
import csv
import json
from pathlib import PurePath
import zipfile

import pandas as pd

from app.config import settings

SUPPORTED_FORMATS = {"csv", "xlsx", "xls", "json"}
MAX_XLSX_EXPANDED_BYTES = 100 * 1024 * 1024
MAX_XLSX_MEMBERS = 2_000


class IngestError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 422):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _check_excel_archive(data: bytes) -> None:
    """Reject zip bombs before the XLSX parser expands workbook contents."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_XLSX_MEMBERS:
                raise IngestError(
                    "workbook_too_complex", "The workbook contains too many internal files."
                )
            expanded_size = sum(member.file_size for member in members)
            if expanded_size > MAX_XLSX_EXPANDED_BYTES:
                raise IngestError(
                    "workbook_too_large", "The expanded workbook exceeds the safe processing limit."
                )
            if any(member.flag_bits & 0x1 for member in members):
                raise IngestError(
                    "encrypted_workbook", "Password-protected Excel files are not supported."
                )
    except zipfile.BadZipFile as exc:
        raise IngestError("invalid_workbook", "This file is not a valid XLSX workbook.") from exc


def _read_json(data: bytes) -> pd.DataFrame:
    try:
        raw = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IngestError(
            "invalid_json", "Could not parse JSON. Use UTF-8 tabular records."
        ) from exc

    if isinstance(raw, list) and all(isinstance(item, dict) for item in raw):
        if len(raw) > settings.max_rows:
            raise IngestError(
                "too_many_rows", f"The dataset exceeds the {settings.max_rows:,} row limit.", 413
            )
        column_count = len({key for item in raw for key in item})
        if column_count > settings.max_columns:
            raise IngestError(
                "too_many_columns",
                f"The dataset exceeds the {settings.max_columns} column limit.",
                413,
            )
        if len(raw) * column_count > settings.max_cells:
            raise IngestError(
                "too_many_cells",
                f"The dataset exceeds the {settings.max_cells:,} cell processing limit.",
                413,
            )
        if any(not _is_scalar_cell(value) for row in raw for value in row.values()):
            raise IngestError(
                "nested_json",
                "Nested JSON fields are not supported yet. Flatten them into columns first.",
            )
        return pd.DataFrame.from_records(raw)
    if isinstance(raw, dict) and raw and all(isinstance(value, list) for value in raw.values()):
        lengths = {len(value) for value in raw.values()}
        if len(raw) > settings.max_columns:
            raise IngestError(
                "too_many_columns",
                f"The dataset exceeds the {settings.max_columns} column limit.",
                413,
            )
        if lengths and max(lengths) > settings.max_rows:
            raise IngestError(
                "too_many_rows", f"The dataset exceeds the {settings.max_rows:,} row limit.", 413
            )
        if lengths and max(lengths) * len(raw) > settings.max_cells:
            raise IngestError(
                "too_many_cells",
                f"The dataset exceeds the {settings.max_cells:,} cell processing limit.",
                413,
            )
        if len(lengths) == 1:
            if any(not _is_scalar_cell(value) for values in raw.values() for value in values):
                raise IngestError(
                    "nested_json",
                    "Nested JSON fields are not supported yet. Flatten them into columns first.",
                )
            return pd.DataFrame(raw)
    raise IngestError(
        "unsupported_json_shape",
        "JSON must be an array of objects or an object whose values are equal-length arrays.",
    )


def _is_scalar_cell(value: object) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def load_dataframe(filename: str, data: bytes) -> pd.DataFrame:
    suffix = PurePath(filename).suffix.lower().lstrip(".")
    if suffix not in SUPPORTED_FORMATS:
        raise IngestError("unsupported_format", "Upload a CSV, XLS, XLSX, or JSON file.", 415)
    if not data:
        raise IngestError("empty_file", "The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise IngestError(
            "file_too_large",
            f"The file exceeds the {settings.max_upload_bytes // (1024 * 1024)} MiB limit.",
            413,
        )

    try:
        if suffix == "csv":
            text = data.decode("utf-8-sig")
            header = next(csv.reader(StringIO(text), strict=True), [])
            if not header:
                raise IngestError("no_columns", "The file contains no tabular columns.")
            if len(header) > settings.max_columns:
                raise IngestError(
                    "too_many_columns",
                    f"The dataset exceeds the {settings.max_columns} column limit.",
                    413,
                )
            row_limit = min(settings.max_rows, settings.max_cells // len(header))
            frame = pd.read_csv(BytesIO(data), encoding="utf-8-sig", nrows=row_limit + 1)
        elif suffix in {"xlsx", "xls"}:
            if suffix == "xlsx":
                _check_excel_archive(data)
            workbook = pd.ExcelFile(BytesIO(data))
            if not workbook.sheet_names:
                raise IngestError("empty_workbook", "The workbook has no worksheets.")
            columns = pd.read_excel(workbook, sheet_name=0, nrows=0).shape[1]
            if columns > settings.max_columns:
                raise IngestError(
                    "too_many_columns",
                    f"The dataset exceeds the {settings.max_columns} column limit.",
                    413,
                )
            if columns == 0:
                raise IngestError("no_columns", "The worksheet contains no tabular columns.")
            row_limit = min(settings.max_rows, settings.max_cells // columns)
            frame = pd.read_excel(workbook, sheet_name=0, nrows=row_limit + 1)
        else:
            frame = _read_json(data)
    except IngestError:
        raise
    except UnicodeDecodeError as exc:
        raise IngestError("invalid_encoding", "CSV must use UTF-8 encoding.") from exc
    except (ValueError, ImportError, zipfile.LargeZipFile) as exc:
        raise IngestError(
            "parse_error", "We could not read this file. Check its format and try again."
        ) from exc
    except Exception as exc:  # parser errors vary across formats and dependency versions
        raise IngestError(
            "parse_error", "We could not read this file. Check its format and try again."
        ) from exc

    if len(frame) > settings.max_rows:
        raise IngestError(
            "too_many_rows", f"The dataset exceeds the {settings.max_rows:,} row limit.", 413
        )
    if len(frame) * len(frame.columns) > settings.max_cells:
        raise IngestError(
            "too_many_cells",
            f"The dataset exceeds the {settings.max_cells:,} cell processing limit.",
            413,
        )
    if len(frame.columns) > settings.max_columns:
        raise IngestError(
            "too_many_columns", f"The dataset exceeds the {settings.max_columns} column limit.", 413
        )
    if len(frame.columns) == 0:
        raise IngestError("no_columns", "The file contains no tabular columns.")
    if not frame.columns.is_unique:
        frame.columns = _make_unique([str(column) for column in frame.columns])
    frame.columns = [
        str(column).strip() or f"column_{index + 1}" for index, column in enumerate(frame.columns)
    ]
    if not frame.columns.is_unique:
        frame.columns = _make_unique(list(frame.columns))
    return frame


def _make_unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    unique: list[str] = []
    for name in names:
        count = seen.get(name, 0)
        seen[name] = count + 1
        unique.append(name if count == 0 else f"{name}_{count + 1}")
    return unique
