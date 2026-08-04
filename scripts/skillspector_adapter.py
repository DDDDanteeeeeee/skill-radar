from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "skill-radar-security-v1"
KNOWN_SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
EXIT_CODES = {
    "allow": 0,
    "review": 10,
    "block": 20,
    "unverified": 30,
}


class ReportContractError(ValueError):
    """Raised when SkillSpector output cannot support a security decision."""


def _required_mapping(parent: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = parent.get(key)
    if not isinstance(value, Mapping):
        raise ReportContractError(f"missing or invalid object: {key}")
    return value


def _required_bool(parent: Mapping[str, Any], key: str) -> bool:
    value = parent.get(key)
    if not isinstance(value, bool):
        raise ReportContractError(f"missing or invalid boolean: {key}")
    return value


def _required_number(parent: Mapping[str, Any], key: str) -> int | float:
    value = parent.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReportContractError(f"missing or invalid number: {key}")
    return value


def _severity(value: Any, field: str) -> str:
    normalized = str(value or "").upper()
    if normalized not in KNOWN_SEVERITIES:
        raise ReportContractError(f"missing or invalid severity: {field}")
    return normalized


def _summarize_issue(issue: Mapping[str, Any]) -> dict[str, Any]:
    location = issue.get("location")
    if not isinstance(location, Mapping):
        location = {}
    return {
        "id": str(issue.get("id") or issue.get("rule_id") or "UNKNOWN"),
        "category": str(issue.get("category") or "unknown"),
        "severity": _severity(issue.get("severity"), "issues[].severity"),
        "confidence": issue.get("confidence"),
        "file": str(location.get("file") or issue.get("file") or ""),
        "start_line": location.get("start_line", issue.get("start_line")),
    }


def _ledger_summary(completeness: Mapping[str, Any]) -> list[dict[str, Any]]:
    exceptions = completeness.get("ledger_exceptions", [])
    if not isinstance(exceptions, list):
        raise ReportContractError("invalid list: analysis_completeness.ledger_exceptions")
    summary: list[dict[str, Any]] = []
    for item in exceptions:
        if not isinstance(item, Mapping):
            raise ReportContractError("invalid ledger exception entry")
        summary.append(
            {
                "outcome": str(item.get("outcome") or "unknown"),
                "phase": str(item.get("phase") or "unknown"),
                "reason_code": str(item.get("reason_code") or "unknown"),
                "path": str(item.get("path") or ""),
                "fatal": bool(item.get("fatal", False)),
            }
        )
    return summary


def _gate_decision(
    *,
    risk_severity: str,
    recommendation: str,
    issues: Sequence[Mapping[str, Any]],
    process_exit_code: int,
    execution_successful: bool,
    is_complete: bool,
    coverage_percent: int | float,
    partially_inspected_files: int,
    entirely_uninspected_files: int,
    ledger_exceptions: Sequence[Mapping[str, Any]],
    llm_requested: bool,
    llm_applied: bool,
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    issue_severities = {str(item["severity"]) for item in issues}

    if recommendation == "DO_NOT_INSTALL" or risk_severity in {"HIGH", "CRITICAL"}:
        reasons.append("scanner_do_not_install")
    if issue_severities.intersection({"HIGH", "CRITICAL"}):
        reasons.append("high_or_critical_finding")
    if reasons:
        return "block", reasons

    if process_exit_code not in {0, 1}:
        reasons.append("scanner_process_failed")
    if not execution_successful:
        reasons.append("scanner_execution_failed")
    if any(bool(item.get("fatal")) for item in ledger_exceptions):
        reasons.append("fatal_ledger_exception")
    if entirely_uninspected_files > 0:
        reasons.append("entire_file_uninspected")
    if reasons:
        return "unverified", reasons

    static_scope_complete = (
        not llm_requested
        and coverage_percent == 100
        and partially_inspected_files == 0
        and entirely_uninspected_files == 0
        and not ledger_exceptions
    )
    if not is_complete and not static_scope_complete:
        reasons.append("scan_incomplete")
    if recommendation == "CAUTION" or risk_severity == "MEDIUM":
        reasons.append("scanner_caution")
    if "MEDIUM" in issue_severities:
        reasons.append("medium_finding")
    if llm_requested and not llm_applied:
        reasons.append("llm_requested_but_not_applied")
    if reasons:
        return "review", reasons

    reason = (
        "scan_complete_no_blocking_findings"
        if is_complete
        else "static_scope_complete_no_blocking_findings"
    )
    return "allow", [reason]


def normalize_report(
    payload: Mapping[str, Any],
    *,
    requested_target: str,
    source_ref: str | None,
    process_exit_code: int,
) -> dict[str, Any]:
    risk = _required_mapping(payload, "risk_assessment")
    metadata = _required_mapping(payload, "metadata")
    completeness = _required_mapping(payload, "analysis_completeness")
    skill = _required_mapping(payload, "skill")
    execution_successful = _required_bool(payload, "execution_successful")
    is_complete = _required_bool(completeness, "is_complete")
    risk_score = _required_number(risk, "score")
    if not 0 <= risk_score <= 100:
        raise ReportContractError("risk_assessment.score must be between 0 and 100")
    risk_severity = _severity(risk.get("severity"), "risk_assessment.severity")
    recommendation = str(risk.get("recommendation") or "").upper()
    if recommendation not in {"SAFE", "CAUTION", "DO_NOT_INSTALL"}:
        raise ReportContractError("missing or invalid risk_assessment.recommendation")

    raw_issues = payload.get("issues")
    if not isinstance(raw_issues, list):
        raise ReportContractError("missing or invalid list: issues")
    issues = [_summarize_issue(item) for item in raw_issues if isinstance(item, Mapping)]
    if len(issues) != len(raw_issues):
        raise ReportContractError("invalid issues entry")

    scanner_version = str(metadata.get("skillspector_version") or "")
    if not scanner_version:
        raise ReportContractError("missing metadata.skillspector_version")
    llm_requested = bool(metadata.get("llm_requested", False))
    llm_applied = bool(metadata.get("meta_analysis_applied", False))
    ledger_exceptions = _ledger_summary(completeness)
    coverage_percent = _required_number(completeness, "coverage_percent")
    if not 0 <= coverage_percent <= 100:
        raise ReportContractError(
            "analysis_completeness.coverage_percent must be between 0 and 100"
        )
    partially_inspected = completeness.get("partially_inspected_files", 0)
    if (
        isinstance(partially_inspected, bool)
        or not isinstance(partially_inspected, int)
        or partially_inspected < 0
    ):
        raise ReportContractError(
            "invalid analysis_completeness.partially_inspected_files"
        )
    entirely_uninspected = completeness.get("entirely_uninspected_files", 0)
    if (
        isinstance(entirely_uninspected, bool)
        or not isinstance(entirely_uninspected, int)
        or entirely_uninspected < 0
    ):
        raise ReportContractError(
            "invalid analysis_completeness.entirely_uninspected_files"
        )

    gate, reasons = _gate_decision(
        risk_severity=risk_severity,
        recommendation=recommendation,
        issues=issues,
        process_exit_code=process_exit_code,
        execution_successful=execution_successful,
        is_complete=is_complete,
        coverage_percent=coverage_percent,
        partially_inspected_files=partially_inspected,
        entirely_uninspected_files=entirely_uninspected,
        ledger_exceptions=ledger_exceptions,
        llm_requested=llm_requested,
        llm_applied=llm_applied,
    )

    severity_counts = {severity: 0 for severity in KNOWN_SEVERITIES}
    for issue in issues:
        severity_counts[str(issue["severity"])] += 1

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "target": {
            "requested": requested_target,
            "resolved_source": str(skill.get("source") or ""),
            "source_ref": source_ref,
        },
        "scanner": {
            "name": "skillspector",
            "version": scanner_version,
            "mode": "llm" if llm_applied else "static",
            "llm_requested": llm_requested,
            "llm_applied": llm_applied,
            "process_exit_code": process_exit_code,
        },
        "execution": {
            "successful": execution_successful,
            "complete": is_complete,
            "requested_scope_complete": is_complete
            or (
                not llm_requested
                and coverage_percent == 100
                and partially_inspected == 0
                and entirely_uninspected == 0
                and not ledger_exceptions
            ),
            "coverage_percent": coverage_percent,
            "fully_inspected_files": completeness.get("fully_inspected_files"),
            "partially_inspected_files": partially_inspected,
            "entirely_uninspected_files": entirely_uninspected,
            "ledger_exceptions": ledger_exceptions,
        },
        "risk": {
            "score": risk_score,
            "severity": risk_severity,
            "recommendation": recommendation,
        },
        "findings": {
            "total": len(issues),
            "severity_counts": severity_counts,
            "items": issues,
        },
        "gate": {
            "decision": gate,
            "reason_codes": reasons,
            "automatic_install_allowed": gate == "allow",
        },
    }


def unverified_result(
    *,
    requested_target: str,
    source_ref: str | None,
    reason_code: str,
    process_exit_code: int | None = None,
    llm_requested: bool = False,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "target": {
            "requested": requested_target,
            "resolved_source": "",
            "source_ref": source_ref,
        },
        "scanner": {
            "name": "skillspector",
            "version": None,
            "mode": "unknown",
            "llm_requested": llm_requested,
            "llm_applied": False,
            "process_exit_code": process_exit_code,
        },
        "execution": {
            "successful": False,
            "complete": False,
            "requested_scope_complete": False,
            "coverage_percent": None,
            "fully_inspected_files": None,
            "partially_inspected_files": None,
            "entirely_uninspected_files": None,
            "ledger_exceptions": [],
        },
        "risk": {
            "score": None,
            "severity": None,
            "recommendation": None,
        },
        "findings": {
            "total": None,
            "severity_counts": None,
            "items": [],
        },
        "gate": {
            "decision": "unverified",
            "reason_codes": [reason_code],
            "automatic_install_allowed": False,
        },
    }


def resolve_scanner_command(explicit: str | None) -> list[str] | None:
    candidate = explicit or os.environ.get("SKILLSPECTOR_COMMAND") or "skillspector"
    if explicit or os.environ.get("SKILLSPECTOR_COMMAND"):
        path = Path(candidate).expanduser()
        if path.is_file():
            return [str(path)]
        resolved = shutil.which(candidate)
        return [resolved] if resolved else None
    resolved = shutil.which(candidate)
    return [resolved] if resolved else None


def run_scan(
    *,
    target: str,
    source_ref: str | None = None,
    scanner_command: Sequence[str] | None = None,
    use_llm: bool = False,
    timeout_seconds: int = 180,
    raw_report_path: Path | None = None,
) -> dict[str, Any]:
    if timeout_seconds <= 0:
        return unverified_result(
            requested_target=target,
            source_ref=source_ref,
            reason_code="invalid_timeout",
            llm_requested=use_llm,
        )
    command = list(scanner_command) if scanner_command else resolve_scanner_command(None)
    if not command:
        return unverified_result(
            requested_target=target,
            source_ref=source_ref,
            reason_code="scanner_not_found",
            llm_requested=use_llm,
        )

    with tempfile.TemporaryDirectory(prefix="skill-radar-skillspector-") as temp_dir:
        raw_path = Path(temp_dir) / "skillspector-report.json"
        args = [
            *command,
            "scan",
            target,
            "--format",
            "json",
            "--output",
            str(raw_path),
        ]
        if not use_llm:
            args.append("--no-llm")

        try:
            completed = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
                shell=False,
            )
        except FileNotFoundError:
            return unverified_result(
                requested_target=target,
                source_ref=source_ref,
                reason_code="scanner_not_found",
                llm_requested=use_llm,
            )
        except subprocess.TimeoutExpired:
            return unverified_result(
                requested_target=target,
                source_ref=source_ref,
                reason_code="scanner_timeout",
                llm_requested=use_llm,
            )

        if not raw_path.is_file():
            return unverified_result(
                requested_target=target,
                source_ref=source_ref,
                reason_code="scanner_report_missing",
                process_exit_code=completed.returncode,
                llm_requested=use_llm,
            )

        if raw_report_path:
            raw_report_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(raw_path, raw_report_path)

        try:
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
            if not isinstance(payload, Mapping):
                raise ReportContractError("report root must be an object")
            return normalize_report(
                payload,
                requested_target=target,
                source_ref=source_ref,
                process_exit_code=completed.returncode,
            )
        except (json.JSONDecodeError, OSError, ReportContractError):
            return unverified_result(
                requested_target=target,
                source_ref=source_ref,
                reason_code="scanner_report_invalid",
                process_exit_code=completed.returncode,
                llm_requested=use_llm,
            )


