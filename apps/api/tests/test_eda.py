import pandas as pd
import pytest

from app.analytics.eda import analyze_frame


def test_eda_summaries_charts_and_findings_are_computed_from_frame() -> None:
    frame = pd.DataFrame(
        {
            "revenue": list(range(1, 11)),
            "units": list(range(10, 0, -1)),
            "channel": ["web"] * 8 + ["store"] * 2,
            "order_date": [f"2026-01-{day:02d}" for day in range(1, 11)],
        }
    )

    result = analyze_frame("dataset-test", frame)

    assert result.profile.row_count == 10
    assert result.numeric_summaries[0].mean == 5.5
    assert result.numeric_summaries[0].median == 5.5
    assert result.numeric_summaries[0].minimum == 1
    assert result.numeric_summaries[0].maximum == 10
    assert result.categorical_summaries[0].top_values[0].value == "web"
    assert result.categorical_summaries[0].top_values[0].percent == 80
    assert len(result.date_ranges) == 1
    assert result.date_ranges[0].valid_count == 10
    assert result.associations[0].spearman_rho == pytest.approx(-1)
    assert len(result.charts) == 3
    assert any("associated" in finding.title for finding in result.findings)
    assert any("concentrated" in finding.title for finding in result.findings)


def test_eda_handles_empty_frame_with_explanation() -> None:
    result = analyze_frame("empty-dataset", pd.DataFrame(columns=["sales"]))
    assert result.profile.row_count == 0
    assert result.numeric_summaries == []
    assert result.findings[0].title == "No records to analyze"
