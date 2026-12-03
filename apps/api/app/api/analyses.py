from fastapi import APIRouter

from app.analytics.eda import analyze_frame
from app.analytics.ml import analyze_ml
from app.services.insights import explain
from app.api.datasets import get_transient_dataset
from app.models import EDARequest, EDAResult, ExplainRequest, InsightResult, MLAnalysisRequest, MLResult

router = APIRouter(prefix="/api/v1/analyses", tags=["analyses"])


@router.post("/eda", response_model=EDAResult)
def run_eda(request: EDARequest) -> EDAResult:
    dataset = get_transient_dataset(request.dataset_id)
    return analyze_frame(request.dataset_id, dataset.frame)


@router.post("/ml", response_model=MLResult)
def run_ml(request: MLAnalysisRequest) -> MLResult:
    dataset = get_transient_dataset(request.dataset_id)
    return analyze_ml(request, dataset.frame)


@router.post("/explain", response_model=InsightResult)
def explain_analysis(request: ExplainRequest) -> InsightResult:
    dataset = get_transient_dataset(request.dataset_id)
    return explain(request, dataset.frame)
