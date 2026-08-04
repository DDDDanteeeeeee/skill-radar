from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "skillspector_adapter", ROOT / "scripts" / "skillspector_adapter.py"
)
assert SPEC and SPEC.loader
adapter = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = adapter
SPEC.loader.exec_module(adapter)


def report(
    *,
    severity: str = "LOW",
    recommendation: str = "SAFE",
    issues: list[dict] | None = None,
    execution_successful: bool = True,
    is_complete: bool = True,
    entirely_uninspected: int = 0,
    ledger_exceptions: list[dict] | None = None,
    llm_requested: bool = False,
    llm_applied: bool = False,
) -> dict:
    return {
        "skill": {"name": "fixture", "source": "/fixture"},
        "risk_assessment": {
            "score": 0 if severity == "LOW" else 30,
            "severity": severity,
            "recommendation": recommendation,
        },
        "issues": issues or [],
        "metadata": {
            "skillspector_version": "2.5.0",
            "llm_requested": llm_requested,
            "meta_analysis_applied": llm_applied,
        },
        "execution_successful": execution_successful,
        "analysis_completeness": {
            "is_complete": is_complete,
            "coverage_percent": 100.0 if is_complete else 90.0,
            "fully_inspected_files": 9,
            "partially_inspected_files": 0 if is_complete else 1,
            "entirely_uninspected_files": entirely_uninspected,
            "ledger_exceptions": ledger_exceptions or [],
        },
    }


def issue(severity: str) -> dict:
    return {
        "id": f"TEST-{severity}",
        "category": "fixture",
        "severity": severity,
        "confidence": 0.95,
        "location": {"file": "SKILL.md", "start_line": 3},
        "matched_text": "must not leak into normalized output",
    }


class NormalizeReportTests(unittest.TestCase):
    def normalize(self, payload: dict) -> dict:
        return adapter.normalize_report(
            payload,
            requested_target="fixture",
            source_ref="abc123",
            process_exit_code=0,
        )

    def test_scanner_process_failure_is_unverified_even_with_safe_payload(self) -> None:
        result = adapter.normalize_report(
            report(),
            requested_target="fixture",
            source_ref="abc123",
            process_exit_code=2,
        )

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertIn("scanner_process_failed", result["gate"]["reason_codes"])

    def test_observed_high_finding_blocks_even_when_process_also_failed(self) -> None:
        result = adapter.normalize_report(
            report(issues=[issue("HIGH")]),
            requested_target="fixture",
            source_ref="abc123",
            process_exit_code=2,
        )

        self.assertEqual(result["gate"]["decision"], "block")
        self.assertIn("high_or_critical_finding", result["gate"]["reason_codes"])

    def test_complete_low_risk_scan_allows(self) -> None:
        result = self.normalize(report())

        self.assertEqual(result["gate"]["decision"], "allow")
        self.assertTrue(result["gate"]["automatic_install_allowed"])

    def test_complete_static_scope_allows_when_only_llm_analyzers_are_disabled(self) -> None:
        payload = report(is_complete=False)
        payload["analysis_completeness"]["coverage_percent"] = 100.0
        payload["analysis_completeness"]["partially_inspected_files"] = 0
        result = self.normalize(payload)

        self.assertEqual(result["gate"]["decision"], "allow")
        self.assertTrue(result["execution"]["requested_scope_complete"])
        self.assertIn(
            "static_scope_complete_no_blocking_findings",
            result["gate"]["reason_codes"],
        )

    def test_single_high_finding_blocks_even_when_aggregate_is_low(self) -> None:
        result = self.normalize(report(issues=[issue("HIGH")]))

        self.assertEqual(result["gate"]["decision"], "block")
        self.assertIn("high_or_critical_finding", result["gate"]["reason_codes"])
        self.assertNotIn("matched_text", result["findings"]["items"][0])

    def test_nonfatal_incomplete_scan_requires_review(self) -> None:
        result = self.normalize(
            report(
                is_complete=False,
                ledger_exceptions=[
                    {
                        "outcome": "skipped",
                        "phase": "static",
                        "reason_code": "eval_dataset",
                        "path": "evals/evals.json",
                        "fatal": False,
                    }
                ],
            )
        )

        self.assertEqual(result["gate"]["decision"], "review")
        self.assertFalse(result["gate"]["automatic_install_allowed"])
        self.assertIn("scan_incomplete", result["gate"]["reason_codes"])

    def test_failed_execution_is_unverified(self) -> None:
        result = self.normalize(report(execution_successful=False))

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertIn("scanner_execution_failed", result["gate"]["reason_codes"])

    def test_entirely_uninspected_file_is_unverified(self) -> None:
        result = self.normalize(
            report(is_complete=False, entirely_uninspected=1)
        )

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertIn("entire_file_uninspected", result["gate"]["reason_codes"])

    def test_requested_but_unavailable_llm_requires_review(self) -> None:
        result = self.normalize(report(llm_requested=True, llm_applied=False))

        self.assertEqual(result["gate"]["decision"], "review")
        self.assertIn("llm_requested_but_not_applied", result["gate"]["reason_codes"])


class RunnerTests(unittest.TestCase):
    def test_invalid_timeout_is_unverified(self) -> None:
        result = adapter.run_scan(
            target="fixture",
            scanner_command=[sys.executable],
            timeout_seconds=0,
        )

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertEqual(result["gate"]["reason_codes"], ["invalid_timeout"])

    def test_missing_scanner_is_unverified(self) -> None:
        result = adapter.run_scan(
            target="fixture",
            scanner_command=["definitely-not-a-real-skillspector-command"],
            timeout_seconds=1,
        )

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertEqual(result["gate"]["reason_codes"], ["scanner_not_found"])

    def test_invalid_report_is_unverified(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            fake_scanner = Path(temp_dir) / "fake_scanner.py"
            fake_scanner.write_text(
                """
import pathlib
import sys

output = pathlib.Path(sys.argv[sys.argv.index('--output') + 1])
output.write_text('{not-json', encoding='utf-8')
""".strip(),
                encoding="utf-8",
            )
            result = adapter.run_scan(
                target="fixture",
                scanner_command=[sys.executable, str(fake_scanner)],
                timeout_seconds=5,
            )

        self.assertEqual(result["gate"]["decision"], "unverified")
        self.assertEqual(result["gate"]["reason_codes"], ["scanner_report_invalid"])


if __name__ == "__main__":
    unittest.main()
