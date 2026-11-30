"""Tests for the deterministic core of the LLM explanation feature."""
from __future__ import annotations

import pytest

from app.services.llm_explanations import (
    Explanation,
    ExplanationReport,
    ExplanationSource,
    FindingSeverity,
    explain_findings,
)


class TestDeterministicCore:
    """The deterministic core must work without any LLM key or network."""

    def test_empty_findings_produces_empty_report(self) -> None:
        report = explain_findings([])
        assert isinstance(report, ExplanationReport)
        assert report.findings_total == 0
        assert report.explained == 0
        assert report.explanations == []
        assert report.has_explanations is False
        assert report.source is ExplanationSource.DETERMINISTIC

    def test_explanation_is_grounded_in_record_fields(self) -> None:
        record = {
            "category": "missing_scope",
            "severity": "error",
            "message": "gmail.settings.basic is required but not declared",
            "connector_id": "gmail-connector",
            "scope_name": "gmail.settings.basic",
        }
        report = explain_findings([record])
        assert report.findings_total == 1
        assert report.explained == 1
        exp = report.explanations[0]
        assert isinstance(exp, Explanation)
        assert exp.advisory is True
        assert exp.source is ExplanationSource.DETERMINISTIC
        # Grounding keeps only known fields.
        assert exp.grounding == {
            "category": "missing_scope",
            "severity": "error",
            "message": "gmail.settings.basic is required but not declared",
            "connector_id": "gmail-connector",
            "scope_name": "gmail.settings.basic",
        }
        # Explanation text references the actual record content.
        assert "missing_scope" in exp.explanation
        assert "gmail-connector" in exp.explanation
        assert "gmail.settings.basic is required" in exp.explanation

    def test_unknown_fields_are_not_used_as_grounding(self) -> None:
        record = {
            "category": "import-filtering",
            "severity": "warning",
            "message": "import line hidden",
            "file_path": "a.py",
            "line_number": 2,
            "secret_token": "should-not-appear",
        }
        report = explain_findings([record])
        grounding = report.explanations[0].grounding
        assert "secret_token" not in grounding
        assert grounding["file_path"] == "a.py"
        assert grounding["line_number"] == 2

    def test_file_location_is_referenced_in_explanation(self) -> None:
        record = {
            "category": "import-filtering",
            "severity": "warning",
            "message": "import line hidden",
            "file_path": "pkg/mod.py",
            "line_number": 12,
        }
        exp = explain_findings([record]).explanations[0]
        assert "pkg/mod.py:12" in exp.explanation

    def test_missing_message_is_handled_without_fabrication(self) -> None:
        record = {"category": "symlinked_plugin", "severity": "info"}
        exp = explain_findings([record]).explanations[0]
        assert "no message provided" in exp.explanation
        assert "symlinked_plugin" in exp.explanation

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("error", FindingSeverity.ERROR),
            ("critical", FindingSeverity.ERROR),
            ("warning", FindingSeverity.WARNING),
            ("warn", FindingSeverity.WARNING),
            ("info", FindingSeverity.INFO),
            ("note", FindingSeverity.INFO),
            ("totally-unknown", FindingSeverity.INFO),
            (None, FindingSeverity.INFO),
        ],
    )
    def test_severity_normalization(self, raw, expected) -> None:
        record = {"category": "x", "severity": raw}
        exp = explain_findings([record]).explanations[0]
        assert exp.severity == expected.value

    def test_multiple_findings_preserve_order_and_count(self) -> None:
        records = [
            {"category": "a", "severity": "error", "message": "first"},
            {"category": "b", "severity": "warning", "message": "second"},
            {"category": "c", "severity": "info", "message": "third"},
        ]
        report = explain_findings(records)
        assert report.findings_total == 3
        assert report.explained == 3
        assert [e.category for e in report.explanations] == ["a", "b", "c"]
        assert report.has_explanations is True

    def test_non_mapping_finding_is_rejected(self) -> None:
        with pytest.raises(TypeError):
            explain_findings(["not-a-mapping"])  # type: ignore[list-item]
