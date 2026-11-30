"""Opt-in LLM explanations for validation findings (deterministic core).

This module provides the deterministic, provider-free core of the LLM
explanation feature. It produces advisory explanations grounded in the actual
finding records supplied by the caller. It never fabricates findings and never
requires an LLM key or network access. Provider adapters (OpenAI-compatible,
Anthropic, Gemini, Ollama) are future work and intentionally not implemented
here; the deterministic core is always available.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Mapping


class ExplanationSource(str, Enum):
    """Where an explanation came from."""

    DETERMINISTIC = "deterministic"
    PROVIDER = "provider"


class FindingSeverity(str, Enum):
    """Normalized severity levels understood by the explainer."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


_SEVERITY_ALIASES = {
    "error": FindingSeverity.ERROR,
    "critical": FindingSeverity.ERROR,
    "high": FindingSeverity.ERROR,
    "warning": FindingSeverity.WARNING,
    "warn": FindingSeverity.WARNING,
    "medium": FindingSeverity.WARNING,
    "info": FindingSeverity.INFO,
    "low": FindingSeverity.INFO,
    "note": FindingSeverity.INFO,
}

# Only these keys are read from a finding record. Everything else is ignored so
# explanations stay grounded in known, declared fields.
_KNOWN_FIELDS = (
    "category",
    "severity",
    "message",
    "file_path",
    "line_number",
    "connector_id",
    "scope_name",
    "plugin_name",
)


@dataclass
class Explanation:
    """An advisory explanation for a single finding."""

    category: str
    severity: str
    message: str
    explanation: str
    source: ExplanationSource = ExplanationSource.DETERMINISTIC
    grounding: dict[str, Any] = field(default_factory=dict)
    advisory: bool = True


@dataclass
class ExplanationReport:
    """Collection of explanations for a set of findings."""

    findings_total: int
    explained: int
    explanations: list[Explanation] = field(default_factory=list)
    source: ExplanationSource = ExplanationSource.DETERMINISTIC

    @property
    def has_explanations(self) -> bool:
        return len(self.explanations) > 0


def _normalize_severity(value: Any) -> FindingSeverity:
    """Map an arbitrary severity value onto a known level."""
    if isinstance(value, FindingSeverity):
        return value
    key = str(value).strip().lower() if value is not None else "info"
    return _SEVERITY_ALIASES.get(key, FindingSeverity.INFO)


def _grounding(record: Mapping[str, Any]) -> dict[str, Any]:
    """Extract the known, declared fields used to ground an explanation."""
    return {key: record[key] for key in _KNOWN_FIELDS if key in record}


def _build_explanation(record: Mapping[str, Any], severity: FindingSeverity) -> str:
    """Compose a deterministic, record-grounded explanation string."""
    category = str(record.get("category", "unspecified"))
    message = str(record.get("message", "")).strip()
    location = record.get("file_path")
    if location:
        line = record.get("line_number")
        where = f" in {location}" + (f":{line}" if line is not None else "")
    else:
        where = ""
    connector = record.get("connector_id")
    prefix = f"[{severity.value}] {category}"
    if connector:
        prefix += f" (connector {connector})"
    if message:
        return f"{prefix}{where}: {message}"
    return f"{prefix}{where}: no message provided; review the {category} finding manually."


def explain_findings(
    findings: Iterable[Mapping[str, Any]],
) -> ExplanationReport:
    """Produce advisory explanations for each finding record.

    Each finding is a mapping; only known fields are read. Explanations are
    deterministic and grounded in the supplied records. No LLM key or network
    access is required.
    """
    records = list(findings)
    explanations: list[Explanation] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise TypeError("each finding must be a mapping of known fields")
        severity = _normalize_severity(record.get("severity"))
        explanations.append(
            Explanation(
                category=str(record.get("category", "unspecified")),
                severity=severity.value,
                message=str(record.get("message", "")),
                explanation=_build_explanation(record, severity),
                grounding=_grounding(record),
            )
        )
    return ExplanationReport(
        findings_total=len(records),
        explained=len(explanations),
        explanations=explanations,
    )
