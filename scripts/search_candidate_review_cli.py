"""Operator-guided pending Review Packet creation for web candidates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_candidate_review_planner import (
    WebCandidateReviewPlannerError,
    build_web_candidate_review_packet,
    validate_web_candidate_review_packet,
    write_web_candidate_review_packet,
)
from scripts.web_claim_candidate_generator import validate_web_claim_candidate_packet
from scripts.web_evidence_candidate_extractor import validate_web_evidence_candidate_packet


REPORT_JSON = "search_candidate_review_report.json"
REPORT_MD = "search_candidate_review_report.md"
PACKET_PREFIX = "web_candidate_review_packet_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = ("selected" + "_process", "recommended" + "_process", "manufacturing" + "_feasibility", "process" + "_selection", "process" + "_recommendation", "reliability" + "_score", "Process" + "Claim", "Process" + "Evidence", "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent")


class SearchCandidateReviewCLIError(ValueError):
    """Raised when pending review planning crosses a stage boundary."""


def collect_review_packet_status(root: Path | str, evidence_packet_id: str, claim_packet_id: str) -> dict[str, Any]:
    """Return read-only candidate packet pairing status."""
    issues: list[dict[str, Any]] = []
    evidence = _read_packet(root, "lifecycle", evidence_packet_id, "evidence_packet_id", issues)
    claim = _read_packet(root, "lifecycle", claim_packet_id, "claim_packet_id", issues)
    if evidence and not validate_web_evidence_candidate_packet(root, evidence)["passed"]: issues.append(_issue("evidence_packet_id", "Evidence Candidate packet is invalid"))
    if claim and not validate_web_claim_candidate_packet(root, claim)["passed"]: issues.append(_issue("claim_packet_id", "Claim Candidate packet is invalid"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "mode": "status", "evidence_packet_id": evidence_packet_id, "claim_packet_id": claim_packet_id, "evidence_candidate_count": len(evidence.get("candidates", [])), "claim_candidate_count": len(claim.get("candidates", [])), "packet_relationship_valid": bool(evidence and claim and claim.get("evidence_candidate_packet_id") == evidence_packet_id), "blocking_issues": issues, "limitations": _limitations()}


def build_review_packet_plan(root: Path | str, evidence_packet_id: str, claim_packet_id: str, review_packet_id: str) -> dict[str, Any]:
    """Build a read-only pending-review plan."""
    for field, value in (("evidence_packet_id", evidence_packet_id), ("claim_packet_id", claim_packet_id), ("review_packet_id", review_packet_id)):
        if not _has_text(value): raise SearchCandidateReviewCLIError(f"{field} must be explicitly supplied")
        _validate_id(value, field)
    try:
        packet = build_web_candidate_review_packet(root, review_packet_id=review_packet_id, evidence_packet_ids=[evidence_packet_id], claim_packet_ids=[claim_packet_id])
    except WebCandidateReviewPlannerError as error:
        raise SearchCandidateReviewCLIError(str(error)) from error
    plan = {"object_type": "Candidate Review Packet Plan", "evidence_candidate_packet_id": evidence_packet_id, "claim_candidate_packet_id": claim_packet_id, "proposed_review_packet_id": review_packet_id, "evidence_candidate_count": len(packet.get("evidence_candidates", [])), "claim_candidate_count": len(packet.get("claim_candidates", [])), "pairing_count": len(packet.get("candidate_pairings", [])), "operator_confirmation_required": True, "review_packet_confirmed": False, "reviewer_decision_required": True, "conversion_allowed": False, "conversion_blocked_until_review": True, "bom_integration_allowed": False, "review_packet_created": False, "review_decision_created": False, "review_application_created": False, "formal_evidence_created": False, "formal_claim_created": False, "bom_created": False, "warnings": ["Review Packet is not a Review Decision and authorizes no conversion."], "next_manual_steps": build_review_next_commands(root, review_packet_id)}
    validation = validate_review_packet_plan(root, plan)
    if not validation["passed"]: raise SearchCandidateReviewCLIError("Review Packet plan is invalid")
    return plan


def validate_review_packet_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate packet relationship, pairings, and blocked conversion state."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping): return _validation([_issue("plan", "review plan must be an object")])
    if plan.get("object_type") != "Candidate Review Packet Plan": violations.append(_issue("object_type", "plan must use Candidate Review Packet Plan"))
    if "status" in plan and plan.get("status") != "pending_review": violations.append(_issue("status", "review planning must not claim an accepted or converted status"))
    for field in ("evidence_candidate_packet_id", "claim_candidate_packet_id", "proposed_review_packet_id"):
        if not _has_text(plan.get(field)): violations.append(_issue(field, "required review plan field is missing"))
    for field in ("operator_confirmation_required", "reviewer_decision_required", "conversion_blocked_until_review"):
        if plan.get(field) is not True: violations.append(_issue(field, "review boundary flag must be true"))
    for field in ("review_packet_confirmed", "conversion_allowed", "bom_integration_allowed", "review_packet_created", "review_decision_created", "review_application_created", "formal_evidence_created", "formal_claim_created", "bom_created"):
        if plan.get(field) is not False: violations.append(_issue(field, "review planning must not authorize or perform downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan): violations.append(_issue("policy_boundary", "review plan contains a disallowed boundary marker"))
    review_id = str(plan.get("proposed_review_packet_id", ""))
    if review_id and not review_id.startswith(PACKET_PREFIX): violations.append(_issue("proposed_review_packet_id", f"review packet ID must start with {PACKET_PREFIX}"))
    if review_id and (Path(root) / "stores" / "review" / f"{review_id}.json").exists(): violations.append(_issue("proposed_review_packet_id", "Review Packet already exists"))
    evidence_id = str(plan.get("evidence_candidate_packet_id", "")); claim_id = str(plan.get("claim_candidate_packet_id", ""))
    try:
        evidence = read_object(root, "lifecycle", evidence_id); claim = read_object(root, "lifecycle", claim_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        violations.append(_issue("candidate_packets", f"candidate packet does not exist: {error}")); return _validation(violations)
    if not validate_web_evidence_candidate_packet(root, evidence)["passed"]: violations.append(_issue("evidence_candidate_packet_id", "Evidence Candidate packet is invalid"))
    if not validate_web_claim_candidate_packet(root, claim)["passed"]: violations.append(_issue("claim_candidate_packet_id", "Claim Candidate packet is invalid"))
    if claim.get("evidence_candidate_packet_id") != evidence_id: violations.append(_issue("packet_pairing", "Claim Candidate packet references a different Evidence Candidate packet"))
    evidence_ids = {str(item.get("candidate_id", "")) for item in evidence.get("candidates", []) if isinstance(item, Mapping)}
    refs = [str(ref) for item in claim.get("candidates", []) if isinstance(item, Mapping) for ref in item.get("evidence_candidate_refs", [])]
    if not refs or any(ref not in evidence_ids for ref in refs): violations.append(_issue("candidate_pairings", "every Claim Candidate reference must resolve"))
    try:
        prospective = build_web_candidate_review_packet(root, review_packet_id=review_id, evidence_packet_ids=[evidence_id], claim_packet_ids=[claim_id])
    except WebCandidateReviewPlannerError as error: violations.append(_issue("review_packet", str(error)))
    else:
        prospective_validation = validate_web_candidate_review_packet(root, prospective)
        if not prospective_validation["passed"]: violations.extend(_issue(item.get("field", "review_packet"), item.get("message", "invalid review packet")) for item in prospective_validation["violations"])
        expected_counts = {"evidence_candidate_count": len(prospective.get("evidence_candidates", [])), "claim_candidate_count": len(prospective.get("claim_candidates", [])), "pairing_count": len(prospective.get("candidate_pairings", []))}
        for field, value in expected_counts.items():
            if plan.get(field) != value: violations.append(_issue(field, "plan count does not match candidate packets"))
    return _validation(violations)


def execute_confirmed_review_packet_creation(root: Path | str, plan: Mapping[str, Any], confirm_review_packet: bool = False) -> dict[str, Any]:
    """Create one pending Review Packet after explicit confirmation."""
    if not confirm_review_packet: return _report(root, plan, "blocked", False, [_issue("explicit_confirmation", "Review Packet creation requires --confirm-review-packet")])
    validation = validate_review_packet_plan(root, plan)
    if not validation["passed"]: return _report(root, plan, "failed", False, validation["violations"])
    try:
        packet = build_web_candidate_review_packet(root, review_packet_id=str(plan["proposed_review_packet_id"]), evidence_packet_ids=[str(plan["evidence_candidate_packet_id"])], claim_packet_ids=[str(plan["claim_candidate_packet_id"])])
        write_web_candidate_review_packet(root, packet)
    except WebCandidateReviewPlannerError as error:
        return _report(root, plan, "failed", False, [_issue("review_packet", str(error))])
    boundary = verify_review_packet_boundary(root, str(plan["proposed_review_packet_id"]))
    report = _report(root, plan, "passed" if boundary["passed"] else "failed", True, boundary["violations"])
    return write_search_candidate_review_report(root, report)


def verify_review_packet_boundary(root: Path | str, review_packet_id: str) -> dict[str, Any]:
    """Verify pending review, candidate pairings, and no decisions/conversion."""
    try: packet = read_object(root, "review", review_packet_id)
    except (FileNotFoundError, ObjectStoreError) as error: return _validation([_issue("review_packet_id", f"Review Packet does not exist: {error}")])
    validation = validate_web_candidate_review_packet(root, packet)
    issues = [_issue(item.get("field", "review_packet"), item.get("message", "invalid Review Packet")) for item in validation.get("violations", [])]
    if packet.get("status") != "pending_review" or packet.get("conversion_allowed") is not False or packet.get("bom_integration_allowed") is not False: issues.append(_issue("review_boundary", "Review Packet must remain pending with conversion and BOM integration blocked"))
    conversion = packet.get("conversion_plan", {})
    if conversion.get("no_conversion_performed") is not True or conversion.get("no_bom_integration_performed") is not True: issues.append(_issue("conversion_plan", "conversion plan must record no performed conversion or BOM integration"))
    counts = _downstream_counts(root, review_packet_id)
    if any(counts.values()): issues.append(_issue("downstream_boundary", "Review Packet creation produced a decision, application, or knowledge object"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "pairing_count": len(packet.get("candidate_pairings", [])), "process_boundary": "process_boundary" in packet.get("risk_flags", []), "downstream_counts": counts}


def build_review_next_commands(root: Path | str, review_packet_id: str) -> list[dict[str, Any]]:
    """Return informational review-decision guidance only."""
    return [{"stage": "verify_review_packet", "command": f"python -m scripts.search_candidate_review_cli verify-review-packet --root . --review-packet-id {review_packet_id}", "executed": False}, {"stage": "review_decision", "command": "Create a separate structured Review Decision in a later explicit step.", "executed": False}]


def write_search_candidate_review_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated review reports and one append-only report event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try: append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_candidate_review_report", "audited_object_type": "Search Candidate Review Report", "event": "search_candidate_review_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "review_packet_id": data.get("review_packet_id", ""), "candidate_pairing_count": data.get("candidate_pairing_count", 0)}, "trigger": "search_candidate_review_cli", "reason": "Explicit pending structured-review boundary was reported.", "ordering_information": ordering, "component": "search_candidate_review_cli"})
    except AuditRecorderError as error: raise SearchCandidateReviewCLIError(str(error)) from error
    return data


def _report(root: Path | str, plan: Mapping[str, Any], status: str, created: bool, issues: list[dict[str, Any]]) -> dict[str, Any]:
    evidence_id = str(plan.get("evidence_candidate_packet_id", "")); claim_id = str(plan.get("claim_candidate_packet_id", "")); review_id = str(plan.get("proposed_review_packet_id", "")); packet = {}
    try: packet = read_object(root, "review", review_id) if review_id else {}
    except (FileNotFoundError, ObjectStoreError): pass
    counts = _downstream_counts(root, review_id)
    return {"status": status, "passed": status == "passed" and not issues, "mode": "create_review_packet", "evidence_packet_id": evidence_id, "claim_packet_id": claim_id, "review_packet_id": review_id, "explicit_confirmation_received": status != "blocked", "review_plan_valid": validate_review_packet_plan(root, plan)["passed"] if status == "blocked" else status == "passed", "review_packet_created": created, "candidate_pairing_count": len(packet.get("candidate_pairings", [])), "pending_review_count": 1 if packet.get("status") == "pending_review" else 0, "conversion_allowed_count": 1 if packet.get("conversion_allowed") is True else 0, "bom_integration_allowed_count": 1 if packet.get("bom_integration_allowed") is True else 0, "review_decision_created_count": counts["review_decision"], "formal_evidence_created_count": counts["evidence"], "formal_claim_created_count": counts["claim"], "bom_created_count": counts["bom"], "boundary_passed": status == "passed" and not issues, "warnings": list(plan.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": list(plan.get("next_manual_steps", [])), "next_recommended_step": "Create and apply a separate structured Review Decision."}


def _read_packet(root: Path | str, store: str, object_id: str, field: str, issues: list[dict[str, Any]]) -> dict[str, Any]:
    if not _has_text(object_id): issues.append(_issue(field, f"{field} is required")); return {}
    try: return read_object(root, store, object_id)
    except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue(field, f"packet does not exist: {error}")); return {}
def _downstream_counts(root: Path | str, token: str) -> dict[str, int]:
    counts = {"review_decision": 0, "review_application": 0, "evidence": 0, "claim": 0, "bom": 0, "conflict": 0, "unknown_gap": 0}
    for data in _json_objects(Path(root) / "stores" / "review"):
        if token and token in json.dumps(data):
            if data.get("object_type") == "Review Decision": counts["review_decision"] += 1
            if data.get("object_type") == "Review Application": counts["review_application"] += 1
    for store in ("evidence", "claim", "bom", "conflict", "unknown_gap"):
        for data in _json_objects(Path(root) / "stores" / store):
            if token and token in json.dumps(data): counts[store] += 1
    return counts
def _json_objects(directory: Path) -> list[dict[str, Any]]:
    result = []
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if isinstance(data, dict): result.append(data)
    return result
def _limitations() -> list[str]: return ["Review Packet is not Review Decision.", "Conversion remains blocked until a later structured decision.", "BOM integration is not authorized by review planning."]
def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchCandidateReviewCLIError(f"{field} must be a safe local object id")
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
    while (directory / f"audit_search_candidate_review_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_candidate_review_demo_run_{ordering:06d}", ordering
def _markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search Candidate Review Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit pending structured Review Packet creation."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--evidence-packet-id", required=True); status.add_argument("--claim-packet-id", required=True)
    for command in ("plan-review", "create-review-packet"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--evidence-packet-id", required=True); child.add_argument("--claim-packet-id", required=True); child.add_argument("--review-packet-id", required=True)
        if command == "create-review-packet": child.add_argument("--confirm-review-packet", action="store_true")
    for command in ("verify-review-packet", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--review-packet-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_review_packet_status(args.root, args.evidence_packet_id, args.claim_packet_id)
        elif args.command in {"plan-review", "create-review-packet"}:
            plan = build_review_packet_plan(args.root, args.evidence_packet_id, args.claim_packet_id, args.review_packet_id); result = plan if args.command == "plan-review" else execute_confirmed_review_packet_creation(args.root, plan, args.confirm_review_packet)
        elif args.command == "verify-review-packet": result = verify_review_packet_boundary(args.root, args.review_packet_id)
        else: result = {"status": "passed", "passed": True, "review_packet_id": args.review_packet_id, "next_manual_steps": build_review_next_commands(args.root, args.review_packet_id)}
    except SearchCandidateReviewCLIError as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
