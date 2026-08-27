"""Operator-guided structured decisions for pending web candidate reviews."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_candidate_review_applier import (
    WebCandidateReviewApplierError,
    build_web_candidate_review_decision_template,
    load_web_candidate_review_packet,
    validate_web_candidate_review_decision,
    write_web_candidate_review_decision,
)


REPORT_JSON = "search_review_decision_report.json"
REPORT_MD = "search_review_decision_report.md"
DECISION_PREFIX = "web_candidate_review_decision_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = (
    "selected" + "_process", "recommended" + "_process",
    "manufacturing" + "_feasibility", "process" + "_selection",
    "process" + "_recommendation", "reliability" + "_score",
    "Process" + "Claim", "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent",
)


class SearchReviewDecisionCLIError(ValueError):
    """Raised when review decision recording violates an operator boundary."""


def collect_review_decision_status(root: Path | str, review_packet_id: str) -> dict[str, Any]:
    """Return read-only readiness for a pending Review Packet."""
    issues: list[dict[str, Any]] = []
    packet: dict[str, Any] = {}
    try:
        packet = load_web_candidate_review_packet(root, review_packet_id)
    except WebCandidateReviewApplierError as error:
        issues.append(_issue("review_packet_id", str(error)))
    if packet and not _pending_packet_boundary(packet):
        issues.append(_issue("review_packet", "Review Packet must remain pending with conversion and BOM integration blocked"))
    return {
        "status": "passed" if not issues else "failed", "passed": not issues, "mode": "status",
        "review_packet_id": review_packet_id, "review_packet_found": bool(packet),
        "evidence_candidate_count": len(packet.get("evidence_candidates", [])),
        "claim_candidate_count": len(packet.get("claim_candidates", [])),
        "candidate_pairing_count": len(packet.get("candidate_pairings", [])),
        "existing_decision_count": _decision_count(root, review_packet_id),
        "blocking_issues": issues, "limitations": _limitations(),
    }


def build_review_decision_plan(
    root: Path | str, review_packet_id: str, decision_id: str, reviewer: str, rationale: str,
) -> dict[str, Any]:
    """Build a read-only plan for a structured candidate Review Decision."""
    for field, value in (("review_packet_id", review_packet_id), ("decision_id", decision_id)):
        if not _has_text(value):
            raise SearchReviewDecisionCLIError(f"{field} must be explicitly supplied")
        _validate_id(value, field)
    if not _has_text(reviewer):
        raise SearchReviewDecisionCLIError("reviewer must be supplied")
    if not _has_text(rationale):
        raise SearchReviewDecisionCLIError("rationale must be supplied")
    try:
        packet = load_web_candidate_review_packet(root, review_packet_id)
    except WebCandidateReviewApplierError as error:
        raise SearchReviewDecisionCLIError(str(error)) from error
    plan = {
        "object_type": "Candidate Review Decision Plan",
        "review_packet_id": review_packet_id, "proposed_decision_id": decision_id,
        "reviewer": reviewer.strip(), "rationale": rationale.strip(),
        "evidence_candidate_ids": [str(item.get("evidence_candidate_id", "")) for item in packet.get("evidence_candidates", [])],
        "claim_candidate_ids": [str(item.get("claim_candidate_id", "")) for item in packet.get("claim_candidates", [])],
        "candidate_pairing_count": len(packet.get("candidate_pairings", [])),
        "operator_confirmation_required": True, "decision_confirmed": False,
        "review_decision_created": False, "conversion_performed": False,
        "formal_evidence_created": False, "formal_claim_created": False,
        "claim_qualification_performed": False, "bom_integration_performed": False,
        "warnings": ["Review Decision recording does not perform candidate conversion."],
        "next_manual_steps": build_review_decision_next_commands(root, decision_id),
    }
    validation = validate_review_decision_plan(root, plan)
    if not validation["passed"]:
        raise SearchReviewDecisionCLIError("Review Decision plan is invalid")
    return plan


def validate_review_decision_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate pending review state and read-only decision-plan boundaries."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "Review Decision plan must be an object")])
    if plan.get("object_type") != "Candidate Review Decision Plan":
        violations.append(_issue("object_type", "plan must use Candidate Review Decision Plan"))
    for field in ("review_packet_id", "proposed_decision_id", "reviewer", "rationale"):
        if not _has_text(plan.get(field)):
            violations.append(_issue(field, "required decision-plan field is missing"))
    if plan.get("operator_confirmation_required") is not True:
        violations.append(_issue("operator_confirmation_required", "explicit operator confirmation must be required"))
    for field in ("decision_confirmed", "review_decision_created", "conversion_performed", "formal_evidence_created", "formal_claim_created", "claim_qualification_performed", "bom_integration_performed"):
        if plan.get(field) is not False:
            violations.append(_issue(field, "planning must not perform review or downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan):
        violations.append(_issue("policy_boundary", "decision plan contains a disallowed boundary marker"))
    decision_id = str(plan.get("proposed_decision_id", ""))
    if decision_id and not decision_id.startswith(DECISION_PREFIX):
        violations.append(_issue("proposed_decision_id", f"decision ID must start with {DECISION_PREFIX}"))
    if decision_id and (Path(root) / "stores" / "review" / f"{decision_id}.json").exists():
        violations.append(_issue("proposed_decision_id", "Review Decision already exists"))
    try:
        packet = load_web_candidate_review_packet(root, str(plan.get("review_packet_id", "")))
    except WebCandidateReviewApplierError as error:
        violations.append(_issue("review_packet_id", str(error)))
    else:
        if not _pending_packet_boundary(packet):
            violations.append(_issue("review_packet", "Review Packet is not eligible for decision recording"))
        evidence_ids = [str(item.get("evidence_candidate_id", "")) for item in packet.get("evidence_candidates", [])]
        claim_ids = [str(item.get("claim_candidate_id", "")) for item in packet.get("claim_candidates", [])]
        if plan.get("evidence_candidate_ids") != evidence_ids or plan.get("claim_candidate_ids") != claim_ids:
            violations.append(_issue("candidate_ids", "plan candidate IDs do not match the Review Packet"))
        if plan.get("candidate_pairing_count") != len(packet.get("candidate_pairings", [])):
            violations.append(_issue("candidate_pairing_count", "plan pairing count does not match Review Packet"))
    return _validation(violations)


def build_decision_template(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Build an in-memory deferred decision template without writing stores."""
    validation = validate_review_decision_plan(root, plan)
    if not validation["passed"]:
        raise SearchReviewDecisionCLIError("Review Decision plan is invalid")
    try:
        decision = build_web_candidate_review_decision_template(
            root, str(plan["review_packet_id"]), decision_id=str(plan["proposed_decision_id"]),
        )
    except WebCandidateReviewApplierError as error:
        raise SearchReviewDecisionCLIError(str(error)) from error
    decision["reviewer"] = str(plan["reviewer"])
    decision["decision_rationale"] = str(plan["rationale"])
    return decision


