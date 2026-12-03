from fastapi.testclient import TestClient

from app.api.datasets import clear_transient_datasets, get_transient_dataset
from app.auth import get_current_user_id
from app.main import app


def test_upload_and_cleaning_preview_flow() -> None:
    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/datasets/inspect",
            files={"file": ("shop.csv", b"sku,price\nA1,20\nA1,20\n", "text/csv")},
        )
        assert upload.status_code == 200
        dataset = upload.json()
        assert dataset["profile"]["duplicate_rows"] == 1
        assert dataset["profile"]["columns"][1]["inferred_type"] == "number"
        assert dataset["preview"][0]["sku"] == "A1"

        preview = client.post(
            f"/api/v1/datasets/{dataset['dataset_id']}/cleaning-preview",
            json={"drop_duplicate_rows": True},
        )
        assert preview.status_code == 200
        assert preview.json()["removed_duplicate_rows"] == 1
        assert preview.json()["before"]["row_count"] == 2
        assert preview.json()["after"]["row_count"] == 1

        eda = client.post("/api/v1/analyses/eda", json={"dataset_id": dataset["dataset_id"]})
        assert eda.status_code == 200
        assert eda.json()["numeric_summaries"][0]["mean"] == 20
        assert eda.json()["charts"][0]["values"] == [2]

        cleaned = client.post(
            f"/api/v1/datasets/{dataset['dataset_id']}/clean",
            json={"drop_duplicate_rows": True},
        )
        assert cleaned.status_code == 200
        assert cleaned.json()["profile"]["row_count"] == 1


def test_upload_errors_are_structured_and_safe() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/datasets/inspect",
            files={"file": ("data.exe", b"not a dataset", "application/octet-stream")},
        )
        assert response.status_code == 415
        assert response.json()["detail"]["code"] == "unsupported_format"
        assert "Traceback" not in response.text


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_ml_analysis_endpoint_runs_against_uploaded_dataset() -> None:
    rows = "units,revenue\n" + "".join(f"{value},{value * 9 + 4}\n" for value in range(1, 61))
    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/datasets/inspect",
            files={"file": ("sales.csv", rows.encode(), "text/csv")},
        )
        assert upload.status_code == 200
        result = client.post(
            "/api/v1/analyses/ml",
            json={"dataset_id": upload.json()["dataset_id"], "task": "regression", "target": "revenue"},
        )
        assert result.status_code == 200
        assert result.json()["status"] == "complete"
        assert result.json()["metrics"]["mae"] >= 0


def test_explanation_endpoint_returns_offline_evidence_without_provider() -> None:
    rows = "sales\n" + "".join(f"{value}\n" for value in range(1, 13))
    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/datasets/inspect",
            files={"file": ("sales.csv", rows.encode(), "text/csv")},
        )
        result = client.post(
            "/api/v1/analyses/explain",
            json={"dataset_id": upload.json()["dataset_id"], "provider": "offline"},
        )
        assert result.status_code == 200
        assert result.json()["status"] == "complete"
        assert result.json()["provider"] == "offline"
        assert result.json()["evidence"]


def test_transient_dataset_ids_are_scoped_to_verified_user() -> None:
    current_user = {"id": "user-a"}
    app.dependency_overrides[get_current_user_id] = lambda: current_user["id"]
    try:
        with TestClient(app) as client:
            upload = client.post(
                "/api/v1/datasets/inspect",
                files={"file": ("scoped.csv", b"value\n1\n2\n", "text/csv")},
            )
            dataset_id = upload.json()["dataset_id"]
            assert get_transient_dataset(dataset_id, "user-a").owner_id == "user-a"
            current_user["id"] = "user-b"
            denied = client.post(
                "/api/v1/analyses/eda",
                json={"dataset_id": dataset_id},
            )
            assert denied.status_code == 404
    finally:
        app.dependency_overrides.clear()
        clear_transient_datasets()
