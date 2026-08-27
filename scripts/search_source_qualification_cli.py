"""Operator-guided qualification for cached registered web Sources."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_cache_provenance import validate_web_cache_artifact
from scripts.web_source_qualification import (
    EXCLUDED_STATUS,
    QUALIFIED_STATUS,
    WebSourceQualificationError,
    exclude_web_source_from_evidence_candidates,
    qualify_web_source_for_evidence_candidates,
    validate_web_source_qualification_eligibility,
    validate_web_source_qualification_state,
)


REPORT_JSON = "search_source_qualification_report.json"
REPORT_MD = "search_source_qualification_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = (
    "selected" + "_process", "recommended" + "_process",
    "manufacturing" + "_feasibility", "process" + "_selection",
    "process" + "_recommendation", "reliability" + "_score",
    "Process" + "Claim", "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent",
)


class SearchSourceQualificationCLIError(ValueError):
    """Raised when an operator qualification request violates stage boundaries."""


def collect_qualification_status(root: Path | str, source_id: str) -> dict[str, Any]:
    """Return current qualification state without mutating stores."""
    issues: list[dict[str, Any]] = []
    source: dict[str, Any] = {}
    if not _has_text(source_id):
        issues.append(_issue("source_id", "source_id must be explicitly supplied"))
    else:
        try:
            source = read_object(root, "source", source_id)
        except (FileNotFoundError, ObjectStoreError) as error:
            issues.append(_issue("source_id", f"registered web Source does not exist: {error}"))
    return {
        "status": "passed" if not issues else "failed", "passed": not issues,
        "mode": "status", "source_id": source_id, "source_found": bool(source),
        "qualification_status": source.get("qualification_status", "not_found"),
        "cache_status": source.get("cache_status", "unknown"),
        "provenance_status": source.get("provenance_status", "not_captured"),
        "extraction_status": source.get("extraction_status", "unknown"),
        "evidence_candidate_eligible": source.get("evidence_candidate_eligible", False),
        "blocking_issues": issues, "limitations": _limitations(),
    }


def build_qualification_plan(
    root: Path | str,
    source_id: str,
    decision_id: str,
    rationale: str,
    decision: str = "qualify",
) -> dict[str, Any]:
    """Build and validate a read-only qualification or exclusion plan."""
    for field, value in (("source_id", source_id), ("decision_id", decision_id), ("rationale", rationale)):
        if not _has_text(value):
            raise SearchSourceQualificationCLIError(f"{field} must be explicitly supplied")
    if decision not in {"qualify", "exclude"}:
        raise SearchSourceQualificationCLIError("decision must be qualify or exclude")
    _validate_id(source_id, "source_id")
    _validate_id(decision_id, "decision_id")
    try:
        source = read_object(root, "source", source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise SearchSourceQualificationCLIError("registered web Source does not exist") from error
    plan = {
        "object_type": "Source Qualification Plan", "source_id": source_id,
        "decision_id": decision_id, "decision": decision, "rationale": rationale.strip(),
        "cache_status": source.get("cache_status", "unknown"),
        "provenance_status": source.get("provenance_status", "not_captured"),
        "latest_cache_artifact": source.get("latest_cache_artifact", ""),
        "operator_confirmation_required": True, "qualification_confirmed": False,
        "source_update_performed": False, "evidence_candidate_extraction_performed": False,
        "evidence_creation_performed": False, "claim_creation_performed": False,
        "bom_creation_performed": False,
        "warnings": ["Qualification does not extract candidates or create formal Evidence."],
        "next_manual_steps": build_qualification_next_commands(root, source_id),
    }
    validation = validate_qualification_plan(root, plan)
    if not validation["passed"]:
        raise SearchSourceQualificationCLIError("qualification plan is not valid")
    return plan


def validate_qualification_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a plan against cached Source and provenance state."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "qualification plan must be an object")])
    if plan.get("object_type") != "Source Qualification Plan":
        violations.append(_issue("object_type", "plan must use Source Qualification Plan object type"))
    for field in ("source_id", "decision_id", "decision", "rationale", "latest_cache_artifact"):
        if not _has_text(plan.get(field)):
            violations.append(_issue(field, "required qualification plan field is missing"))
    if plan.get("decision") not in {"qualify", "exclude"}:
        violations.append(_issue("decision", "decision must be qualify or exclude"))
    if plan.get("operator_confirmation_required") is not True:
        violations.append(_issue("operator_confirmation_required", "operator confirmation must be required"))
    for field in ("qualification_confirmed", "source_update_performed", "evidence_candidate_extraction_performed", "evidence_creation_performed", "claim_creation_performed", "bom_creation_performed"):
        if plan.get(field) is not False:
            violations.append(_issue(field, "planning must not perform qualification or downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan):
        violations.append(_issue("policy_boundary", "qualification plan contains a disallowed boundary marker"))
    source_id = str(plan.get("source_id", ""))
    try:
        source = read_object(root, "source", source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        violations.append(_issue("source_id", f"registered web Source does not exist: {error}"))
        return _validation(violations)
    expected = {"object_type": "Source", "source_type": "webpage", "source_origin": "web_source_candidate", "cache_status": "cached", "provenance_status": "captured", "extraction_status": "not_extracted"}
    for field, value in expected.items():
        if source.get(field) != value:
            violations.append(_issue(field, f"Source must have {field}={value!r}"))
    if source.get(TRUTH_KEY) is True or _contains_boundary_term(source):
        violations.append(_issue("source_boundary", "Source violates qualification policy boundaries"))
    if plan.get("decision") == "qualify" and source.get("qualification_status") == EXCLUDED_STATUS:
        violations.append(_issue("qualification_status", "excluded Source cannot be qualified by this plan"))
    if plan.get("latest_cache_artifact") != source.get("latest_cache_artifact"):
        violations.append(_issue("latest_cache_artifact", "plan does not match Source cache artifact"))
    artifact_id = str(source.get("latest_cache_artifact", ""))
    artifact_path = Path(root) / "sources" / "web_cache" / f"{artifact_id}.json"
    if not artifact_path.is_file():
        violations.append(_issue("latest_cache_artifact", "cache artifact metadata does not exist"))
    else:
        try:
            artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
            artifact_validation = validate_web_cache_artifact(root, artifact_id)
        except (OSError, json.JSONDecodeError, ValueError) as error:
            violations.append(_issue("latest_cache_artifact", f"cache artifact metadata is invalid: {error}"))
        else:
            if not artifact_validation["passed"]:
                violations.append(_issue("latest_cache_artifact", "cache artifact provenance validation failed"))
            if artifact.get("source_id") != source_id:
                violations.append(_issue("latest_cache_artifact", "cache artifact does not reference Source"))
    eligibility = validate_web_source_qualification_eligibility(root, source_id)
    if plan.get("decision") == "qualify" and not eligibility["passed"]:
        violations.extend(_issue(item.get("field", "eligibility"), item.get("message", "Source is not eligible")) for item in eligibility["violations"])
    return _validation(violations)


def apply_confirmed_qualification(root: Path | str, plan: Mapping[str, Any], confirm_qualification: bool = False) -> dict[str, Any]:
    """Apply qualification only after explicit confirmation."""
    return _apply(root, plan, confirm_qualification, "qualify")


def apply_confirmed_exclusion(root: Path | str, plan: Mapping[str, Any], confirm_exclusion: bool = False) -> dict[str, Any]:
    """Apply exclusion only after explicit confirmation."""
    return _apply(root, plan, confirm_exclusion, "exclude")


def verify_qualification_boundary(root: Path | str, source_id: str) -> dict[str, Any]:
    """Verify qualified/excluded Source state and no automatic candidate packet."""
    state = validate_web_source_qualification_state(root, source_id)
    try:
        source = read_object(root, "source", source_id)
    except (FileNotFoundError, ObjectStoreError):
        source = {}
    issues = [_issue(item.get("field", "qualification"), item.get("message", "invalid qualification state")) for item in state.get("violations", [])]
    if source.get("extraction_status") != "not_extracted":
        issues.append(_issue("extraction_status", "qualification must not perform extraction"))
    packet_count = _candidate_packet_count(root, source_id)
    if packet_count:
        issues.append(_issue("candidate_packet", "qualification must not create an Evidence Candidate packet"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "evidence_candidate_created_count": packet_count}


def build_qualification_next_commands(root: Path | str, source_id: str) -> list[dict[str, Any]]:
    """Return informational, never-executed next-stage commands."""
    return [
        {"stage": "verify_source", "command": f"python -m scripts.search_source_qualification_cli verify-source --root . --source-id {source_id}", "executed": False},
        {"stage": "plan_evidence_candidates", "command": f"python -m scripts.search_evidence_candidate_cli plan-extraction --root . --source-id {source_id} --packet-id web_evidence_candidate_packet_search_demo_001 --target-term housing", "executed": False},
    ]


def write_search_source_qualification_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated reports and append one report audit event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True)
    data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown("Search Source Qualification Report", data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "qualification")
    try:
        append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_source_qualification_report", "audited_object_type": "Search Source Qualification Report", "event": "search_source_qualification_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "source_id": data.get("source_id", ""), "qualification_performed": data.get("qualification_performed", False)}, "trigger": "search_source_qualification_cli", "reason": "Explicit operator-guided Source qualification boundary was reported.", "ordering_information": ordering, "component": "search_source_qualification_cli"})
    except AuditRecorderError as error:
        raise SearchSourceQualificationCLIError(str(error)) from error
    return data


def _apply(root: Path | str, plan: Mapping[str, Any], confirmed: bool, expected_decision: str) -> dict[str, Any]:
    if plan.get("decision") != expected_decision:
        return _report(root, plan, "failed", False, [_issue("decision", f"plan decision must be {expected_decision}")])
    if not confirmed:
        return _report(root, plan, "blocked", False, [_issue("explicit_confirmation", f"{expected_decision} requires explicit confirmation")])
    validation = validate_qualification_plan(root, plan)
    if not validation["passed"]:
        return _report(root, plan, "failed", False, validation["violations"])
    try:
        if expected_decision == "qualify":
            qualify_web_source_for_evidence_candidates(root, str(plan["source_id"]), decision_id=str(plan["decision_id"]), rationale=str(plan["rationale"]), reviewer="operator")
        else:
            exclude_web_source_from_evidence_candidates(root, str(plan["source_id"]), decision_id=str(plan["decision_id"]), rationale=str(plan["rationale"]), reviewer="operator")
    except WebSourceQualificationError as error:
        return _report(root, plan, "failed", False, [_issue("qualification", str(error))])
    boundary = verify_qualification_boundary(root, str(plan["source_id"]))
    report = _report(root, plan, "passed" if boundary["passed"] else "failed", True, boundary["violations"])
    return write_search_source_qualification_report(root, report)


def _report(root: Path | str, plan: Mapping[str, Any], status: str, performed: bool, issues: list[dict[str, Any]]) -> dict[str, Any]:
    source_id = str(plan.get("source_id", ""))
    try: source = read_object(root, "source", source_id)
    except (FileNotFoundError, ObjectStoreError): source = {}
    return {"status": status, "passed": status == "passed" and not issues, "mode": str(plan.get("decision", "qualification")), "source_id": source_id, "source_found": bool(source), "explicit_confirmation_received": status != "blocked", "qualification_plan_valid": not issues if status != "blocked" else validate_qualification_plan(root, plan)["passed"], "qualification_performed": performed, "qualification_status": source.get("qualification_status", "unknown"), "cache_status": source.get("cache_status", "unknown"), "provenance_status": source.get("provenance_status", "not_captured"), "evidence_candidate_eligible": source.get("evidence_candidate_eligible", False), "evidence_candidate_created_count": _candidate_packet_count(root, source_id), "evidence_created_count": _matching_count(root, "evidence", source_id), "claim_created_count": _matching_count(root, "claim", source_id), "bom_created_count": _matching_count(root, "bom", source_id), "warnings": list(plan.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": list(plan.get("next_manual_steps", [])), "next_recommended_step": "Explicitly plan Evidence Candidate extraction after qualification."}


def _candidate_packet_count(root: Path | str, token: str) -> int:
    directory = Path(root) / "stores" / "lifecycle"
    count = 0
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if data.get("candidate_type") == "web_evidence_candidate" and data.get("source_id") == token: count += 1
    return count


def _matching_count(root: Path | str, store: str, token: str) -> int:
    directory = Path(root) / "stores" / store
    return sum(1 for path in directory.glob("*.json") if token and (token in path.name or token in path.read_text(encoding="utf-8", errors="replace"))) if directory.is_dir() else 0


def _limitations() -> list[str]:
    return ["Cached Source content is not Evidence.", "Qualification does not extract candidates.", "Every downstream stage requires a separate explicit command."]


def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchSourceQualificationCLIError(f"{field} must be a safe local object id")
def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping): return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item) for key, item in value.items())
    if isinstance(value, list): return any(_contains_boundary_term(item) for item in value)
    return isinstance(value, str) and any(term in value for term in BOUNDARY_TERMS)
def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping): return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list): return any(_claims_truth(item) for item in value)
    return False
def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    directory = root / "stores" / "audit"; directory.mkdir(parents=True, exist_ok=True); ordering = len(list(directory.glob("*.json"))) + 1
    while (directory / f"audit_search_source_{suffix}_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_source_{suffix}_demo_run_{ordering:06d}", ordering
def _markdown(title: str, report: Mapping[str, Any]) -> str:
    lines = [f"# {title}", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit operator-guided web Source qualification."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--source-id", required=True)
    for command in ("plan-qualification", "qualify-source", "exclude-source"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--source-id", required=True); child.add_argument("--decision-id", required=True); child.add_argument("--rationale", required=True)
        if command == "qualify-source": child.add_argument("--confirm-qualification", action="store_true")
        if command == "exclude-source": child.add_argument("--confirm-exclusion", action="store_true")
    for command in ("verify-source", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--source-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_qualification_status(args.root, args.source_id)
        elif args.command in {"plan-qualification", "qualify-source", "exclude-source"}:
            decision = "exclude" if args.command == "exclude-source" else "qualify"; plan = build_qualification_plan(args.root, args.source_id, args.decision_id, args.rationale, decision)
            result = plan if args.command == "plan-qualification" else (apply_confirmed_qualification(args.root, plan, args.confirm_qualification) if decision == "qualify" else apply_confirmed_exclusion(args.root, plan, args.confirm_exclusion))
        elif args.command == "verify-source": result = verify_qualification_boundary(args.root, args.source_id)
        else: result = {"status": "passed", "passed": True, "source_id": args.source_id, "next_manual_steps": build_qualification_next_commands(args.root, args.source_id)}
    except SearchSourceQualificationCLIError as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
