import pandas as pd
from dataclasses import replace

from app.analytics.eda import analyze_frame
from app.models import ExplainRequest
from app.services import insights


def _frame() -> pd.DataFrame:
    return pd.DataFrame({"sales": range(1, 11), "channel": ["web"] * 8 + ["store"] * 2})


def test_offline_insights_use_only_computed_evidence() -> None:
    response = insights.explain(ExplainRequest(dataset_id="d"), _frame())
    assert response.provider == "offline"
    assert response.status == "complete"
    assert response.evidence
    assert all(claim.evidence_ids[0] in {item["id"] for item in response.evidence} for claim in response.claims)


def test_external_provider_without_consent_never_sends_request(monkeypatch) -> None:
    called = False

    def forbidden(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("provider should not be contacted")

    monkeypatch.setattr(insights.httpx, "post", forbidden)
    response = insights.explain(ExplainRequest(dataset_id="d", provider="gemini"), _frame())
    assert response.status == "fallback"
    assert response.provider == "gemini"
    assert not called


def test_invalid_provider_evidence_is_rejected_to_local_fallback(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            import json

            text = json.dumps({"summary": "Summary", "claims": [{"evidence_ids": ["invented"], "observation": "Claim", "recommendation": "Action"}]})
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

    def fake_post(*args, **kwargs):
        sent = kwargs["json"]["contents"][0]["parts"][0]["text"]
        assert "sales" in sent
        assert '"channel": "web"' not in sent and '"channel": "store"' not in sent
        return FakeResponse()

    monkeypatch.setattr(insights.httpx, "post", fake_post)
    monkeypatch.setattr(insights, "settings", replace(insights.settings, gemini_api_key="test-key"))
    response = insights.explain(
        ExplainRequest(dataset_id="d", provider="gemini", external_data_consent=True), _frame()
    )
    assert response.status == "fallback"
    assert response.claims
    assert all(set(claim.evidence_ids) <= {item["id"] for item in response.evidence} for claim in response.claims)


def test_explanation_analysis_matches_deterministic_eda_facts() -> None:
    result = analyze_frame("d", _frame())
    response = insights.explain(ExplainRequest(dataset_id="d"), _frame())
    assert result.numeric_summaries[0].mean == 5.5
    assert any("mean 5.5" in str(item["fact"]) for item in response.evidence)