def apply_candidate_decision_updates(
    decision: Mapping[str, Any],
    evidence_decisions: Sequence[Mapping[str, Any]],
    claim_decisions: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return a completed in-memory decision with explicit candidate outcomes."""
    updated = deepcopy(dict(decision))
    expected_evidence = {str(item.get("evidence_candidate_id", "")) for item in updated.get("evidence_candidate_decisions", [])}
    expected_claim = {str(item.get("claim_candidate_id", "")) for item in updated.get("claim_candidate_decisions", [])}
    supplied_evidence = {str(item.get("evidence_candidate_id", "")) for item in evidence_decisions}
    supplied_claim = {str(item.get("claim_candidate_id", "")) for item in claim_decisions}
    if supplied_evidence != expected_evidence or supplied_claim != expected_claim:
        raise SearchReviewDecisionCLIError("candidate decision updates must cover exactly the Review Packet candidates")
    updated["evidence_candidate_decisions"] = [dict(item) for item in evidence_decisions]
    updated["claim_candidate_decisions"] = [dict(item) for item in claim_decisions]
    updated["conversion_authorized"] = any(
        item.get("decision") == "accept_for_conversion" and item.get("conversion_allowed") is True
        for item in list(evidence_decisions) + list(claim_decisions)
    )
    return updated


def write_confirmed_review_decision(
    root: Path | str, decision: Mapping[str, Any], confirm_decision: bool = False,
) -> dict[str, Any]:
    """Record one validated Review Decision only after explicit confirmation."""
    if not confirm_decision:
        return _decision_report(root, decision, "blocked", False, [_issue("explicit_confirmation", "decision recording requires --confirm-decision")])
    validation = _validate_completed_decision(root, decision)
    if not validation["passed"]:
        return _decision_report(root, decision, "failed", False, validation["violations"])
    try:
        created = write_web_candidate_review_decision(root, decision)
    except WebCandidateReviewApplierError as error:
        return _decision_report(root, decision, "failed", False, [_issue("review_decision", str(error))])
    boundary = verify_review_decision_boundary(root, str(created["object_id"]))
    report = _decision_report(root, created, "passed" if boundary["passed"] else "failed", True, boundary["violations"])
    return write_search_review_decision_report(root, report)


def verify_review_decision_boundary(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Verify a recorded decision without applying conversion."""
    issues: list[dict[str, Any]] = []
    try:
        decision = read_object(root, "review", decision_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        return _validation([_issue("decision_id", f"Review Decision does not exist: {error}")])
    validation = _validate_completed_decision(root, decision)
    issues.extend(validation["violations"])
    application_id = str(decision.get("target_review_application_id") or f"web_candidate_review_application_{decision_id}")
    if (Path(root) / "stores" / "review" / f"{application_id}.json").exists():
        issues.append(_issue("stage_separation", "Review Decision recording must not create a Review Application"))
    for store, field in (("evidence", "target_evidence_object_id"), ("claim", "target_claim_object_id")):
        entries = decision.get("evidence_candidate_decisions" if store == "evidence" else "claim_candidate_decisions", [])
        for item in entries:
            target = str(item.get(field, "")) if isinstance(item, Mapping) else ""
            if target and (Path(root) / "stores" / store / f"{target}.json").exists():
                issues.append(_issue("stage_separation", "Review Decision recording must not convert candidates"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues}


def build_review_decision_next_commands(root: Path | str, decision_id: str) -> list[dict[str, Any]]:
    """Return informational conversion commands without executing them."""
    return [
        {"stage": "verify_decision", "command": f"python -m scripts.search_review_decision_cli verify-decision --root . --decision-id {decision_id}", "executed": False},
        {"stage": "plan_conversion", "command": f"python -m scripts.search_candidate_conversion_cli plan-conversion --root . --decision-id {decision_id}", "executed": False},
    ]


def write_search_review_decision_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated decision reports and one append-only report event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown("Search Review Decision Report", data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "search_review_decision_demo_run")
    try:
        append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_review_decision_report", "audited_object_type": "Search Review Decision Report", "event": "search_review_decision_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "decision_id": data.get("decision_id", ""), "decision_created": data.get("decision_created", False)}, "trigger": "search_review_decision_cli", "reason": "Explicit structured Review Decision boundary was reported.", "ordering_information": ordering, "component": "search_review_decision_cli"})
    except AuditRecorderError as error:
        raise SearchReviewDecisionCLIError(str(error)) from error
    return data