def write_result(result: Mapping[str, Any], output: Path | None) -> None:
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
        print(f"gate={result['gate']['decision']} report={output}")
    else:
        print(rendered, end="")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run SkillSpector and normalize its output into the Skill Radar security gate."
    )
    parser.add_argument("target", help="Local path, Git URL, zip, or SKILL.md to scan.")
    parser.add_argument("--source-ref", help="Optional commit, tag, or immutable source reference.")
    parser.add_argument("--skillspector", help="Path to the SkillSpector executable.")
    parser.add_argument("--use-llm", action="store_true", help="Request LLM semantic analysis.")
    parser.add_argument("--timeout", type=int, default=180, help="Scanner timeout in seconds.")
    parser.add_argument("--output", type=Path, help="Normalized JSON report path.")
    parser.add_argument("--raw-report", type=Path, help="Optional raw SkillSpector JSON path.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    command = resolve_scanner_command(args.skillspector)
    if args.skillspector and not command:
        result = unverified_result(
            requested_target=args.target,
            source_ref=args.source_ref,
            reason_code="scanner_not_found",
            llm_requested=args.use_llm,
        )
    else:
        result = run_scan(
            target=args.target,
            source_ref=args.source_ref,
            scanner_command=command,
            use_llm=args.use_llm,
            timeout_seconds=args.timeout,
            raw_report_path=args.raw_report,
        )
    write_result(result, args.output)
    return EXIT_CODES[str(result["gate"]["decision"])]


if __name__ == "__main__":
    raise SystemExit(main())
