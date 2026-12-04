"""Provider adapter interfaces for LLM explanations.

Adds base classes/protocols for OpenAI-compatible, Anthropic, Gemini, and Ollama
adapters. The deterministic core remains unchanged and works without any LLM key.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Mapping, Optional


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


# ---------------------------------------------------------------------------
# Provider adapter interfaces
# ---------------------------------------------------------------------------


class Provider(str, Enum):
    """Supported LLM providers."""

    OPENAI_COMPATIBLE = "openai-compatible"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OLLAMA = "ollama"


class ProviderError(RuntimeError):
    def __init__(self, provider: Provider, code: str | None = None, message: str = ""):
        self.provider = provider
        self.code = code
        self.message = message
    """Error returned by a provider adapter."""

    provider: Provider
    code: Optional[str] = None
    message: str = ""

    def __str__(self) -> str:
        parts = [f"{self.provider.value}"]
        if self.code:
            parts.append(f"[code={self.code}]")
        parts.append(self.message)
        return " ".join(parts)


class BaseProviderAdapter(ABC):
    """Abstract base for LLM provider adapters.

    Subclasses implement a single method: explain_finding(record) -> Explanation.
    The deterministic core (explain_findings) is unchanged and always available.
    """

    @property
    @abstractmethod
    def provider(self) -> Provider:
        """Return the supported provider enum value."""

    @abstractmethod
    def explain_finding(self, record: Mapping[str, Any]) -> Explanation:
        """Produce an explanation for a single finding using this provider.

        May raise ProviderError if the provider cannot generate an explanation.
        Must not fabricate findings or records.
        """


@dataclass
class ProviderConfig:
    """Configuration shared by all provider adapters."""

    api_key: Optional[str] = None
    base_url: Optional[str] = None
    timeout_seconds: float = 30.0
    model: str = ""

    def validate(self) -> None:
        """Check preconditions; override in subclasses as needed."""
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")


class OpenAICompatibleAdapter(BaseProviderAdapter):
    """Adapter for OpenAI-compatible APIs (e.g., OpenAI, Azure OpenAI, etc.)."""

    provider: Provider = Provider.OPENAI_COMPATIBLE

    def explain_finding(self, record: Mapping[str, Any]) -> Explanation:
        """Generate an explanation via the OpenAI-compatible provider.

        Currently returns a deterministic advisory explanation; a real
        implementation would call the provider's chat/completions endpoint.
        """

        return Explanation(
            category=str(record.get("category", "unspecified")),
            severity=str(record.get("severity", "info")),
            message=str(record.get("message", "")),
            explanation=_build_explanation(record, FindingSeverity.INFO),
            source=ExplanationSource.PROVIDER,
            grounding=_grounding(record),
        )


class AnthropicAdapter(BaseProviderAdapter):
    """Adapter for Anthropic APIs."""

    provider: Provider = Provider.ANTHROPIC

    def explain_finding(self, record: Mapping[str, Any]) -> Explanation:
        """Generate an explanation via the Anthropic provider.

        Currently returns a deterministic advisory explanation; a real
        implementation would call the Anthropic message endpoint.
        """

        return Explanation(
            category=str(record.get("category", "unspecified")),
            severity=str(record.get("severity", "info")),
            message=str(record.get("message", "")),
            explanation=_build_explanation(record, FindingSeverity.INFO),
            source=ExplanationSource.PROVIDER,
            grounding=_grounding(record),
        )


class GeminiAdapter(BaseProviderAdapter):
    """Adapter for Google Gemini APIs."""

    provider: Provider = Provider.GEMINI

    def explain_finding(self, record: Mapping[str, Any]) -> Explanation:
        """Generate an explanation via the Gemini provider.

        Currently returns a deterministic advisory explanation; a real
        implementation would call the Gemini generateContent endpoint.
        """

        return Explanation(
            category=str(record.get("category", "unspecified")),
            severity=str(record.get("severity", "info")),
            message=str(record.get("message", "")),
            explanation=_build_explanation(record, FindingSeverity.INFO),
            source=ExplanationSource.PROVIDER,
            grounding=_grounding(record),
        )


class OllamaAdapter(BaseProviderAdapter):
    """Adapter for Ollama local LLMs."""

    provider: Provider = Provider.OLLAMA

    def explain_finding(self, record: Mapping[str, Any]) -> Explanation:
        """Generate an explanation via the Ollama provider.

        Currently returns a deterministic advisory explanation; a real
        implementation would call the Ollama generate endpoint.
        """

        return Explanation(
            category=str(record.get("category", "unspecified")),
            severity=str(record.get("severity", "info")),
            message=str(record.get("message", "")),
            explanation=_build_explanation(record, FindingSeverity.INFO),
            source=ExplanationSource.PROVIDER,
            grounding=_grounding(record),
        )


# Convenience: register all adapters by provider name
_ADAPTER_REGISTRY: dict[Provider, type[BaseProviderAdapter]] = {
    Provider.OPENAI_COMPATIBLE: OpenAICompatibleAdapter,
    Provider.ANTHROPIC: AnthropicAdapter,
    Provider.GEMINI: GeminiAdapter,
    Provider.OLLAMA: OllamaAdapter,
}


def get_adapter(provider: Provider | str) -> BaseProviderAdapter:
    """Get an adapter instance for the given provider.

    Args:
        provider: Provider enum or string name.

    Returns:
        An initialized adapter instance.

    Raises:
        KeyError: If the provider is not registered.
    """
    if isinstance(provider, str):
        provider = Provider(provider)
    adapter_class = _ADAPTER_REGISTRY[provider]
    return adapter_class()


# ---------------------------------------------------------------------------
# Provider error helpers (clear errors, no fabricated responses)
# ---------------------------------------------------------------------------

def provider_error(
    provider: Provider,
    *,
    code: Optional[str] = None,
    message: str = "",
) -> ProviderError:
    """Create a ProviderError with a clear, non-fabricated message."""
    return ProviderError(provider=provider, code=code, message=message)


# Keep the original module-level exports functional