def _validate_completed_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    validation = validate_web_candidate_review_decision(root, decision)
    violations.extend(_issue(item.get("field", "review_decision"), item.get("message", "invalid Review Decision")) for item in validation.get("violations", []))
    if not str(decision.get("object_id", "")).startswith(DECISION_PREFIX):
        violations.append(_issue("object_id", f"decision ID must start with {DECISION_PREFIX}"))
    if decision.get("conversion_authorized") is not True:
        violations.append(_issue("conversion_authorized", "candidate conversion must be explicitly authorized"))
    if decision.get("bom_integration_authorized") is not False:
        violations.append(_issue("bom_integration_authorized", "BOM integration must remain unauthorized"))
    for field in ("claim_qualification_performed", "bom_integration_performed", "conflict_resolution_performed", "unknown_closure_performed"):
        if decision.get(field) is True:
            violations.append(_issue(field, "Review Decision must not claim downstream application work"))
    try:
        packet = load_web_candidate_review_packet(root, str(decision.get("review_packet_id", "")))
    except WebCandidateReviewApplierError:
        packet = {}
    expected_evidence_ids = {str(item.get("evidence_candidate_id", "")) for item in packet.get("evidence_candidates", []) if isinstance(item, Mapping)}
    expected_claim_ids = {str(item.get("claim_candidate_id", "")) for item in packet.get("claim_candidates", []) if isinstance(item, Mapping)}
    claim_index = {str(item.get("claim_candidate_id", "")): item for item in packet.get("claim_candidates", []) if isinstance(item, Mapping)}
    actual_evidence_ids = [str(item.get("evidence_candidate_id", "")) for item in decision.get("evidence_candidate_decisions", []) if isinstance(item, Mapping)]
    actual_claim_ids = [str(item.get("claim_candidate_id", "")) for item in decision.get("claim_candidate_decisions", []) if isinstance(item, Mapping)]
    if set(actual_evidence_ids) != expected_evidence_ids or len(actual_evidence_ids) != len(expected_evidence_ids):
        violations.append(_issue("evidence_candidate_decisions", "decision must cover every Evidence Candidate exactly once"))
    if set(actual_claim_ids) != expected_claim_ids or len(actual_claim_ids) != len(expected_claim_ids):
        violations.append(_issue("claim_candidate_decisions", "decision must cover every Claim Candidate exactly once"))
    accepted_evidence = {
        str(item.get("evidence_candidate_id", "")) for item in decision.get("evidence_candidate_decisions", [])
        if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion" and item.get("conversion_allowed") is True
    }
    targets: set[str] = set()
    for item in decision.get("evidence_candidate_decisions", []):
        if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion":
            target = str(item.get("target_evidence_object_id", ""))
            if target in targets: violations.append(_issue("target_evidence_object_id", "target Evidence IDs must be unique"))
            targets.add(target)
    targets.clear()
    for item in decision.get("claim_candidate_decisions", []):
        if not isinstance(item, Mapping): continue
        if item.get("decision") == "accept_for_conversion":
            required = {str(value) for value in item.get("required_evidence_candidate_ids", [])}
            if not required.issubset(accepted_evidence):
                violations.append(_issue("required_evidence_candidate_ids", "accepted Claim Candidate requires accepted Evidence Candidates"))
            candidate = claim_index.get(str(item.get("claim_candidate_id", "")), {})
            expected_required = {str(value) for value in candidate.get("evidence_candidate_refs", [])}
            primary = str(candidate.get("evidence_candidate_id", ""))
            if primary: expected_required.add(primary)
            if required != expected_required:
                violations.append(_issue("required_evidence_candidate_ids", "accepted Claim dependencies must match the reviewed Claim Candidate"))
            target = str(item.get("target_claim_object_id", ""))
            if target in targets: violations.append(_issue("target_claim_object_id", "target Claim IDs must be unique"))
            targets.add(target)
    if _claims_truth(decision) or _contains_boundary_term(decision):
        violations.append(_issue("policy_boundary", "Review Decision contains a disallowed boundary marker"))
    return _validation(violations)


