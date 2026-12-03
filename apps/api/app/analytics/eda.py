from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from app.analytics.profile import json_safe, profile_frame
from app.models import (
    Association,
    CategoricalSummary,
    CategoryFrequency,
    DateRange,
    EDAChart,
    EDAResult,
    Finding,
    NumericSummary,
)

MAX_NUMERIC_CHARTS = 4
MAX_CATEGORY_CHARTS = 4
MAX_ASSOCIATION_FIELDS = 12
MAX_CORRELATIONS = 8


def _finite_numeric(series: pd.Series) -> tuple[np.ndarray, int]:
    converted = pd.to_numeric(series, errors="coerce")
    values = converted.to_numpy(dtype=float, na_value=np.nan)
    finite_mask = np.isfinite(values)
    invalid_count = int((series.notna().to_numpy() & ~finite_mask).sum())
    return values[finite_mask], invalid_count


def _numeric_summary(field: str, series: pd.Series) -> NumericSummary | None:
    values, invalid_count = _finite_numeric(series)
    if not len(values):
        return None
    q1, median, q3 = np.quantile(values, [0.25, 0.5, 0.75])
    iqr = q3 - q1
    outliers = int(((values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)).sum()) if iqr else 0
    return NumericSummary(
        field=field,
        count=int(len(values)),
        invalid_count=invalid_count,
        mean=float(np.mean(values)),
        median=float(median),
        standard_deviation=float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
        minimum=float(np.min(values)),
        first_quartile=float(q1),
        third_quartile=float(q3),
        maximum=float(np.max(values)),
        outlier_count=outliers,
    )


def _numeric_chart(field: str, values: np.ndarray) -> EDAChart | None:
    if not len(values):
        return None
    if np.ptp(values) == 0:
        return EDAChart(
            chart_id=f"distribution:{field}",
            field=field,
            title=f"{field} distribution",
            chart_type="bar",
            labels=[f"{values[0]:.4g}"],
            values=[int(len(values))],
        )
    bins = min(24, max(1, int(math.ceil(math.sqrt(len(values))))))
    counts, edges = np.histogram(values, bins=bins)
    labels = [f"{edges[index]:.4g}–{edges[index + 1]:.4g}" for index in range(len(counts))]
    return EDAChart(
        chart_id=f"distribution:{field}",
        field=field,
        title=f"{field} distribution",
        chart_type="bar",
        labels=labels,
        values=[int(count) for count in counts],
    )


def _category_chart(field: str, counts: pd.Series) -> EDAChart | None:
    if counts.empty:
        return None
    labels = [str(value)[:48] for value in counts.index]
    return EDAChart(
        chart_id=f"category:{field}",
        field=field,
        title=f"Most common {field}",
        chart_type="bar",
        labels=labels,
        values=[int(value) for value in counts.values],
    )


