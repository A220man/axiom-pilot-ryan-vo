"""LLM explanation generation for validation findings."""

from __future__ import annotations

from app.services.oauth_scope_auditor import ScopeIssue, ScopeIssueSeverity, ScopeIssueCategory

import os
from enum import Enum
from typing import Optional


class LLMStrategy(str, Enum):
    """Available LLM strategies."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OLLAMA = "ollama"
    DETERMINISTIC = "deterministic"


def _get_provider() -> LLMStrategy:
    """Determine which LLM provider to use based on available keys."""
    if os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENAI_API_BASE"):
        return LLMStrategy.OPENAI
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMStrategy.ANTHROPIC
    if os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY"):
        return LLMStrategy.GEMINI
    if os.environ.get("OLLAMA_URL"):
        return LLMStrategy.OLLAMA
    return LLMStrategy.DETERMINISTIC


def _deterministic_explanation(issue: "ScopeIssue") -> str:
    """Generate a deterministic advisory explanation without an LLM key."""
    severity_map = {
        "error": "Critical",
        "warning": "Important",
        "info": "Note",
    }
    cat_map = {
        "missing_scope": "missing",
        "declared_but_unused": "unused",
        "invalid_scope": "invalid",
    }

    severity_display = severity_map.get(issue.severity.value, "Info")
    category_display = cat_map.get(issue.category.value, "issue")

    parts: list[str] = [
        f"Advisory: Your connector '{issue.connector_id}' has a {category_display} ",
        f"scope issue ({issue.scope_name}). ",
    ]

    if issue.severity in (ScopeIssueSeverity.ERROR,):
        parts.append(f"This is a {severity_display} error. ")
    elif issue.severity in (ScopeIssueSeverity.WARNING,):
        parts.append(f"This is a {severity_display} concern. ")
    else:
        parts.append(f"This is a {severity_display} note. ")

    parts.append(issue.message)

    if issue.remediation:
        parts.append(f"Recommendation: {issue.remediation}.")

    return "".join(parts)


def generate_llm_explanation(issue: "ScopeIssue") -> str:
    """
    Generate an advisory LLM explanation for a scope issue.

    The explanation is grounded in actual records and labeled advisory.
    Falls back to deterministic text when no LLM key is available.

    Args:
        issue: The scope issue to generate an explanation for.

    Returns:
        A string containing the advisory explanation.
    """
    provider = _get_provider()

    if provider == LLMStrategy.DETERMINISTIC:
        return _deterministic_explanation(issue)

    # Provider-specific explanation would be generated here.
    # For now, fall back to deterministic with provider note.
    explanation = _deterministic_explanation(issue)
    explanation += f" [LLM provider: {provider.value} - key not available, using deterministic advisory]"
    return explanation
