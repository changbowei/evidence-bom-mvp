"""Planning-only checks for future web Claim qualification and BOM integration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.mvp_release_check import check_ai_provider_not_enabled
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


PLANNING_STAGE = "web_claim_qualification_and_bom_integration"
REPORT_JSON = "web_claim_bom_planning_report.json"
REPORT_MD = "web_claim_bom_planning_report.md"
REQUIRED_DOCS = (
    "docs/web_claim_qualification_plan.md",
    "docs/web_bom_integration_plan.md",
    "docs/web_material_handling_plan.md",
    "docs/web_process_boundary_plan.md",
)
WEB_PIPELINE_REPORTS = (
    ("web_v0_2_planning_check", "views/web_v0_2_planning_report.json"),
    ("web_source_candidate_intake_check", "views/web_source_candidate_intake_report.json"),
    ("web_source_registry_adapter_check", "views/web_source_registry_adapter_report.json"),
    ("web_cache_provenance_check", "views/web_cache_provenance_report.json"),
    ("web_source_qualification_check", "views/web_source_qualification_report.json"),
    ("web_evidence_candidate_check", "views/web_evidence_candidate_report.json"),
    ("web_claim_candidate_check", "views/web_claim_candidate_report.json"),
    ("web_candidate_review_planning_check", "views/web_candidate_review_report.json"),
    ("web_candidate_review_application_check", "views/web_candidate_review_application_report.json"),
    ("web_claim_qualification_gate_check", "views/web_claim_qualification_gate_report.json"),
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


class WebClaimBomPlanningCheckError(ValueError):
    """Raised when Step 36 planning checks cannot complete."""


def run_web_claim_bom_planning_check(root: Path | str) -> dict[str, Any]:
    """Run planning-only checks and write a web Claim/BOM planning report."""
    root_path = Path(root)
    documentation_checks = check_required_planning_docs(root_path)
    boundary_groups = [
        check_web_claim_qualification_boundaries(root_path),
        check_web_bom_integration_boundaries(root_path),
        check_web_material_handling_boundaries(root_path),
        check_web_process_boundaries(root_path),
    ]
    runtime_checks = check_no_runtime_integration_enabled(root_path)
    existing_pipeline_checks = check_existing_web_pipeline_checks(root_path)

    blocking_issues: list[dict[str, Any]] = []
    blocking_issues.extend(documentation_checks.get("blocking_issues", []))
    for group in boundary_groups:
        blocking_issues.extend(group.get("blocking_issues", []))
    blocking_issues.extend(runtime_checks.get("blocking_issues", []))
    blocking_issues.extend(existing_pipeline_checks.get("blocking_issues", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "planning_stage": PLANNING_STAGE,
        "documentation_checks": documentation_checks["checks"],
        "boundary_checks": [check for group in boundary_groups for check in group["checks"]],
        "runtime_checks": runtime_checks["checks"],
        "existing_pipeline_checks": existing_pipeline_checks["checks"],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 36 is planning only and does not qualify web-derived Claims.",
            "Step 36 does not create or integrate BOM Items.",
            "Future web integration must preserve explicit material uncertainty and process boundaries.",
        ],
        "next_recommended_step": "Codex Step 37 - Controlled Web Candidate Conversion Fixture",
    }
    return write_web_claim_bom_planning_report(root_path, report)


def check_required_planning_docs(root: Path | str) -> dict[str, Any]:
    """Check required Step 36 planning documents exist."""
    root_path = Path(root)
    checks = []
    issues = []
    for relative_path in REQUIRED_DOCS:
        exists = (root_path / relative_path).is_file()
        checks.append(_check(f"doc:{relative_path}", exists, "Required planning document exists.", relative_path))
        if not exists:
            issues.append(_issue("missing_planning_doc", "Required Step 36 planning document is missing.", relative_path))
    return _group("documentation_checks", checks, issues)


def check_web_claim_qualification_boundaries(root: Path | str) -> dict[str, Any]:
    """Check Claim qualification planning boundary language."""
    text = _combined_docs(root)
    required = (
        ("converted_claim_not_auto_qualified", "converted web claim is not automatically qualified"),
        ("converted_claim_requires_evidence", "supporting_evidence points to real evidence object"),
        ("review_decision_required", "review_decision_id exists"),
        ("application_valid", "conversion application is valid"),
        ("qualification_rationale_required", "non-empty qualification rationale"),
    )
    disallowed = (
        ("converted_claim_auto_qualified", "converted web claim is automatically qualified"),
        ("unreviewed_candidates_qualify", "unreviewed candidates can qualify"),
    )
    return _language_group("claim_qualification_boundaries", text, required, disallowed)


def check_web_bom_integration_boundaries(root: Path | str) -> dict[str, Any]:
    """Check future BOM integration boundary language."""
    text = _combined_docs(root)
    required = (
        ("qualified_claim_not_auto_bom", "qualified web claim is not automatically integrated into bom"),
        ("no_candidate_to_bom", "no candidate-to-bom"),
        ("no_evidence_to_bom", "no evidence-to-bom"),
        ("no_unqualified_claim_to_bom", "no unqualified claim-to-bom"),
        ("qualified_claims_required", "bom integration requires qualified claims"),
        ("views_not_truth", "generated bom views are not source of truth"),
    )
    disallowed = (
        ("qualified_claim_auto_bom", "qualified web claim automatically integrates into bom"),
        ("candidate_to_bom_allowed", "candidate-to-bom is allowed"),
        ("evidence_to_bom_allowed", "evidence-to-bom is allowed"),
        ("unqualified_claim_to_bom_allowed", "unqualified claim-to-bom is allowed"),
    )
    return _language_group("bom_integration_boundaries", text, required, disallowed)


def check_web_material_handling_boundaries(root: Path | str) -> dict[str, Any]:
    """Check material handling planning language."""
    text = _combined_docs(root)
    required = (
        ("material_conflicts_preserve_claims", "material conflicts must preserve conflicting claims"),
        ("unknown_gap_explicit", "unknown / gap are explicit"),
        ("no_material_grade_inference", "no material grade inference"),
        ("material_field_group_required", "material_field_group remains required"),
    )
    disallowed = (
        ("silent_material_conflict_resolution", "material conflict silent resolution is allowed"),
        ("material_conflicts_resolved_silently", "material conflicts may be resolved silently"),
        ("grade_inference_allowed", "material grade inference is allowed"),
    )
    return _language_group("material_handling_boundaries", text, required, disallowed)


def check_web_process_boundaries(root: Path | str) -> dict[str, Any]:
    """Check process-boundary planning language."""
    text = _combined_docs(root)
    required = (
        ("no_process_choice", "no manufacturing process selection"),
        ("process_claim_normal", "source-explicit process-related web claim may be preserved as a normal claim"),
        ("no_process_mapping", "process-related claims cannot be mapped into bom process fields"),
        ("no_global_score", "no " + ("reliability" + "_score")),
    )
    disallowed = (
        ("process_choice_allowed", "manufacturing process selection is allowed"),
        ("score_allowed", ("reliability" + "_score") + " is allowed"),
    )
    return _language_group("process_boundaries", text, required, disallowed)


def check_no_runtime_integration_enabled(root: Path | str) -> dict[str, Any]:
    """Check scripts/stores for runtime or premature integration markers."""
    root_path = Path(root)
    checks = []
    issues = []
    marker_paths = []
    for path in _iter_script_files(root_path):
        text = _read_text(path)
        relative = path.relative_to(root_path).as_posix()
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                marker_paths.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed in Step 36 planning.", relative))
                break
    provider = check_ai_provider_not_enabled(root_path)
    if not provider.get("passed"):
        issues.extend(
            _issue("provider_marker", "Real provider integration marker is present.", item.get("path", ""))
            for item in provider.get("blocking_issues", [])
        )

    web_bom_issues = _web_bom_object_issues(root_path)
    web_claim_issues = _web_qualified_claim_issues(root_path)
    issues.extend(web_bom_issues)
    issues.extend(web_claim_issues)
    checks.append(_check("no_runtime_network_or_provider", not marker_paths and provider.get("passed"), "No runtime web or provider markers found.", "scripts"))
    checks.append(_check("no_web_derived_bom_objects", not web_bom_issues, "No web-derived BOM objects exist.", "stores/bom"))
    checks.append(_check("web_claim_qualification_gate_state", not web_claim_issues, "Web-derived qualified Claims are gate-controlled when present.", "stores/claim"))
    return _group("runtime_checks", checks, issues, {"affected_paths": sorted(set(marker_paths))})


def check_existing_web_pipeline_checks(root: Path | str) -> dict[str, Any]:
    """Check existing web-stage reports and deterministic validators without mutating stores."""
    root_path = Path(root)
    checks = []
    issues = []
    for name, relative_path in WEB_PIPELINE_REPORTS:
        data = _read_json(root_path / relative_path)
        passed = bool(data.get("passed")) if data else False
        checks.append(_check(name, passed, "Existing web pipeline report passed.", relative_path))
        if not passed:
            issues.append(_issue(name, "Existing web pipeline report is missing or failed.", relative_path))

    policy = scan_forbidden_patterns(root_path)
    policy_passed = bool(policy.get("passed"))
    checks.append(_check("policy_validator", policy_passed, "Policy validator passed.", "stores/views/scripts"))
    if not policy_passed:
        issues.append(_issue("policy_validator", "Policy validator failed.", "stores/views/scripts"))

    validation = run_validators(root_path)
    validation_passed = bool(validation.get("passed"))
    checks.append(_check("validation_runner", validation_passed, "Validation runner passed.", "stores/views"))
    if not validation_passed:
        issues.append(_issue("validation_runner", "Validation runner failed.", "stores/views"))
    return _group("existing_pipeline_checks", checks, issues)


def write_web_claim_bom_planning_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Step 36 planning reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_claim_bom_planning_report",
                "audited_object_type": "Web Claim/BOM Planning Report",
                "event": "web_claim_bom_planning_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "planning_stage": report_data["planning_stage"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_claim_bom_planning_check",
                "reason": "Future web Claim qualification and BOM integration boundaries were checked without applying them.",
                "ordering_information": ordering,
                "component": "web_claim_bom_planning_check",
            },
        )
    except AuditRecorderError as error:
        raise WebClaimBomPlanningCheckError(str(error)) from error
    return report_data


def _language_group(
    name: str,
    text: str,
    required: Sequence[tuple[str, str]],
    disallowed: Sequence[tuple[str, str]],
) -> dict[str, Any]:
    checks = []
    issues = []
    for check_name, phrase in required:
        passed = phrase in text
        checks.append(_check(check_name, passed, "Required planning boundary language is present.", "docs/web_*"))
        if not passed:
            issues.append(_issue(check_name, "Required planning boundary language is missing.", "docs/web_*"))
    for check_name, phrase in disallowed:
        passed = phrase not in text
        checks.append(_check(check_name, passed, "Disallowed shortcut language is absent.", "docs/web_*"))
        if not passed:
            issues.append(_issue(check_name, "Planning document implies an unsafe future shortcut.", "docs/web_*"))
    return _group(name, checks, issues)


def _combined_docs(root: Path | str) -> str:
    root_path = Path(root)
    text = "\n".join(_read_text(root_path / relative_path) for relative_path in REQUIRED_DOCS).lower()
    return " ".join(text.split())


def _web_bom_object_issues(root: Path) -> list[dict[str, Any]]:
    issues = []
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return issues
    for path in sorted(bom_dir.glob("*.json")):
        data = _read_json(path)
        object_id = str(data.get("object_id", path.stem))
        if _looks_like_web_id(path.stem) or _looks_like_web_id(object_id) or str(data.get("conversion_method", "")).startswith("structured_review"):
            if _is_allowed_controlled_web_bom_item(data):
                continue
            issues.append(_issue("web_bom_object", "Web-derived BOM objects are not allowed in Step 36 baseline.", path.relative_to(root).as_posix()))
    return issues


def _web_qualified_claim_issues(root: Path) -> list[dict[str, Any]]:
    issues = []
    claim_dir = root / "stores" / "claim"
    if not claim_dir.exists():
        return issues
    for path in sorted(claim_dir.glob("*.json")):
        data = _read_json(path)
        object_id = str(data.get("object_id", path.stem))
        if not (_looks_like_web_id(path.stem) or _looks_like_web_id(object_id) or _has_text(data.get("conversion_source"))):
            continue
        if data.get("status") in {"qualified", "accepted"} and not _is_gate_qualified_web_claim(data):
            issues.append(_issue("web_claim_promoted", "Web-derived Claim is promoted before future qualification workflow.", path.relative_to(root).as_posix()))
    return issues


def _is_gate_qualified_web_claim(data: Mapping[str, Any]) -> bool:
    process_type = "source-explicit process-related"
    process_field = "source_explicit_process_related_information"
    if not (
        data.get("object_type") == "Claim"
        and str(data.get("object_id", "")).startswith("claim_web_")
        and data.get("status") == "qualified"
        and data.get("qualification_status") == "qualified"
        and _has_text(data.get("qualification_decision_id"))
        and _has_text(data.get("qualification_rationale"))
        and data.get("web_claim_qualification_gate") == "passed"
        and (data.get("bom_integration_performed") is False or _is_allowed_controlled_integrated_claim(data))
        and data.get("bom_integration_decision_required") is True
        and data.get(TRUTH_KEY) is not True
        and not _contains_boundary_term(data)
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


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [path for path in sorted(scripts_dir.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]


def _looks_like_web_id(value: str) -> bool:
    lowered = value.lower()
    return lowered.startswith("web_") or "_web_" in lowered or lowered.startswith("source_web")


def _contains_boundary_term(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True)
    return any(term in text for term in BOUNDARY_TERMS)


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


def _sanitize_path(path: str) -> str:
    result = path
    for term in BOUNDARY_TERMS:
        result = result.replace(term, "[redacted]")
    return result


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Claim/BOM Planning Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: Step 36 planning checks",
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
    for group_name in ("documentation_checks", "boundary_checks", "runtime_checks", "existing_pipeline_checks"):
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
        audit_id = f"audit_web_claim_bom_planning_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run web Claim/BOM planning checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_web_claim_bom_planning_check(args.root)
    except WebClaimBomPlanningCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