def analyze_frame(dataset_id: str, frame: pd.DataFrame) -> EDAResult:
    profile = profile_frame(frame)
    profile_types = {column.name: column.inferred_type for column in profile.columns}
    numeric_summaries: list[NumericSummary] = []
    categorical_summaries: list[CategoricalSummary] = []
    date_ranges: list[DateRange] = []
    charts: list[EDAChart] = []
    findings: list[Finding] = []

    if profile.row_count == 0:
        findings.append(
            Finding(
                evidence_id="e1",
                kind="quality",
                title="No records to analyze",
                explanation="This dataset has columns but no data rows. Add records to generate statistical summaries.",
                severity="attention",
            )
        )

    missing_cells = sum(column.null_count for column in profile.columns)
    fields_with_missing = sum(column.null_count > 0 for column in profile.columns)
    if missing_cells:
        findings.append(
            Finding(
                evidence_id=f"e{len(findings) + 1}",
                kind="quality",
                title="Some values are missing",
                explanation=f"{missing_cells:,} cells are blank or null across {fields_with_missing} fields. Review missingness before comparing segments or training a model.",
                severity="attention" if fields_with_missing > 0 else "info",
            )
        )
    if profile.duplicate_rows:
        findings.append(
            Finding(
                evidence_id=f"e{len(findings) + 1}",
                kind="quality",
                title="Identical rows are present",
                explanation=f"{profile.duplicate_rows:,} rows exactly match another row across all fields. Confirm whether these are repeated transactions or accidental duplicates.",
                severity="notice",
            )
        )

    numeric_columns = [
        column.name for column in profile.columns if profile_types[column.name] == "number"
    ]
    numeric_values: dict[str, np.ndarray] = {}
    for field in numeric_columns:
        values, invalid_count = _finite_numeric(frame[field])
        numeric_values[field] = values
        summary = _numeric_summary(field, frame[field])
        if summary is not None:
            numeric_summaries.append(summary)
            if summary.invalid_count:
                findings.append(
                    Finding(
                        evidence_id=f"e{len(findings) + 1}",
                        kind="quality",
                        title=f"Non-finite values in {field}",
                        explanation=f"{summary.invalid_count:,} values in {field} could not be used as finite numbers. Check for text placeholders or infinite values.",
                        severity="notice",
                    )
                )
            if (
                summary.count >= 10
                and summary.outlier_count >= 3
                and summary.outlier_count / summary.count >= 0.05
            ):
                findings.append(
                    Finding(
                        evidence_id=f"e{len(findings) + 1}",
                        kind="distribution",
                        title=f"Review unusual values in {field}",
                        explanation=f"{summary.outlier_count:,} values fall beyond the 1.5×IQR range in {field}. This flags unusual values for review; it does not mean they are errors.",
                        severity="notice",
                    )
                )
        if len(charts) < MAX_NUMERIC_CHARTS:
            chart = _numeric_chart(field, values)
            if chart:
                charts.append(chart)

    for column in profile.columns:
        if profile_types[column.name] == "categorical":
            series = frame[column.name].dropna()
            counts = series.value_counts(dropna=True).head(8)
            total = int(series.shape[0])
            categorical_summaries.append(
                CategoricalSummary(
                    field=column.name,
                    count=total,
                    distinct_count=column.unique_count,
                    top_values=[
                        CategoryFrequency(
                            value=str(json_safe(value))[:160],
                            count=int(count),
                            percent=round(float(count / total * 100), 2) if total else 0.0,
                        )
                        for value, count in counts.items()
                    ],
                )
            )
            if len(charts) < MAX_NUMERIC_CHARTS + MAX_CATEGORY_CHARTS:
                chart = _category_chart(column.name, counts)
                if chart:
                    charts.append(chart)
            if len(counts) > 1 and total and int(counts.iloc[0]) / total >= 0.6:
                findings.append(
                    Finding(
                        evidence_id=f"e{len(findings) + 1}",
                        kind="distribution",
                        title=f"{column.name} is concentrated in one value",
                        explanation=f"{str(counts.index[0])[:80]} accounts for {counts.iloc[0] / total:.0%} of non-empty {column.name} records. Check whether this mix is expected for your business.",
                        severity="info",
                    )
                )

    for column in profile.columns:
        if profile_types[column.name] == "datetime":
            dates = pd.to_datetime(frame[column.name], errors="coerce", utc=True).dropna()
            if len(dates):
                date_ranges.append(
                    DateRange(
                        field=column.name,
                        valid_count=int(len(dates)),
                        start=dates.min().isoformat(),
                        end=dates.max().isoformat(),
                    )
                )

    associations: list[Association] = []
    association_fields = [
        field for field, values in numeric_values.items() if len(values) >= 3 and np.ptp(values) > 0
    ][:MAX_ASSOCIATION_FIELDS]
    for left_index, left_field in enumerate(association_fields):
        for right_field in association_fields[left_index + 1 :]:
            pair = pd.DataFrame(
                {
                    "left": pd.to_numeric(frame[left_field], errors="coerce"),
                    "right": pd.to_numeric(frame[right_field], errors="coerce"),
                }
            )
            pair = pair.replace([np.inf, -np.inf], np.nan).dropna()
            if len(pair) < 3 or pair["left"].nunique() < 2 or pair["right"].nunique() < 2:
                continue
            rho = float(spearmanr(pair["left"], pair["right"]).statistic)
            if math.isfinite(rho):
                associations.append(
                    Association(
                        left_field=left_field,
                        right_field=right_field,
                        spearman_rho=rho,
                        complete_rows=int(len(pair)),
                    )
                )
    associations.sort(key=lambda item: abs(item.spearman_rho), reverse=True)
    associations = associations[:MAX_CORRELATIONS]
    for association in associations:
        if abs(association.spearman_rho) >= 0.75:
            direction = (
                "move together" if association.spearman_rho > 0 else "move in opposite directions"
            )
            findings.append(
                Finding(
                    evidence_id=f"e{len(findings) + 1}",
                    kind="association",
                    title=f"{association.left_field} and {association.right_field} are associated",
                    explanation=f"Their Spearman rank correlation is {association.spearman_rho:.2f} across {association.complete_rows:,} complete rows; the fields tend to {direction}. Association does not establish causation.",
                    severity="info",
                )
            )

    return EDAResult(
        dataset_id=dataset_id,
        profile=profile,
        numeric_summaries=numeric_summaries,
        categorical_summaries=categorical_summaries,
        date_ranges=date_ranges,
        associations=associations,
        charts=charts,
        findings=findings[:12],
    )