def _decision_report(root: Path | str, decision: Mapping[str, Any], status: str, created: bool, issues: list[dict[str, Any]]) -> dict[str, Any]:
    evidence = list(decision.get("evidence_candidate_decisions", [])); claims = list(decision.get("claim_candidate_decisions", [])); all_items = evidence + claims
    count = lambda action: sum(1 for item in all_items if isinstance(item, Mapping) and item.get("decision") == action)
    return {"status": status, "passed": status == "passed" and not issues, "mode": "record_decision", "review_packet_id": decision.get("review_packet_id", ""), "decision_id": decision.get("object_id", ""), "explicit_confirmation_received": status != "blocked", "decision_plan_valid": _validate_completed_decision(root, decision)["passed"], "decision_created": created, "evidence_candidate_decision_count": len(evidence), "claim_candidate_decision_count": len(claims), "accepted_evidence_candidate_count": sum(1 for item in evidence if item.get("decision") == "accept_for_conversion"), "accepted_claim_candidate_count": sum(1 for item in claims if item.get("decision") == "accept_for_conversion"), "rejected_candidate_count": count("reject"), "deferred_candidate_count": count("defer") + count("request_more_context"), "conversion_performed": False, "formal_evidence_created_count": 0, "formal_claim_created_count": 0, "bom_created_count": 0, "warnings": [], "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": build_review_decision_next_commands(root, str(decision.get("object_id", ""))), "next_recommended_step": "Explicitly plan and confirm candidate conversion."}


