from io import BytesIO
from types import SimpleNamespace

import pandas as pd
import pytest

from app.analytics import ingest
from app.analytics.ingest import IngestError, load_dataframe
from app.analytics.profile import profile_frame
from app.api.datasets import _cleaned
from app.models import CleaningOptions


def test_csv_profile_counts_nulls_duplicates_and_identifiers() -> None:
    frame = load_dataframe(
        "sales.csv",
        b"order_id,amount,region\n1001,20.5,North\n1002,,South\n1002,,South\n",
    )

    profile = profile_frame(frame)

    assert profile.row_count == 3
    assert profile.column_count == 3
    assert profile.duplicate_rows == 1
    assert profile.columns[0].likely_identifier is True
    assert profile.columns[1].null_count == 2
    assert profile.columns[1].inferred_type == "number"


def test_json_table_and_cleaning_preview_do_not_mutate_original() -> None:
    frame = load_dataframe(
        "records.json",
        b'[{"id":1,"name":" Alpha "},{"id":1,"name":" Alpha "},{"id":null,"name":null}]',
    )
    cleaned, duplicates, empty_rows, trimmed = _cleaned(
        frame,
        CleaningOptions(drop_duplicate_rows=True, drop_empty_rows=True, trim_strings=True),
    )

    assert len(frame) == 3
    assert len(cleaned) == 1
    assert (duplicates, empty_rows, trimmed) == (1, 1, 1)
    assert cleaned.iloc[0]["name"] == "Alpha"


def test_xlsx_is_read_without_writing_the_upload() -> None:
    output = BytesIO()
    pd.DataFrame({"sku": ["A1", "B2"], "quantity": [2, 5]}).to_excel(output, index=False)
    frame = load_dataframe("stock.xlsx", output.getvalue())

    assert frame.to_dict(orient="records") == [
        {"sku": "A1", "quantity": 2},
        {"sku": "B2", "quantity": 5},
    ]


def test_rejects_nested_json_and_unknown_extension() -> None:
    with pytest.raises(IngestError, match="Nested JSON"):
        load_dataframe("nested.json", b'[{"id":1,"detail":{"price":2}}]')
    with pytest.raises(IngestError) as error:
        load_dataframe("data.parquet", b"content")
    assert error.value.code == "unsupported_format"
    assert error.value.status_code == 415


def test_duplicate_column_names_are_made_unique() -> None:
    frame = load_dataframe("duplicate.csv", b"city,city\nRome,Paris\n")
    assert len(frame.columns) == 2
    assert len(set(frame.columns)) == 2


def test_enforces_row_and_cell_limits_before_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ingest,
        "settings",
        SimpleNamespace(max_upload_bytes=1024, max_rows=2, max_columns=5, max_cells=100),
    )
    with pytest.raises(IngestError) as error:
        load_dataframe("large.csv", b"a,b\n1,2\n3,4\n5,6\n")
    assert error.value.code == "too_many_rows"

    monkeypatch.setattr(
        ingest,
        "settings",
        SimpleNamespace(max_upload_bytes=1024, max_rows=10, max_columns=5, max_cells=4),
    )
    with pytest.raises(IngestError) as error:
        load_dataframe("wide.csv", b"a,b\n1,2\n3,4\n5,6\n")
    assert error.value.code == "too_many_cells"
