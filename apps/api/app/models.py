from typing import Any, Literal

from pydantic import BaseModel, Field


class ColumnProfile(BaseModel):
    name: str
    inferred_type: Literal["number", "boolean", "datetime", "categorical", "text", "empty"]
    null_count: int
    null_percent: float
    unique_count: int
    sample_values: list[Any] = Field(default_factory=list)
    likely_identifier: bool = False
    constant: bool = False


class DatasetProfile(BaseModel):
    row_count: int
    column_count: int
    duplicate_rows: int
    columns: list[ColumnProfile]


class DatasetInspection(BaseModel):
    dataset_id: str
    filename: str
    format: str
    profile: DatasetProfile
    preview: list[dict[str, Any]]
    expires_in_seconds: int


class CleaningOptions(BaseModel):
    drop_duplicate_rows: bool = False
    drop_empty_rows: bool = False
    trim_strings: bool = False


class CleaningPreview(BaseModel):
    before: DatasetProfile
    after: DatasetProfile
    removed_duplicate_rows: int
    removed_empty_rows: int
    trimmed_cells: int
    preview: list[dict[str, Any]]


class EDARequest(BaseModel):
    dataset_id: str


class NumericSummary(BaseModel):
    field: str
    count: int
    invalid_count: int
    mean: float
    median: float
    standard_deviation: float
    minimum: float
    first_quartile: float
    third_quartile: float
    maximum: float
    outlier_count: int


class CategoryFrequency(BaseModel):
    value: str
    count: int
    percent: float


class CategoricalSummary(BaseModel):
    field: str
    count: int
    distinct_count: int
    top_values: list[CategoryFrequency]


class DateRange(BaseModel):
    field: str
    valid_count: int
    start: str
    end: str


class Association(BaseModel):
    left_field: str
    right_field: str
    spearman_rho: float
    complete_rows: int


class EDAChart(BaseModel):
    chart_id: str
    field: str
    title: str
    chart_type: Literal["bar"]
    labels: list[str]
    values: list[int]


class Finding(BaseModel):
    evidence_id: str
    kind: Literal["quality", "distribution", "association"]
    title: str
    explanation: str
    severity: Literal["info", "notice", "attention"]


class EDAResult(BaseModel):
    dataset_id: str
    profile: DatasetProfile
    numeric_summaries: list[NumericSummary]
    categorical_summaries: list[CategoricalSummary]
    date_ranges: list[DateRange]
    associations: list[Association]
    charts: list[EDAChart]
    findings: list[Finding]


class MLAnalysisRequest(BaseModel):
    dataset_id: str
    task: Literal["classification", "regression", "clustering", "anomaly", "forecast"]
    target: str | None = None
    date_column: str | None = None
    horizon: int = Field(default=7, ge=1, le=90)


class MLResult(BaseModel):
    dataset_id: str
    task: str
    status: Literal["complete", "unsupported"]
    summary: str
    rationale: list[str]
    metrics: dict[str, float] = Field(default_factory=dict)
    baseline_metrics: dict[str, float] = Field(default_factory=dict)
    selected_model: str | None = None
    row_count: int
    feature_count: int = 0
    seed: int = 42
    details: dict[str, Any] = Field(default_factory=dict)


class ExplainRequest(BaseModel):
    dataset_id: str
    analysis: Literal["eda", "ml"] = "eda"
    task: Literal["classification", "regression", "clustering", "anomaly", "forecast"] | None = None
    target: str | None = None
    date_column: str | None = None
    horizon: int = Field(default=7, ge=1, le=90)
    provider: Literal["offline", "ollama", "gemini"] = "offline"
    external_data_consent: bool = False


class InsightClaim(BaseModel):
    evidence_ids: list[str]
    observation: str
    recommendation: str


class InsightResult(BaseModel):
    provider: Literal["offline", "ollama", "gemini"]
    status: Literal["complete", "fallback"]
    summary: str
    claims: list[InsightClaim]
    evidence: list[dict[str, Any]]
    notice: str | None = None