def _pending_packet_boundary(packet: Mapping[str, Any]) -> bool:
    return packet.get("object_type") == "Review Packet" and packet.get("review_type") == "web_candidate_conversion_review" and packet.get("status") == "pending_review" and packet.get("reviewer_decision_required") is True and packet.get("conversion_allowed") is False and packet.get("conversion_blocked_until_review") is True and packet.get("bom_integration_allowed") is False
def _decision_count(root: Path | str, review_packet_id: str) -> int:
    return sum(1 for item in _json_objects(Path(root) / "stores" / "review") if item.get("object_type") == "Review Decision" and item.get("review_packet_id") == review_packet_id)
def _json_objects(directory: Path) -> list[dict[str, Any]]:
    result = []
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if isinstance(data, dict): result.append(data)
    return result
def _limitations() -> list[str]: return ["Review Decision is separate from conversion.", "Converted Claims remain deferred until an explicit conversion application.", "BOM integration is not authorized."]
def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchReviewDecisionCLIError(f"{field} must be a safe local object id")
def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping): return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item) for key, item in value.items())
    if isinstance(value, list): return any(_contains_boundary_term(item) for item in value)
    return isinstance(value, str) and any(term in value for term in BOUNDARY_TERMS)
def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping): return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list): return any(_claims_truth(item) for item in value)
    return False
def _next_audit_id(root: Path, event: str) -> tuple[str, int]:
    directory = root / "stores" / "audit"; directory.mkdir(parents=True, exist_ok=True); ordering = len(list(directory.glob("*.json"))) + 1
    while (directory / f"audit_{event}_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_{event}_{ordering:06d}", ordering
def _markdown(title: str, report: Mapping[str, Any]) -> str:
    lines = [f"# {title}", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit structured Review Decision recording."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--review-packet-id", required=True)
    for command in ("plan-decision", "build-template"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--review-packet-id", required=True); child.add_argument("--decision-id", required=True); child.add_argument("--reviewer", required=True); child.add_argument("--rationale", required=True)
    record = sub.add_parser("record-decision"); record.add_argument("--root", default="."); record.add_argument("--decision-file", required=True); record.add_argument("--confirm-decision", action="store_true")
    for command in ("verify-decision", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--decision-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_review_decision_status(args.root, args.review_packet_id)
        elif args.command in {"plan-decision", "build-template"}:
            plan = build_review_decision_plan(args.root, args.review_packet_id, args.decision_id, args.reviewer, args.rationale); result = plan if args.command == "plan-decision" else build_decision_template(args.root, plan)
        elif args.command == "record-decision":
            decision = json.loads(Path(args.decision_file).read_text(encoding="utf-8")); result = write_confirmed_review_decision(args.root, decision, args.confirm_decision)
        elif args.command == "verify-decision": result = verify_review_decision_boundary(args.root, args.decision_id)
        else: result = {"status": "passed", "passed": True, "decision_id": args.decision_id, "next_manual_steps": build_review_decision_next_commands(args.root, args.decision_id)}
    except (SearchReviewDecisionCLIError, OSError, json.JSONDecodeError) as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
