from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import linregress
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    silhouette_score,
)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.inspection import permutation_importance
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier, DummyRegressor

from app.analytics.profile import profile_frame
from app.models import MLAnalysisRequest, MLResult

SEED = 42
MAX_MODEL_ROWS = 100_000
MAX_FEATURES = 40


def _named_identifier(name: str) -> bool:
    normalized = name.strip().lower().replace(" ", "_")
    tokens = {"id", "uuid", "sku", "order_id", "customer_id", "user_id", "transaction_id"}
    return normalized in tokens or normalized.endswith(("_id", "_key", "_uuid"))


def _unsupported(request: MLAnalysisRequest, frame: pd.DataFrame, reason: str) -> MLResult:
    return MLResult(
        dataset_id=request.dataset_id,
        task=request.task,
        status="unsupported",
        summary=reason,
        rationale=[reason],
        row_count=len(frame),
    )


def _prep(features: pd.DataFrame) -> tuple[ColumnTransformer, list[str], list[str]]:
    numeric = [name for name in features if pd.api.types.is_numeric_dtype(features[name])]
    categorical = [name for name in features if name not in numeric]
    transform = ColumnTransformer(
        [
            ("numeric", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), numeric),
            ("categorical", Pipeline([("impute", SimpleImputer(strategy="most_frequent")), ("encode", OneHotEncoder(handle_unknown="ignore", max_categories=50))]), categorical),
        ],
        remainder="drop",
    )
    return transform, numeric, categorical


def _features(frame: pd.DataFrame, target: str) -> tuple[pd.DataFrame, list[str]]:
    profile = profile_frame(frame)
    excluded = {target}
    excluded.update(column.name for column in profile.columns if column.constant or _named_identifier(column.name))
    features = frame.drop(columns=list(excluded & set(frame.columns))).copy()
    features = features.drop(columns=[c for c in features if profile_frame(features[[c]]).columns[0].inferred_type in {"datetime", "empty"}], errors="ignore")
    features = features.iloc[:, :MAX_FEATURES]
    for column in features.select_dtypes(include=["object", "string"]).columns:
        features[column] = features[column].astype("string").str.slice(0, 200)
    return features, list(excluded)


