"""LLM explanation API routes for validation findings."""

import os
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.llm_explanation import (
    generate_llm_explanation,
    LLMStrategy,
    _get_provider,
)
from app.services.oauth_scope_auditor import ScopeIssue, ScopeIssueSeverity, ScopeIssueCategory


router = APIRouter(prefix="/llm-explanations", tags=["llm-explanations"])


class GenerateExplanationRequest(BaseModel):
    """Request model for generating LLM explanation."""

    connector_id: str = Field(
        ..., description="Connector identifier"
    )
    scope_name: str = Field(
        ..., description="The scope name having the issue"
    )
    severity: str = Field(
        ..., description="Severity level (error, warning, info)"
    )
    category: str = Field(
        ..., description="Category of scope issue"
    )
    message: str = Field(
        ..., description="Description of the issue"
    )
    required_by: str | None = Field(
        None, description="API or service that requires this scope"
    )
    remediation: str | None = Field(
        None, description="Suggested remediation step"
    )


class GenerateExplanationResponse(BaseModel):
    """Response model for LLM explanation generation."""

    explanation: str = Field(
        description="Advisory LLM-generated explanation grounded in actual records"
    )
    provider: str = Field(
        description="LLM provider used (or deterministic fallback)"
    )


@router.post("/generate", response_model=GenerateExplanationResponse)
async def generate_explanation_endpoint(
    request: GenerateExplanationRequest,
) -> GenerateExplanationResponse:
    """Generate an advisory LLM explanation for a scope issue."""
    try:
        issue = ScopeIssue(
            connector_id=request.connector_id,
            scope_name=request.scope_name,
            severity=ScopeIssueSeverity(request.severity),
            category=ScopeIssueCategory(request.category),
            message=request.message,
            required_by=request.required_by,
            remediation=request.remediation,
        )
    except Exception as e:
        raise HTTPException(
            status_code=400, detail=f"Failed to create scope issue: {e}"
        )

    explanation = generate_llm_explanation(issue)

    provider = _get_provider()

    return GenerateExplanationResponse(
        explanation=explanation,
        provider=provider.value,
    )


@router.get("/providers")
async def list_providers() -> dict:
    """List available LLM providers and their status."""
    provider = _get_provider()

    providers_info = {
        "openai": bool(
            os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENAI_API_BASE")
        ),
        "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "gemini": bool(
            os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        ),
        "ollama": bool(os.environ.get("OLLAMA_URL")),
        "deterministic": True,
    }

    return {
        "selected_provider": provider.value,
        "providers": providers_info,
    }
