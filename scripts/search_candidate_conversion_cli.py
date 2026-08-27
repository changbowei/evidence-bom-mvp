"""Operator-guided application of accepted web candidate Review Decisions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_candidate_review_applier import (
    WebCandidateReviewApplierError,
    apply_web_candidate_review_decision,
    validate_web_candidate_conversion_outputs,
    validate_web_candidate_review_decision,
)


REPORT_JSON = "search_candidate_conversion_report.json"
REPORT_MD = "search_candidate_conversion_report.md"
DECISION_PREFIX = "web_candidate_review_decision_search_"
PROCESS_CLAIM_TYPE = "source-explicit process-related"
PROCESS_FIELD = "source_explicit_process_related_information"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = (
    "selected" + "_process", "recommended" + "_process",
    "manufacturing" + "_feasibility", "process" + "_selection",
    "process" + "_recommendation", "reliability" + "_score",
    "Process" + "Claim", "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent",
)


class SearchCandidateConversionCLIError(ValueError):
    """Raised when explicit candidate conversion violates stage boundaries."""


def collect_conversion_status(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Return read-only conversion readiness for a recorded Review Decision."""
    issues: list[dict[str, Any]] = []
    decision: dict[str, Any] = {}
    try:
        decision = read_object(root, "review", decision_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        issues.append(_issue("decision_id", f"Review Decision does not exist: {error}"))
    if decision:
        validation = _validate_decision_for_conversion(root, decision, require_targets_absent=False)
        issues.extend(validation["violations"])
    application_id = _application_id(decision_id, decision)
    return {
        "status": "passed" if not issues else "failed", "passed": not issues, "mode": "status",
        "decision_id": decision_id, "decision_found": bool(decision), "application_id": application_id,
        "application_exists": (Path(root) / "stores" / "review" / f"{application_id}.json").exists(),
        "accepted_evidence_candidate_count": _action_count(decision.get("evidence_candidate_decisions", []), "accept_for_conversion"),
        "accepted_claim_candidate_count": _action_count(decision.get("claim_candidate_decisions", []), "accept_for_conversion"),
        "blocking_issues": issues, "limitations": _limitations(),
    }


def build_conversion_plan(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Build a read-only candidate conversion plan from a recorded decision."""
    if not _has_text(decision_id):
        raise SearchCandidateConversionCLIError("decision_id must be explicitly supplied")
    _validate_id(decision_id, "decision_id")
    try:
        decision = read_object(root, "review", decision_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise SearchCandidateConversionCLIError("Review Decision does not exist") from error
    validation = _validate_decision_for_conversion(root, decision, require_targets_absent=True)
    if not validation["passed"]:
        raise SearchCandidateConversionCLIError("Review Decision is not eligible for conversion")
    evidence_decisions = list(decision.get("evidence_candidate_decisions", [])); claim_decisions = list(decision.get("claim_candidate_decisions", []))
    accepted_evidence = [item for item in evidence_decisions if item.get("decision") == "accept_for_conversion"]
    accepted_claims = [item for item in claim_decisions if item.get("decision") == "accept_for_conversion"]
    rejected = [str(item.get("evidence_candidate_id") or item.get("claim_candidate_id")) for item in evidence_decisions + claim_decisions if item.get("decision") == "reject"]
    deferred = [str(item.get("evidence_candidate_id") or item.get("claim_candidate_id")) for item in evidence_decisions + claim_decisions if item.get("decision") in {"defer", "request_more_context"}]
    plan = {
        "object_type": "Candidate Conversion Plan", "decision_id": decision_id,
        "review_packet_id": str(decision.get("review_packet_id", "")),
        "accepted_evidence_candidate_ids": [str(item.get("evidence_candidate_id", "")) for item in accepted_evidence],
        "accepted_claim_candidate_ids": [str(item.get("claim_candidate_id", "")) for item in accepted_claims],
        "rejected_candidate_ids": rejected, "deferred_candidate_ids": deferred,
        "proposed_evidence_object_ids": [str(item.get("target_evidence_object_id", "")) for item in accepted_evidence],
        "proposed_claim_object_ids": [str(item.get("target_claim_object_id", "")) for item in accepted_claims],
        "operator_confirmation_required": True, "conversion_confirmed": False,
        "evidence_conversion_count": len(accepted_evidence), "claim_conversion_count": len(accepted_claims),
        "review_application_created": False, "formal_evidence_created": False, "formal_claim_created": False,
        "claim_qualification_performed": False, "bom_integration_performed": False,
        "warnings": ["Converted Claims remain candidate and unqualified."],
        "next_manual_steps": build_conversion_next_commands(root, _application_id(decision_id, decision)),
    }
    plan_validation = validate_conversion_plan(root, plan)
    if not plan_validation["passed"]:
        raise SearchCandidateConversionCLIError("Candidate conversion plan is invalid")
    return plan


def validate_conversion_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate conversion authorization, targets, dependencies, and no prior writes."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "conversion plan must be an object")])
    if plan.get("object_type") != "Candidate Conversion Plan":
        violations.append(_issue("object_type", "plan must use Candidate Conversion Plan"))
    for field in ("decision_id", "review_packet_id"):
        if not _has_text(plan.get(field)): violations.append(_issue(field, "required conversion-plan field is missing"))
    if plan.get("operator_confirmation_required") is not True:
        violations.append(_issue("operator_confirmation_required", "explicit operator confirmation must be required"))
    for field in ("conversion_confirmed", "review_application_created", "formal_evidence_created", "formal_claim_created", "claim_qualification_performed", "bom_integration_performed"):
        if plan.get(field) is not False: violations.append(_issue(field, "planning must not perform conversion or downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan): violations.append(_issue("policy_boundary", "conversion plan contains a disallowed boundary marker"))
    try:
        decision = read_object(root, "review", str(plan.get("decision_id", "")))
    except (FileNotFoundError, ObjectStoreError) as error:
        violations.append(_issue("decision_id", f"Review Decision does not exist: {error}")); return _validation(violations)
    validation = _validate_decision_for_conversion(root, decision, require_targets_absent=True)
    violations.extend(validation["violations"])
    expected = _expected_plan_fields(decision)
    for field, value in expected.items():
        if plan.get(field) != value: violations.append(_issue(field, "plan does not match the recorded Review Decision"))
    return _validation(violations)


def execute_confirmed_conversion(root: Path | str, decision_id: str, confirm_conversion: bool = False) -> dict[str, Any]:
    """Apply accepted candidate conversions only after explicit confirmation."""
    if not confirm_conversion:
        try: plan = build_conversion_plan(root, decision_id)
        except SearchCandidateConversionCLIError:
            plan = {"decision_id": decision_id, "review_packet_id": "", "evidence_conversion_count": 0, "claim_conversion_count": 0, "rejected_candidate_ids": [], "deferred_candidate_ids": []}
        return _conversion_report(root, plan, "blocked", None, [_issue("explicit_confirmation", "conversion requires --confirm-conversion")])
    try:
        plan = build_conversion_plan(root, decision_id)
    except SearchCandidateConversionCLIError as error:
        return _conversion_report(root, {"decision_id": decision_id}, "failed", None, [_issue("conversion_plan", str(error))])
    validation = validate_conversion_plan(root, plan)
    if not validation["passed"]:
        return _conversion_report(root, plan, "failed", None, validation["violations"])
    try:
        application = apply_web_candidate_review_decision(root, decision_id)
    except WebCandidateReviewApplierError as error:
        return _conversion_report(root, plan, "failed", None, [_issue("conversion_application", str(error))])
    boundary = verify_conversion_outputs(root, str(application["object_id"]))
    report = _conversion_report(root, plan, "passed" if boundary["passed"] else "failed", application, boundary["violations"])
    report["process_boundary_preserved"] = boundary.get("process_boundary_preserved", False)
    return write_search_candidate_conversion_report(root, report)


def verify_conversion_outputs(root: Path | str, application_id: str) -> dict[str, Any]:
    """Verify formal candidate objects and conversion-only application boundaries."""
    issues: list[dict[str, Any]] = []
    try:
        application = read_object(root, "review", application_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        return _validation([_issue("application_id", f"Review Application does not exist: {error}")])
    validation = validate_web_candidate_conversion_outputs(root, application)
    issues.extend(_issue(item.get("field", "application"), item.get("message", "invalid conversion output")) for item in validation.get("violations", []))
    process_preserved = True
    for evidence_id in application.get("converted_evidence_objects", []):
        try: evidence = read_object(root, "evidence", str(evidence_id))
        except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue("converted_evidence", str(error))); continue
        if evidence.get("object_type") != "Evidence" or evidence.get("status") != "candidate": issues.append(_issue("converted_evidence", "converted Evidence must remain candidate Evidence"))
        for field in ("content", "source_location", "source_location_detail", "conversion_source", "review_decision_id"):
            if not evidence.get(field): issues.append(_issue(f"converted_evidence.{field}", "converted Evidence must preserve review provenance"))
    for claim_id in application.get("converted_claim_objects", []):
        try: claim = read_object(root, "claim", str(claim_id))
        except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue("converted_claim", str(error))); continue
        if claim.get("object_type") != "Claim" or claim.get("status") == "qualified": issues.append(_issue("converted_claim", "converted Claim must remain an unqualified normal Claim"))
        supporting = list(claim.get("supporting_evidence", []))
        if not supporting or any("candidate" in str(value) for value in supporting): issues.append(_issue("supporting_evidence", "converted Claims must support formal Evidence IDs"))
        if claim.get("claim_type") == PROCESS_CLAIM_TYPE:
            safe = claim.get("target_field_or_relation") == PROCESS_FIELD and "process_boundary" in list(claim.get("risk_flags", [])) and claim.get("object_type") == "Claim"
            process_preserved = process_preserved and safe
            if not safe: issues.append(_issue("process_boundary", "source-explicit process-related Claim boundary was not preserved"))
    for field in ("claim_qualification_performed", "bom_integration_performed", "conflict_resolution_performed", "unknown_closure_performed"):
        if application.get(field) is not False: issues.append(_issue(field, "conversion application must not perform downstream work"))
    decision_token = str(application.get("review_decision_id", ""))
    for store in ("bom", "conflict", "unknown_gap"):
        if any(decision_token and decision_token in json.dumps(item) for item in _json_objects(Path(root) / "stores" / store)):
            issues.append(_issue(store, "conversion created a forbidden downstream object"))
    if _claims_truth(application) or _contains_boundary_term(application): issues.append(_issue("policy_boundary", "conversion output contains a disallowed boundary marker"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "process_boundary_preserved": process_preserved}


def build_conversion_next_commands(root: Path | str, application_id: str) -> list[dict[str, Any]]:
    """Return informational post-conversion commands without executing them."""
    return [
        {"stage": "verify_application", "command": f"python -m scripts.search_candidate_conversion_cli verify-application --root . --application-id {application_id}", "executed": False},
        {"stage": "claim_qualification", "command": "Plan a separate operator-confirmed Claim qualification step.", "executed": False},
    ]


def write_search_candidate_conversion_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated conversion reports and one append-only report event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_candidate_conversion_report", "audited_object_type": "Search Candidate Conversion Report", "event": "search_candidate_conversion_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "application_id": data.get("application_id", ""), "converted_evidence_count": data.get("converted_evidence_count", 0), "converted_claim_count": data.get("converted_claim_count", 0)}, "trigger": "search_candidate_conversion_cli", "reason": "Explicit reviewed candidate conversion boundary was reported.", "ordering_information": ordering, "component": "search_candidate_conversion_cli"})
    except AuditRecorderError as error: raise SearchCandidateConversionCLIError(str(error)) from error
    return data


def _validate_decision_for_conversion(root: Path | str, decision: Mapping[str, Any], require_targets_absent: bool) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    base = validate_web_candidate_review_decision(root, decision)
    violations.extend(_issue(item.get("field", "review_decision"), item.get("message", "invalid Review Decision")) for item in base.get("violations", []))
    if decision.get("object_type") != "Review Decision" or decision.get("decision_type") != "web_candidate_conversion_decision" or decision.get("status") != "decision_recorded": violations.append(_issue("review_decision", "recorded web candidate conversion decision is required"))
    if not str(decision.get("object_id", "")).startswith(DECISION_PREFIX): violations.append(_issue("object_id", f"decision ID must start with {DECISION_PREFIX}"))
    if decision.get("conversion_authorized") is not True: violations.append(_issue("conversion_authorized", "conversion must be explicitly authorized"))
    if decision.get("bom_integration_authorized") is not False: violations.append(_issue("bom_integration_authorized", "BOM integration must remain unauthorized"))
    for field in ("claim_qualification_performed", "bom_integration_performed", "conflict_resolution_performed", "unknown_closure_performed"):
        if decision.get(field) is True: violations.append(_issue(field, "Review Decision must not claim downstream application work"))
    try:
        packet = read_object(root, "review", str(decision.get("review_packet_id", "")))
    except (FileNotFoundError, ObjectStoreError):
        packet = {}
    expected_evidence_ids = {str(item.get("evidence_candidate_id", "")) for item in packet.get("evidence_candidates", []) if isinstance(item, Mapping)}
    expected_claim_ids = {str(item.get("claim_candidate_id", "")) for item in packet.get("claim_candidates", []) if isinstance(item, Mapping)}
    claim_index = {str(item.get("claim_candidate_id", "")): item for item in packet.get("claim_candidates", []) if isinstance(item, Mapping)}
    actual_evidence_ids = [str(item.get("evidence_candidate_id", "")) for item in decision.get("evidence_candidate_decisions", []) if isinstance(item, Mapping)]
    actual_claim_ids = [str(item.get("claim_candidate_id", "")) for item in decision.get("claim_candidate_decisions", []) if isinstance(item, Mapping)]
    if set(actual_evidence_ids) != expected_evidence_ids or len(actual_evidence_ids) != len(expected_evidence_ids): violations.append(_issue("evidence_candidate_decisions", "decision must cover every Evidence Candidate exactly once"))
    if set(actual_claim_ids) != expected_claim_ids or len(actual_claim_ids) != len(expected_claim_ids): violations.append(_issue("claim_candidate_decisions", "decision must cover every Claim Candidate exactly once"))
    accepted_evidence = {str(item.get("evidence_candidate_id", "")) for item in decision.get("evidence_candidate_decisions", []) if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion" and item.get("conversion_allowed") is True}
    for item in decision.get("claim_candidate_decisions", []):
        if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion":
            required = {str(value) for value in item.get("required_evidence_candidate_ids", [])}
            if not required.issubset(accepted_evidence): violations.append(_issue("required_evidence_candidate_ids", "accepted Claim Candidate requires accepted Evidence Candidates"))
            candidate = claim_index.get(str(item.get("claim_candidate_id", "")), {})
            expected_required = {str(value) for value in candidate.get("evidence_candidate_refs", [])}
            primary = str(candidate.get("evidence_candidate_id", ""))
            if primary: expected_required.add(primary)
            if required != expected_required: violations.append(_issue("required_evidence_candidate_ids", "accepted Claim dependencies must match the reviewed Claim Candidate"))
    application_id = _application_id(str(decision.get("object_id", "")), decision)
    if require_targets_absent and (Path(root) / "stores" / "review" / f"{application_id}.json").exists(): violations.append(_issue("application_id", "Review Application already exists"))
    if require_targets_absent:
        for store, entries, field in (("evidence", decision.get("evidence_candidate_decisions", []), "target_evidence_object_id"), ("claim", decision.get("claim_candidate_decisions", []), "target_claim_object_id")):
            for item in entries:
                if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion":
                    target = str(item.get(field, ""))
                    if (Path(root) / "stores" / store / f"{target}.json").exists(): violations.append(_issue(field, f"target {store} object already exists"))
    if _claims_truth(decision) or _contains_boundary_term(decision): violations.append(_issue("policy_boundary", "Review Decision contains a disallowed boundary marker"))
    return _validation(violations)


def _expected_plan_fields(decision: Mapping[str, Any]) -> dict[str, Any]:
    evidence = list(decision.get("evidence_candidate_decisions", [])); claims = list(decision.get("claim_candidate_decisions", [])); accepted_e = [item for item in evidence if item.get("decision") == "accept_for_conversion"]; accepted_c = [item for item in claims if item.get("decision") == "accept_for_conversion"]; combined = evidence + claims
    return {"review_packet_id": str(decision.get("review_packet_id", "")), "accepted_evidence_candidate_ids": [str(item.get("evidence_candidate_id", "")) for item in accepted_e], "accepted_claim_candidate_ids": [str(item.get("claim_candidate_id", "")) for item in accepted_c], "rejected_candidate_ids": [str(item.get("evidence_candidate_id") or item.get("claim_candidate_id")) for item in combined if item.get("decision") == "reject"], "deferred_candidate_ids": [str(item.get("evidence_candidate_id") or item.get("claim_candidate_id")) for item in combined if item.get("decision") in {"defer", "request_more_context"}], "proposed_evidence_object_ids": [str(item.get("target_evidence_object_id", "")) for item in accepted_e], "proposed_claim_object_ids": [str(item.get("target_claim_object_id", "")) for item in accepted_c], "evidence_conversion_count": len(accepted_e), "claim_conversion_count": len(accepted_c)}


def _conversion_report(root: Path | str, plan: Mapping[str, Any], status: str, application: Mapping[str, Any] | None, issues: list[dict[str, Any]]) -> dict[str, Any]:
    app = dict(application or {}); decision_id = str(plan.get("decision_id", "")); application_id = str(app.get("object_id") or f"web_candidate_review_application_{decision_id}")
    return {"status": status, "passed": status == "passed" and not issues, "mode": "apply_conversion", "decision_id": decision_id, "application_id": application_id, "explicit_confirmation_received": status != "blocked", "conversion_plan_valid": status == "passed" or (status == "blocked" and bool(plan.get("review_packet_id"))), "conversion_performed": bool(app), "converted_evidence_count": len(app.get("converted_evidence_objects", [])), "converted_claim_count": len(app.get("converted_claim_objects", [])), "rejected_candidate_count": len(app.get("rejected_candidates", plan.get("rejected_candidate_ids", []))), "deferred_candidate_count": len(app.get("deferred_candidates", plan.get("deferred_candidate_ids", []))), "claim_qualification_performed_count": 1 if app.get("claim_qualification_performed") is True else 0, "bom_integration_performed_count": 1 if app.get("bom_integration_performed") is True else 0, "bom_created_count": 0, "process_boundary_preserved": False, "warnings": list(plan.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": build_conversion_next_commands(root, application_id), "next_recommended_step": "Plan separate Claim qualification; BOM integration remains deferred."}


def _application_id(decision_id: str, decision: Mapping[str, Any]) -> str: return str(decision.get("target_review_application_id") or f"web_candidate_review_application_{decision_id}")
def _action_count(items: Any, action: str) -> int: return sum(1 for item in items or [] if isinstance(item, Mapping) and item.get("decision") == action)
def _json_objects(directory: Path) -> list[dict[str, Any]]:
    result = []
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if isinstance(data, dict): result.append(data)
    return result
def _limitations() -> list[str]: return ["Conversion creates candidate Evidence and unqualified candidate Claims only.", "Rejected and deferred candidates create no formal objects.", "Claim qualification and BOM integration remain separate explicit stages."]
def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchCandidateConversionCLIError(f"{field} must be a safe local object id")
def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping): return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item) for key, item in value.items())
    if isinstance(value, list): return any(_contains_boundary_term(item) for item in value)
    return isinstance(value, str) and any(term in value for term in BOUNDARY_TERMS)
def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping): return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list): return any(_claims_truth(item) for item in value)
    return False
def _next_audit_id(root: Path) -> tuple[str, int]:
    directory = root / "stores" / "audit"; directory.mkdir(parents=True, exist_ok=True); ordering = len(list(directory.glob("*.json"))) + 1
    while (directory / f"audit_search_candidate_conversion_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_candidate_conversion_demo_run_{ordering:06d}", ordering
def _markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search Candidate Conversion Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit reviewed candidate conversion."); sub = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "plan-conversion", "apply-conversion"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--decision-id", required=True)
        if command == "apply-conversion": child.add_argument("--confirm-conversion", action="store_true")
    for command in ("verify-application", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--application-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_conversion_status(args.root, args.decision_id)
        elif args.command == "plan-conversion": result = build_conversion_plan(args.root, args.decision_id)
        elif args.command == "apply-conversion": result = execute_confirmed_conversion(args.root, args.decision_id, args.confirm_conversion)
        elif args.command == "verify-application": result = verify_conversion_outputs(args.root, args.application_id)
        else: result = {"status": "passed", "passed": True, "application_id": args.application_id, "next_manual_steps": build_conversion_next_commands(args.root, args.application_id)}
    except SearchCandidateConversionCLIError as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
