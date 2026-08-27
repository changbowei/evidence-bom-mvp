"""Planning-only checks for the web-assisted Evidence BOM v0.2 pack."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.mvp_release_check import check_ai_provider_not_enabled
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


PLANNING_STAGE = "web_assisted_v0_2"
PLANNING_REPORT_JSON = "web_v0_2_planning_report.json"
PLANNING_REPORT_MD = "web_v0_2_planning_report.md"
REQUIRED_WEB_DOCS = (
    "docs/web_assisted_v0_2_plan.md",
    "docs/web_source_candidate_model.md",
    "docs/web_research_boundaries.md",
    "docs/web_assisted_workflow.md",
    "docs/web_v0_2_step_plan.md",
)
BASELINE_REPORTS = (
    ("mvp_release_check", "views/mvp_release_report.json"),
    ("multi_fixture_e2e_suite", "views/multi_fixture_e2e_report.json"),
    ("mvp_toolkit_run_checks", "views/mvp_status_report.json"),
)
RUNTIME_MARKERS = (
    ("requests" + ".get", "network library call"),
    ("urllib" + ".request" + ".urlopen", "network library call"),
    ("ht" + "tpx", "network library marker"),
    ("aio" + "http", "network library marker"),
    ("selen" + "ium", "browser automation marker"),
    ("play" + "wright", "browser automation marker"),
    ("cu" + "rl", "network command marker"),
    ("w" + "get", "network command marker"),
    ("OPEN" + "AI" + "_API" + "_KEY", "provider credential marker"),
    ("ANTHROPIC" + "_API" + "_KEY", "provider credential marker"),
    ("GEMINI" + "_API" + "_KEY", "provider credential marker"),
)
BOUNDARY_TERMS = (
    "selected" + "_process",
    "recommended" + "_process",
    "manufacturing" + "_feasibility",
    "process" + "_selection",
    "process" + "_recommendation",
    "reliability" + "_score",
    "Process" + "Claim",
    "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity",
    "Process" + " Inference" + " Agent",
)
TRUTH_KEY = "source" + "_of" + "_truth"
CONTROLLED_WEB_BOM_ITEM_ID = "item_web_device_001_housing"
CONTROLLED_WEB_BOM_DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
CONTROLLED_WEB_BOM_APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
CONTROLLED_ITEM_CLAIM_ID = "claim_web_device_001_housing_exists"
CONTROLLED_MATERIAL_CLAIM_ID = "claim_web_device_001_housing_material_abs"


class WebPlanningCheckError(ValueError):
    """Raised when the web v0.2 planning check cannot complete."""


def run_web_v0_2_planning_check(root: Path | str) -> dict[str, Any]:
    """Run planning-only web v0.2 checks and write a planning report."""
    root_path = Path(root)
    required_docs = check_required_web_docs(root_path)
    boundary_checks = check_web_boundary_language(root_path)
    runtime_checks = check_no_web_runtime_enabled(root_path)
    provider_checks = check_no_real_provider_enabled(root_path)
    baseline_checks = check_existing_mvp_baseline(root_path)

    blocking_issues: list[dict[str, Any]] = []
    for group in (required_docs, boundary_checks, runtime_checks, provider_checks, baseline_checks):
        blocking_issues.extend(group.get("blocking_issues", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "planning_stage": PLANNING_STAGE,
        "required_docs": required_docs["checks"],
        "boundary_checks": boundary_checks["checks"],
        "runtime_checks": runtime_checks["checks"],
        "provider_checks": provider_checks["checks"],
        "baseline_checks": baseline_checks["checks"],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "The planning check does not enable live web research.",
            "Web candidates must later pass Source registration, qualification, validation, review, and audit.",
            "Expected fixture readiness remains ready_with_limitations.",
        ],
        "next_recommended_step": "Codex Step 32 - Web Evidence Candidate Extraction",
    }
    return write_web_v0_2_planning_report(root_path, report)


def check_required_web_docs(root: Path | str) -> dict[str, Any]:
    """Check that every required web planning document exists."""
    root_path = Path(root)
    checks = []
    issues = []
    for relative_path in REQUIRED_WEB_DOCS:
        exists = (root_path / relative_path).is_file()
        checks.append(_check(f"doc:{relative_path}", exists, "Required planning document exists.", relative_path))
        if not exists:
            issues.append(_issue("missing_web_planning_doc", "Required web planning document is missing.", relative_path))
    return _group("required_docs", checks, issues)


def check_web_boundary_language(root: Path | str) -> dict[str, Any]:
    """Check planning docs for required boundary statements and disallowed claims."""
    combined = _combined_web_doc_text(root).lower()
    checks = []
    issues = []
    required_phrases = (
        ("web_search_results_not_evidence", "web search results are not evidence"),
        ("web_source_candidate_not_source", "web source candidate is not source"),
        ("no_direct_web_to_bom", "no direct web-to-bom"),
        ("no_direct_evidence_to_bom", "no direct evidence-to-bom"),
        ("no_process_boundary_crossing", "no manufacturing process selection"),
        ("ai_candidate_only", "ai remains candidate-only"),
        ("views_not_truth", "generated views are not source of truth"),
    )
    for name, phrase in required_phrases:
        passed = phrase in combined
        checks.append(_check(name, passed, "Required boundary language is present."))
        if not passed:
            issues.append(_issue(name, "Required boundary language is missing.", "docs/web_*"))

    disallowed_phrases = (
        ("web_search_as_evidence", "web search results are evidence"),
        ("web_candidate_as_source", "web source candidates are sources"),
        ("direct_web_allowed", "direct web-to-bom is allowed"),
        ("web_to_bom_allowed", "web-to-bom is allowed"),
        ("views_truth_claim", "generated views are source of truth"),
        ("process_boundary_allowed", "manufacturing process selection is allowed"),
        ("ai_direct_bom", "ai may directly create bom"),
    )
    for name, phrase in disallowed_phrases:
        passed = phrase not in combined
        checks.append(_check(name, passed, "Disallowed boundary language is absent."))
        if not passed:
            issues.append(_issue(name, "Planning document implies an unsafe shortcut.", "docs/web_*"))
    return _group("boundary_checks", checks, issues)


def check_no_web_runtime_enabled(root: Path | str) -> dict[str, Any]:
    """Check that scripts do not enable live web fetching or provider credentials."""
    root_path = Path(root)
    checks = []
    issues = []
    marker_hits = []
    for path in _iter_script_files(root_path):
        text = _read_text(path)
        relative = path.relative_to(root_path).as_posix()
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                marker_hits.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed in web planning/runtime preparation steps.", relative))
                break
    passed = not issues
    checks.append(_check("no_live_web_runtime", passed, "No live web runtime markers were found.", "scripts"))
    checks.append(_check("no_disallowed_web_knowledge_objects", not _web_object_issues(root_path), "No disallowed web-id knowledge objects were created.", "stores"))
    issues.extend(_web_object_issues(root_path))
    return _group("runtime_checks", checks, issues, {"affected_paths": sorted(set(marker_hits))})


def check_no_real_provider_enabled(root: Path | str) -> dict[str, Any]:
    """Reuse release provider checks while reporting planning-safe fields."""
    result = check_ai_provider_not_enabled(root)
    checks = [
        _check(
            "real_provider_disabled",
            bool(result.get("passed")),
            "Real provider integration remains disabled.",
        )
    ]
    issues = [
        _issue("real_provider_marker", "Real provider integration marker is present.", issue.get("path", ""))
        for issue in result.get("blocking_issues", [])
    ]
    return _group("provider_checks", checks, issues)


def check_existing_mvp_baseline(root: Path | str) -> dict[str, Any]:
    """Check current MVP reports and deterministic validators still pass."""
    root_path = Path(root)
    checks = []
    issues = []
    for name, relative_path in BASELINE_REPORTS:
        data = _read_json(root_path / relative_path)
        passed = bool(data.get("passed"))
        checks.append(_check(name, passed, "Baseline report passed.", relative_path))
        if not passed:
            issues.append(_issue(name, "Baseline report is missing or failed.", relative_path))

    policy = scan_forbidden_patterns(root_path)
    policy_passed = bool(policy.get("passed"))
    checks.append(_check("policy_validator", policy_passed, "Policy validator passed."))
    if not policy_passed:
        issues.append(_issue("policy_validator", "Policy validator failed.", "stores/views/scripts"))

    validation = run_validators(root_path)
    validation_passed = bool(validation.get("passed"))
    checks.append(_check("validation_runner", validation_passed, "Validation runner passed."))
    if not validation_passed:
        issues.append(_issue("validation_runner", "Validation runner failed.", "stores/views"))

    return _group("baseline_checks", checks, issues)


def write_web_v0_2_planning_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write planning reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / PLANNING_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / PLANNING_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_v0_2_planning_report",
                "audited_object_type": "Web v0.2 Planning Report",
                "event": "web_v0_2_planning_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "planning_stage": report_data["planning_stage"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [
                        f"views/{PLANNING_REPORT_JSON}",
                        f"views/{PLANNING_REPORT_MD}",
                    ],
                },
                "trigger": "web_v0_2_planning_check",
                "reason": "Web-assisted v0.2 planning boundaries were checked without enabling runtime web behavior.",
                "ordering_information": ordering,
                "component": "web_v0_2_planning_check",
            },
        )
    except AuditRecorderError as error:
        raise WebPlanningCheckError(str(error)) from error
    return report_data


def _combined_web_doc_text(root: Path | str) -> str:
    root_path = Path(root)
    return "\n".join(_read_text(root_path / relative_path) for relative_path in REQUIRED_WEB_DOCS)


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [
        path
        for path in sorted(scripts_dir.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]


def _web_object_issues(root: Path) -> list[dict[str, Any]]:
    issues = []
    for store in ("source", "evidence", "claim", "bom"):
        store_dir = root / "stores" / store
        if not store_dir.exists():
            continue
        for path in sorted(store_dir.glob("*.json")):
            object_id = path.stem
            data = _read_json(path)
            stored_id = str(data.get("object_id", object_id))
            if _looks_like_web_id(object_id) or _looks_like_web_id(stored_id):
                if store == "source" and _is_allowed_registered_web_source(data):
                    continue
                if store == "evidence" and _is_allowed_reviewed_web_evidence(data):
                    continue
                if store == "claim" and _is_allowed_reviewed_web_claim(data):
                    continue
                if store == "bom" and _is_allowed_controlled_web_bom_item(data):
                    continue
                issues.append(_issue("web_knowledge_object", "Web-id knowledge object is not allowed in this state.", path.relative_to(root).as_posix()))
    return issues


def _is_allowed_registered_web_source(data: Mapping[str, Any]) -> bool:
    base_allowed = (
        data.get("object_type") == "Source"
        and data.get("source_origin") == "web_source_candidate"
        and str(data.get("object_id", "")).startswith("source_web_")
        and data.get("status") == "candidate"
        and data.get("extraction_status") == "not_extracted"
    )
    if not base_allowed:
        return False
    qualification_status = data.get("qualification_status")
    if qualification_status == "pending" and data.get("cache_status") == "not_cached" and data.get("evidence_eligible") is False:
        return True
    cached_allowed = (
        data.get("cache_status") == "cached"
        and data.get("provenance_status") == "captured"
        and isinstance(data.get("cache_artifacts"), list)
        and bool(data.get("cache_artifacts"))
        and bool(str(data.get("latest_cache_artifact", "")).strip())
    )
    if qualification_status == "pending":
        return cached_allowed and data.get("evidence_eligible") is False
    if qualification_status == "excluded":
        return cached_allowed and data.get("evidence_eligible") is False and data.get("evidence_candidate_eligible") is False
    return (
        qualification_status == "qualified_for_evidence_candidate_extraction"
        and cached_allowed
        and data.get("evidence_eligible") is True
        and data.get("evidence_candidate_eligible") is True
    )


def _is_allowed_reviewed_web_evidence(data: Mapping[str, Any]) -> bool:
    return (
        data.get("object_type") == "Evidence"
        and str(data.get("object_id", "")).startswith("evidence_web_")
        and data.get("status") == "candidate"
        and bool(str(data.get("conversion_source", "")).strip())
        and bool(str(data.get("review_decision_id", "")).strip())
        and str(data.get("conversion_method", "")) == "structured_review_candidate_conversion"
        and data.get("supported_claims") in ([], None)
        and not _contains_boundary_term(data)
        and data.get(TRUTH_KEY) is not True
    )


def _is_allowed_reviewed_web_claim(data: Mapping[str, Any]) -> bool:
    base_allowed = (
        data.get("object_type") == "Claim"
        and str(data.get("object_id", "")).startswith("claim_web_")
        and bool(str(data.get("conversion_source", "")).strip())
        and bool(str(data.get("review_decision_id", "")).strip())
        and str(data.get("conversion_method", "")) == "structured_review_candidate_conversion"
        and isinstance(data.get("supporting_evidence"), list)
        and bool(data.get("supporting_evidence"))
        and not _contains_boundary_term(data)
        and data.get(TRUTH_KEY) is not True
    )
    if not base_allowed:
        return False
    if data.get("status") == "candidate":
        return True
    return _is_allowed_gate_qualified_web_claim(data)


def _is_allowed_gate_qualified_web_claim(data: Mapping[str, Any]) -> bool:
    process_type = "source-explicit process-related"
    process_field = "source_explicit_process_related_information"
    if not (
        data.get("status") == "qualified"
        and data.get("qualification_status") == "qualified"
        and bool(str(data.get("qualification_decision_id", "")).strip())
        and bool(str(data.get("qualification_rationale", "")).strip())
        and data.get("web_claim_qualification_gate") == "passed"
        and (data.get("bom_integration_performed") is False or _is_allowed_controlled_integrated_claim(data))
        and data.get("bom_integration_decision_required") is True
    ):
        return False
    if data.get("claim_type") == process_type:
        return (
            data.get("target_field_or_relation") == process_field
            and data.get("process_boundary_restricted") is True
            and data.get("bom_integration_eligible") is False
        )
    return data.get("bom_integration_eligible") in {True, False}


def _is_allowed_controlled_web_bom_item(data: Mapping[str, Any]) -> bool:
    group = data.get("material_field_group")
    return (
        data.get("object_type") == "BOM Item"
        and data.get("object_id") == CONTROLLED_WEB_BOM_ITEM_ID
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and data.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and data.get("supporting_claims") == [CONTROLLED_ITEM_CLAIM_ID]
        and isinstance(group, Mapping)
        and group.get("material_status") == "material_known"
        and group.get("material_name") == "ABS"
        and CONTROLLED_MATERIAL_CLAIM_ID in _as_list(group.get("material_claims"))
        and data.get(TRUTH_KEY) is not True
        and not _contains_boundary_term(data)
    )


def _is_allowed_controlled_integrated_claim(data: Mapping[str, Any]) -> bool:
    return (
        data.get("object_type") == "Claim"
        and data.get("object_id") in {CONTROLLED_ITEM_CLAIM_ID, CONTROLLED_MATERIAL_CLAIM_ID}
        and data.get("bom_integration_performed") is True
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and data.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and CONTROLLED_WEB_BOM_ITEM_ID in _as_list(data.get("integrated_bom_items"))
        and data.get(TRUTH_KEY) is not True
        and not _contains_boundary_term(data)
    )


def _contains_boundary_term(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True)
    return any(term in text for term in BOUNDARY_TERMS)


def _looks_like_web_id(value: str) -> bool:
    lowered = value.lower()
    return lowered.startswith("web_") or "_web_" in lowered or lowered.startswith("source_web")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _group(
    name: str,
    checks: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    result = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": list(checks),
        "blocking_issues": list(issues),
    }
    if extra:
        result.update(extra)
    return result


def _check(name: str, passed: bool, message: str, path: str = "") -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": message,
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": _sanitize_path(path),
        "blocking": True,
    }


def _sanitize_path(path: str) -> str:
    sanitized = path
    for term in BOUNDARY_TERMS:
        sanitized = sanitized.replace(term, "[redacted]")
    return sanitized


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web v0.2 Planning Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: planning checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- planning_stage: {report['planning_stage']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Check Groups",
    ]
    for group_name in ("required_docs", "boundary_checks", "runtime_checks", "provider_checks", "baseline_checks"):
        checks = report[group_name]
        failed_count = sum(1 for check in checks if not check.get("passed"))
        lines.append(f"- {group_name}: {len(checks) - failed_count} passed, {failed_count} failed")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('path', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_v0_2_planning_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run web-assisted v0.2 planning checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_web_v0_2_planning_check(args.root)
    except WebPlanningCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