def _supervised(request: MLAnalysisRequest, frame: pd.DataFrame, task: str) -> MLResult:
    target = request.target
    if not target or target not in frame.columns:
        return _unsupported(request, frame, "Choose an existing target column to predict.")
    data = frame.loc[frame[target].notna()].copy()
    if len(data) < 30:
        return _unsupported(request, frame, "At least 30 non-empty target rows are required for a useful holdout evaluation.")
    features, excluded = _features(data, target)
    if features.empty:
        return _unsupported(request, frame, "No eligible predictor fields remain after excluding the target, identifiers, dates, and constant fields.")
    y = data[target]
    if task == "classification":
        y = y.astype(str)
        counts = y.value_counts()
        if len(counts) < 2 or counts.min() < 2:
            return _unsupported(request, frame, "Classification needs at least two target classes with two or more rows in each class.")
        stratify = y if counts.min() >= 2 else None
        test_size = max(0.2, len(counts) / len(y))
        if int(math.ceil(test_size * len(y))) < len(counts):
            test_size = len(counts) / len(y)
    else:
        y = pd.to_numeric(y, errors="coerce")
        valid = y.notna() & np.isfinite(y)
        features, y = features.loc[valid], y.loc[valid]
        if len(y) < 30 or y.nunique() < 2:
            return _unsupported(request, frame, "Regression needs at least 30 valid target rows with variation.")
        stratify = None
        test_size = 0.2
    if len(features) > MAX_MODEL_ROWS:
        return _unsupported(request, frame, f"Modeling is capped at {MAX_MODEL_ROWS:,} rows for this in-memory MVP. Filter the dataset before analysis.")
    x_train, x_test, y_train, y_test = train_test_split(
        features, y, test_size=test_size, random_state=SEED, stratify=stratify
    )
    prep, numeric, categorical = _prep(x_train)
    if task == "classification":
        candidates: list[tuple[str, Any]] = [
            ("Logistic regression", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED)),
            ("Random forest", RandomForestClassifier(n_estimators=160, min_samples_leaf=2, random_state=SEED, n_jobs=1)),
        ]
        baseline = DummyClassifier(strategy="most_frequent")
        scoring = "f1_macro"
    else:
        candidates = [
            ("Ridge regression", Ridge(alpha=1.0)),
            ("Random forest", RandomForestRegressor(n_estimators=160, min_samples_leaf=2, random_state=SEED, n_jobs=1)),
        ]
        baseline = DummyRegressor(strategy="mean")
        scoring = "neg_mean_absolute_error"

    folds = min(5, int(y_train.value_counts().min()) if task == "classification" else len(y_train) // 10)
    folds = max(2, folds)
    scored: list[tuple[float, str, Any]] = []
    for name, estimator in candidates:
        pipeline = Pipeline([("prep", prep), ("model", estimator)])
        scores = cross_val_score(pipeline, x_train, y_train, cv=folds, scoring=scoring, n_jobs=1)
        score = float(np.mean(scores))
        # Classification maximizes F1; regression uses negated MAE.
        scored.append((score, name, estimator))
    _, model_name, estimator = max(scored, key=lambda row: row[0])
    model = Pipeline([("prep", prep), ("model", estimator)])
    baseline_pipe = Pipeline([("prep", prep), ("model", baseline)])
    model.fit(x_train, y_train)
    baseline_pipe.fit(x_train, y_train)
    prediction = model.predict(x_test)
    baseline_prediction = baseline_pipe.predict(x_test)
    if task == "classification":
        metrics = {
            "accuracy": float(accuracy_score(y_test, prediction)),
            "balanced_accuracy": float(balanced_accuracy_score(y_test, prediction)),
            "macro_f1": float(f1_score(y_test, prediction, average="macro", zero_division=0)),
        }
        baseline_metrics = {
            "accuracy": float(accuracy_score(y_test, baseline_prediction)),
            "balanced_accuracy": float(balanced_accuracy_score(y_test, baseline_prediction)),
            "macro_f1": float(f1_score(y_test, baseline_prediction, average="macro", zero_division=0)),
        }
        details = {"classes": sorted(map(str, y.unique()))[:50], "test_rows": len(y_test), "cv_folds": folds, "class_counts": {str(k): int(v) for k, v in y.value_counts().items()}, "excluded_fields": excluded}
        metric_name = "macro_f1"
        improved = metrics[metric_name] > baseline_metrics[metric_name]
        importance_scoring = "f1_macro"
    else:
        metrics = {"mae": float(mean_absolute_error(y_test, prediction)), "rmse": float(np.sqrt(mean_squared_error(y_test, prediction))), "r2": float(r2_score(y_test, prediction))}
        baseline_metrics = {"mae": float(mean_absolute_error(y_test, baseline_prediction)), "rmse": float(np.sqrt(mean_squared_error(y_test, baseline_prediction))), "r2": float(r2_score(y_test, baseline_prediction))}
        details = {"test_rows": len(y_test), "cv_folds": folds, "excluded_fields": excluded}
        improved = metrics["mae"] < baseline_metrics["mae"]
        importance_scoring = "neg_mean_absolute_error"
    explain_size = min(2000, len(x_test))
    explanation = permutation_importance(
        model, x_test.iloc[:explain_size], y_test.iloc[:explain_size],
        scoring=importance_scoring, n_repeats=3, random_state=SEED, n_jobs=1,
    )
    details["permutation_importance"] = sorted(
        [
            {"field": str(field), "score_change": float(change)}
            for field, change in zip(x_test.columns, explanation.importances_mean)
        ],
        key=lambda item: abs(item["score_change"]), reverse=True,
    )[:10]
    details["explanation_rows"] = explain_size
    return MLResult(
        dataset_id=request.dataset_id, task=task, status="complete",
        summary=(f"{model_name} outperformed the simple baseline on the held-out rows." if improved else f"{model_name} did not beat the simple baseline on the held-out rows; treat its predictions cautiously."),
        rationale=[f"Selected {task} because a target column was provided.", f"Compared two candidate models using {folds}-fold cross-validation on training rows only.", "Preprocessing was fitted inside each cross-validation fold; the final test split was not used for model selection."],
        metrics=metrics, baseline_metrics=baseline_metrics, selected_model=model_name,
        row_count=len(y), feature_count=features.shape[1], seed=SEED, details=details,
    )


def _unsupervised(request: MLAnalysisRequest, frame: pd.DataFrame, task: str) -> MLResult:
    profile = profile_frame(frame)
    eligible = [c.name for c in profile.columns if c.inferred_type == "number" and not _named_identifier(c.name) and not c.constant]
    if not eligible or len(frame) < 10:
        return _unsupported(request, frame, "This task needs at least 10 rows and one varying numeric field that is not an identifier.")
    data = frame[eligible].replace([np.inf, -np.inf], np.nan).copy()
    data = data.loc[data.notna().any(axis=1)]
    if len(data) > MAX_MODEL_ROWS:
        data = data.sample(MAX_MODEL_ROWS, random_state=SEED)
    prep, _, _ = _prep(data)
    matrix = prep.fit_transform(data)
    if hasattr(matrix, "toarray"):
        matrix = matrix.toarray()
    if task == "clustering":
        if len(data) < 12:
            return _unsupported(request, frame, "Clustering needs at least 12 complete numeric rows to compare useful groups.")
        best: tuple[float, int, np.ndarray] | None = None
        for k in range(2, min(6, len(data) - 1) + 1):
            labels = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(matrix)
            score = float(silhouette_score(matrix, labels, sample_size=min(5000, len(matrix)), random_state=SEED))
            if best is None or score > best[0]:
                best = score, k, labels
        assert best is not None
        score, k, labels = best
        counts = np.bincount(labels, minlength=k)
        return MLResult(dataset_id=request.dataset_id, task=task, status="complete", summary=f"The strongest tested grouping used {k} clusters (silhouette {score:.2f}); clusters are exploratory segments, not known customer types.", rationale=["Used varying numeric fields and excluded likely identifiers.", "Compared K-means solutions from 2 to 6 groups using silhouette score.", "Imputation and scaling were fit only for this unsupervised analysis."], metrics={"silhouette": score}, selected_model="K-means", row_count=len(data), feature_count=len(eligible), seed=SEED, details={"clusters": k, "cluster_sizes": [int(v) for v in counts], "fields": eligible})
    model = IsolationForest(contamination="auto", random_state=SEED, n_estimators=200, n_jobs=1)
    labels = model.fit_predict(matrix)
    scores = -model.score_samples(matrix)
    anomaly_count = int(np.sum(labels == -1))
    order = np.argsort(scores)[::-1][:min(20, anomaly_count)]
    original_rows = data.index.to_numpy()[order]
    return MLResult(dataset_id=request.dataset_id, task=task, status="complete", summary=f"Isolation Forest flagged {anomaly_count:,} rows as unusual relative to this dataset. Flags are review candidates, not confirmed errors.", rationale=["Used varying numeric fields and excluded likely identifiers.", "Isolation Forest detects rows that are easier to separate; it does not establish fraud or data errors."], metrics={"flagged_rows": float(anomaly_count), "flagged_percent": float(anomaly_count / len(data) * 100)}, selected_model="Isolation Forest", row_count=len(data), feature_count=len(eligible), seed=SEED, details={"fields": eligible, "highest_scoring_row_indices": [int(i) for i in original_rows], "score_method": "higher values indicate more unusual records"})


def _forecast(request: MLAnalysisRequest, frame: pd.DataFrame) -> MLResult:
    if not request.target or request.target not in frame.columns or not request.date_column or request.date_column not in frame.columns:
        return _unsupported(request, frame, "Choose an existing numeric value column and date column for forecasting.")
    dates = pd.to_datetime(frame[request.date_column], errors="coerce", utc=True)
    values = pd.to_numeric(frame[request.target], errors="coerce")
    data = pd.DataFrame({"date": dates, "value": values}).dropna().groupby("date", as_index=False)["value"].sum().sort_values("date")
    if len(data) < 12:
        return _unsupported(request, frame, "Forecasting needs at least 12 valid time points after aggregating duplicate dates.")
    y = data["value"].to_numpy(dtype=float)
    split = max(8, int(len(y) * 0.8))
    if len(y) - split < 2:
        split = len(y) - 2
    train, test = y[:split], y[split:]
    slope, intercept, *_ = linregress(np.arange(len(train)), train)
    predicted = intercept + slope * np.arange(len(train), len(y))
    naive = np.repeat(train[-1], len(test))
    mae = float(mean_absolute_error(test, predicted))
    naive_mae = float(mean_absolute_error(test, naive))
    # Refit the selected simple trend on all observations and extend at observed cadence.
    full_slope, full_intercept, *_ = linregress(np.arange(len(y)), y)
    cadence = data["date"].diff().dropna().median()
    cadence_days = max(1, int(cadence.total_seconds() // 86400)) if pd.notna(cadence) else 1
    future_dates = [data["date"].max() + pd.Timedelta(days=cadence_days * step) for step in range(1, request.horizon + 1)]
    future_values = [float(full_intercept + full_slope * (len(y) + step - 1)) for step in range(1, request.horizon + 1)]
    return MLResult(dataset_id=request.dataset_id, task="forecast", status="complete", summary=("Linear trend beat the last-value baseline on the chronological holdout." if mae < naive_mae else "Linear trend did not beat the last-value baseline on the chronological holdout; forecasts are especially uncertain."), rationale=["Grouped duplicate dates by summing the selected numeric value.", "Held out the latest 20% of time points; no future rows entered fitting.", "Compared a linear trend against carrying forward the last observed value."], metrics={"holdout_mae": mae}, baseline_metrics={"holdout_mae": naive_mae}, selected_model="Linear trend", row_count=len(data), feature_count=1, seed=SEED, details={"date_column": request.date_column, "target": request.target, "frequency_days": cadence_days, "holdout_rows": len(test), "forecast": [{"date": d.isoformat(), "value": v} for d, v in zip(future_dates, future_values)], "limitation": "This MVP forecasts a straight-line trend and does not model seasonality or confidence intervals."})


def analyze_ml(request: MLAnalysisRequest, frame: pd.DataFrame) -> MLResult:
    if request.task in {"classification", "regression"}:
        return _supervised(request, frame, request.task)
    if request.task in {"clustering", "anomaly"}:
        return _unsupervised(request, frame, request.task)
    return _forecast(request, frame)
