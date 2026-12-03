import numpy as np
import pandas as pd

from app.analytics.ml import analyze_ml
from app.models import MLAnalysisRequest


def test_classification_uses_holdout_and_pipeline_preprocessing() -> None:
    frame = pd.DataFrame({"customer_id": range(120), "spend": np.tile([10, 20, 30, 40], 30), "channel": np.tile(["web", "store"], 60), "converted": np.tile([0, 1], 60)})
    result = analyze_ml(MLAnalysisRequest(dataset_id="d", task="classification", target="converted"), frame)
    assert result.status == "complete"
    assert result.selected_model in {"Logistic regression", "Random forest"}
    assert "macro_f1" in result.metrics
    assert result.details["test_rows"] > 0
    assert any("not used for model selection" in item for item in result.rationale)


def test_regression_returns_real_metrics_and_baseline() -> None:
    frame = pd.DataFrame({"units": range(80), "price": np.arange(80) * 2.0, "revenue": np.arange(80) * 10.0 + 4})
    result = analyze_ml(MLAnalysisRequest(dataset_id="d", task="regression", target="revenue"), frame)
    assert result.status == "complete"
    assert result.metrics["mae"] >= 0
    assert result.baseline_metrics["mae"] >= 0


def test_clustering_anomaly_and_forecasting_compute_results() -> None:
    rng = np.random.default_rng(9)
    groups = np.r_[rng.normal(0, 0.2, (30, 2)), rng.normal(5, 0.2, (30, 2))]
    frame = pd.DataFrame({"x": groups[:, 0], "y": groups[:, 1]})
    cluster = analyze_ml(MLAnalysisRequest(dataset_id="d", task="clustering"), frame)
    anomaly = analyze_ml(MLAnalysisRequest(dataset_id="d", task="anomaly"), frame)
    assert cluster.status == "complete" and cluster.metrics["silhouette"] > 0.5
    assert anomaly.status == "complete" and anomaly.metrics["flagged_rows"] >= 0

    series = pd.DataFrame({"date": pd.date_range("2025-01-01", periods=30), "sales": np.arange(30) * 3.0 + 12})
    forecast = analyze_ml(MLAnalysisRequest(dataset_id="d", task="forecast", target="sales", date_column="date", horizon=5), series)
    assert forecast.status == "complete"
    assert len(forecast.details["forecast"]) == 5
    assert forecast.metrics["holdout_mae"] >= 0


def test_planner_explains_unsupported_target_and_small_data() -> None:
    frame = pd.DataFrame({"x": [1, 2, 3], "y": [1, 2, 3]})
    missing = analyze_ml(MLAnalysisRequest(dataset_id="d", task="regression", target="absent"), frame)
    small = analyze_ml(MLAnalysisRequest(dataset_id="d", task="classification", target="y"), frame)
    assert missing.status == "unsupported" and "existing target" in missing.summary
    assert small.status == "unsupported" and "30" in small.summary
