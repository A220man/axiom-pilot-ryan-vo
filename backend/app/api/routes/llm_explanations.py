"""LLM explanations API routes."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Any, List

from app.services.llm_explanations import (
    Explanation,
    ExplanationReport,
    ExplanationSource,
    FindingSeverity,
    explain_findings,
    provider_error,
    Provider,
    get_adapter,
)


router = APIRouter(prefix="/llm-explanations", tags=["llm-explanations"])


class ExplanationResponse(BaseModel):
    """API response model for a single explanation."""

    category: str
    severity: str
    message: str
    explanation: str
    source: str
    grounding: dict[str, Any]
    advisory: bool = True


class ExplainFindingsRequest(BaseModel):
    """Request model for explaining findings."""

    findings: List[dict] = Field(
        ..., description="List of finding records to explain"
    )


class ExplainFindingsResponse(BaseModel):
    """Response model for explaining findings."""

    explanations: List[ExplanationResponse]
    source: str
    has_explanations: bool


@router.post("/explain", response_model=ExplainFindingsResponse)
async def explain_findings_endpoint(request: ExplainFindingsRequest) -> ExplainFindingsResponse:
    """Generate advisory explanations for a list of finding records.

    Uses the deterministic core when no LLM key is configured.
    When an LLM provider key is configured, attempts provider-assisted
    explanations with fallback to deterministic core.
    """
    try:
        # Validate findings are mappings
        for finding in request.findings:
            if not isinstance(finding, dict):
                raise HTTPException(
                    status_code=400,
                    detail=f"Finding must be a mapping/dict, got {type(finding)}",
                )

        report: ExplanationReport = explain_findings(request.findings)

        return ExplainFindingsResponse(
            explanations=[
                ExplanationResponse(
                    category=exp.category,
                    severity=exp.severity,
                    message=exp.message,
                    explanation=exp.explanation,
                    source=exp.source.value,
                    grounding=exp.grounding,
                    advisory=exp.advisory,
                )
                for exp in report.explanations
            ],
            source=report.source.value,
            has_explanations=report.has_explanations,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to explain findings: {e}")


@router.get("/health")
async def llm_explanations_health() -> dict:
    """Health check for LLM explanations service."""
    return {"status": "ok", "service": "llm-explanations"}
