"""Platform-compatible inference routes."""
from fastapi import APIRouter, Depends, HTTPException

from models.base import BaseModelProvider
from models.gemini import GeminiConfigError, GeminiProvider, GeminiResponseError
from models.gemini_schema import GeminiSchemaError
from models.inference import (
    AnalyzeRequest,
    AnalyzeResponse,
    AnalyzeRepositoryRequest,
    AnalyzeRepositoryResponse,
    AnalyzeIssueRequest,
    AnalyzeIssueResponse,
    ProposeSolutionRequest,
    ProposeSolutionResponse,
    GenerateChangesRequest,
    GenerateChangesResponse,
    AnalyzeImpactRequest,
    AnalyzeImpactResponse,
    AnalyzePRFeedbackRequest,
    AnalyzePRFeedbackResponse,
    AnalyzeValidationFailureRequest,
    AnalyzeValidationFailureResponse,
)
from services.inference import infer

router = APIRouter()


def get_provider():
    return GeminiProvider()


async def run(operation, request, response_model, provider):
    try:
        return await infer(operation, request, response_model, provider)
    except GeminiConfigError:
        raise HTTPException(status_code=503, detail="AI model provider is not configured.") from None
    except (GeminiResponseError, GeminiSchemaError):
        raise HTTPException(status_code=502, detail="AI inference failed.") from None


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze", request, AnalyzeResponse, provider)

@router.post("/analyze-repository", response_model=AnalyzeRepositoryResponse)
async def analyze_repository(request: AnalyzeRepositoryRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze-repository", request, AnalyzeRepositoryResponse, provider)

@router.post("/analyze-issue", response_model=AnalyzeIssueResponse)
async def analyze_issue(request: AnalyzeIssueRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze-issue", request, AnalyzeIssueResponse, provider)

@router.post("/propose-solution", response_model=ProposeSolutionResponse)
async def propose_solution(request: ProposeSolutionRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("propose-solution", request, ProposeSolutionResponse, provider)

@router.post("/generate-changes", response_model=GenerateChangesResponse)
async def generate_changes(request: GenerateChangesRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("generate-changes", request, GenerateChangesResponse, provider)

@router.post("/analyze-impact", response_model=AnalyzeImpactResponse)
async def analyze_impact(request: AnalyzeImpactRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze-impact", request, AnalyzeImpactResponse, provider)

@router.post("/analyze-pr-feedback", response_model=AnalyzePRFeedbackResponse)
async def analyze_pr_feedback(request: AnalyzePRFeedbackRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze-pr-feedback", request, AnalyzePRFeedbackResponse, provider)

@router.post("/analyze-validation", response_model=AnalyzeValidationFailureResponse)
async def analyze_validation(request: AnalyzeValidationFailureRequest, provider: BaseModelProvider = Depends(get_provider)):
    return await run("analyze-validation", request, AnalyzeValidationFailureResponse, provider)

