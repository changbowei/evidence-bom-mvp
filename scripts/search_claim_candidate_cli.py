"""Operator-guided Claim Candidate generation from Evidence Candidates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_claim_candidate_generator import (
    PROCESS_CLAIM_TYPE,
    WebClaimCandidateGeneratorError,
    generate_claim_candidates_from_evidence_candidates,
    load_web_evidence_candidate_packet,
    select_web_evidence_candidates,
    validate_web_claim_candidate_packet,
    write_web_claim_candidate_packet,
)


REPORT_JSON = "search_claim_candidate_report.json"
REPORT_MD = "search_claim_candidate_report.md"
PACKET_PREFIX = "web_claim_candidate_packet_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
SUPPORT_FIELD = "supporting" + "_evidence"
BOUNDARY_TERMS = (
    "selected" + "_process", "recommended" + "_process",
    "manufacturing" + "_feasibility", "process" + "_selection",
    "process" + "_recommendation", "reliability" + "_score",
    "Process" + "Claim", "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent",
)


class SearchClaimCandidateCLIError(ValueError):
    """Raised when explicit Claim Candidate generation violates boundaries."""


def collect_claim_candidate_status(root: Path | str, evidence_packet_id: str) -> dict[str, Any]:
    """Return read-only Evidence Candidate packet readiness."""
    issues: list[dict[str, Any]] = []
    packet: dict[str, Any] = {}
    if not _has_text(evidence_packet_id):
        issues.append(_issue("evidence_packet_id", "Evidence Candidate packet ID is required"))
    else:
        try:
            packet = load_web_evidence_candidate_packet(root, evidence_packet_id)
        except WebClaimCandidateGeneratorError as error:
            issues.append(_issue("evidence_packet_id", str(error)))
    return {
        "status": "passed" if not issues else "failed", "passed": not issues,
        "mode": "status", "evidence_packet_id": evidence_packet_id,
        "evidence_packet_found": bool(packet),
        "evidence_candidate_count": len(packet.get("candidates", [])),
        "existing_claim_packet_count": _claim_packet_count(root, evidence_packet_id),
        "blocking_issues": issues, "limitations": _limitations(),
    }


def build_claim_candidate_generation_plan(
    root: Path | str,
    evidence_packet_id: str,
    packet_id: str,
    candidate_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Build a read-only deterministic mapping plan."""
    if not _has_text(evidence_packet_id):
        raise SearchClaimCandidateCLIError("evidence_candidate_packet_id must be supplied")
    if not _has_text(packet_id):
        raise SearchClaimCandidateCLIError("Claim Candidate packet ID must be supplied")
    _validate_id(evidence_packet_id, "evidence_packet_id")
    _validate_id(packet_id, "packet_id")
    try:
        evidence_packet = load_web_evidence_candidate_packet(root, evidence_packet_id)
        selected = select_web_evidence_candidates(evidence_packet, candidate_ids)
    except WebClaimCandidateGeneratorError as error:
        raise SearchClaimCandidateCLIError(str(error)) from error
    plan = {
        "object_type": "Claim Candidate Generation Plan",
        "evidence_candidate_packet_id": evidence_packet_id,
        "proposed_claim_candidate_packet_id": packet_id,
        "evidence_candidate_ids": [str(item.get("candidate_id", "")) for item in selected],
        "evidence_candidate_count": len(selected),
        "operator_confirmation_required": True,
        "generation_confirmed": False,
        "deterministic_mapping_only": True,
        "formal_evidence_required_before_claim_conversion": True,
        "evidence_candidate_refs_required": True,
        "supporting_evidence_forbidden_at_candidate_stage": True,
        "claim_candidate_packet_created": False,
        "review_packet_created": False,
        "formal_evidence_created": False,
        "formal_claim_created": False,
        "bom_created": False,
        "warnings": ["Claim Candidates are not Claims and cannot use formal Evidence support."],
        "next_manual_steps": build_claim_candidate_next_commands(root, packet_id),
    }
    validation = validate_claim_candidate_generation_plan(root, plan)
    if not validation["passed"]:
        raise SearchClaimCandidateCLIError("Claim Candidate generation plan is invalid")
    return plan


def validate_claim_candidate_generation_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate candidate-only inputs, flags, and destination packet ID."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "generation plan must be an object")])
    if plan.get("object_type") != "Claim Candidate Generation Plan":
        violations.append(_issue("object_type", "plan must use Claim Candidate Generation Plan"))
    for field in ("evidence_candidate_packet_id", "proposed_claim_candidate_packet_id"):
        if not _has_text(plan.get(field)):
            violations.append(_issue(field, "required plan field is missing"))
    ids = plan.get("evidence_candidate_ids")
    if not isinstance(ids, list) or not ids or not all(_has_text(item) for item in ids):
        violations.append(_issue("evidence_candidate_ids", "at least one Evidence Candidate ID is required"))
    expected_true = (
        "operator_confirmation_required", "deterministic_mapping_only",
        "formal_evidence_required_before_claim_conversion", "evidence_candidate_refs_required",
        "supporting_evidence_forbidden_at_candidate_stage",
    )
    for field in expected_true:
        if plan.get(field) is not True:
            violations.append(_issue(field, "candidate-stage boundary flag must be true"))
    for field in ("generation_confirmed", "claim_candidate_packet_created", "review_packet_created", "formal_evidence_created", "formal_claim_created", "bom_created"):
        if plan.get(field) is not False:
            violations.append(_issue(field, "planning must not perform generation or downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan):
        violations.append(_issue("policy_boundary", "generation plan contains a disallowed boundary marker"))
    packet_id = str(plan.get("proposed_claim_candidate_packet_id", ""))
    if packet_id and not packet_id.startswith(PACKET_PREFIX):
        violations.append(_issue("proposed_claim_candidate_packet_id", f"packet ID must start with {PACKET_PREFIX}"))
    if packet_id and (Path(root) / "stores" / "lifecycle" / f"{packet_id}.json").exists():
        violations.append(_issue("proposed_claim_candidate_packet_id", "Claim Candidate packet already exists"))
    evidence_packet_id = str(plan.get("evidence_candidate_packet_id", ""))
    try:
        evidence_packet = load_web_evidence_candidate_packet(root, evidence_packet_id)
        selected = select_web_evidence_candidates(evidence_packet, list(ids or []))
    except WebClaimCandidateGeneratorError as error:
        violations.append(_issue("evidence_candidate_packet_id", str(error)))
    else:
        if len(selected) != plan.get("evidence_candidate_count"):
            violations.append(_issue("evidence_candidate_count", "plan count does not match selected candidates"))
        if _claims_truth(evidence_packet) or _contains_boundary_term(evidence_packet):
            violations.append(_issue("evidence_candidate_packet_id", "Evidence Candidate packet violates boundaries"))
        for index, candidate in enumerate(selected):
            required = {
                "candidate_object_type": "Evidence Candidate", "candidate_status": "candidate",
                "evidence_required_validation": True, "review_required": True, "conversion_required": True,
            }
            for field, value in required.items():
                if candidate.get(field) != value:
                    violations.append(_issue(f"evidence_candidates[{index}].{field}", f"must be {value!r}"))
            for field in ("excerpt_text", "source_id", "cache_artifact_id", "content_sha256"):
                if not _has_text(candidate.get(field)):
                    violations.append(_issue(f"evidence_candidates[{index}].{field}", "required candidate field is missing"))
            if not isinstance(candidate.get("source_location"), Mapping) or not candidate.get("source_location"):
                violations.append(_issue(f"evidence_candidates[{index}].source_location", "Source Location is required"))
    return _validation(violations)


def execute_confirmed_claim_candidate_generation(
    root: Path | str,
    plan: Mapping[str, Any],
    confirm_generation: bool = False,
) -> dict[str, Any]:
    """Generate and write one Claim Candidate packet after confirmation."""
    if not confirm_generation:
        return _report(root, plan, "blocked", False, [_issue("explicit_confirmation", "generation requires --confirm-generation")])
    validation = validate_claim_candidate_generation_plan(root, plan)
    if not validation["passed"]:
        return _report(root, plan, "failed", False, validation["violations"])
    try:
        packet = generate_claim_candidates_from_evidence_candidates(
            root,
            str(plan["evidence_candidate_packet_id"]),
            packet_id=str(plan["proposed_claim_candidate_packet_id"]),
            candidate_ids=list(plan["evidence_candidate_ids"]),
        )
        write_web_claim_candidate_packet(root, packet)
    except WebClaimCandidateGeneratorError as error:
        return _report(root, plan, "failed", False, [_issue("generation", str(error))])
    boundary = verify_claim_candidate_packet_boundary(root, str(plan["proposed_claim_candidate_packet_id"]))
    report = _report(root, plan, "passed" if boundary["passed"] else "failed", True, boundary["violations"])
    return write_search_claim_candidate_report(root, report)


def verify_claim_candidate_packet_boundary(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Verify Claim Candidate packet and no automatic review/downstream work."""
    try:
        packet = read_object(root, "lifecycle", packet_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        return _validation([_issue("packet_id", f"Claim Candidate packet does not exist: {error}")])
    validation = validate_web_claim_candidate_packet(root, packet)
    issues = [_issue(item.get("field", "packet"), item.get("message", "invalid Claim Candidate packet")) for item in validation.get("violations", [])]
    process_count = 0
    for index, candidate in enumerate(packet.get("candidates", [])):
        if candidate.get("candidate_object_type") != "Claim Candidate" or candidate.get("candidate_status") != "candidate":
            issues.append(_issue(f"candidates[{index}]", "entry must remain a Claim Candidate"))
        if SUPPORT_FIELD in candidate:
            issues.append(_issue(f"candidates[{index}].support", "formal Evidence support is forbidden at candidate stage"))
        if not candidate.get("evidence_candidate_refs"):
            issues.append(_issue(f"candidates[{index}].evidence_candidate_refs", "candidate references are required"))
        if candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE:
            process_count += 1
            if candidate.get("proposed_target_field_or_relation") != "source_explicit_process_related_information" or "process_boundary" not in candidate.get("risk_flags", []):
                issues.append(_issue(f"candidates[{index}].process_boundary", "process-related candidate boundary is invalid"))
    counts = _downstream_counts(root, packet_id)
    if any(counts.values()):
        issues.append(_issue("downstream_boundary", "generation created review or formal downstream objects"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "candidate_count": len(packet.get("candidates", [])), "process_related_candidate_count": process_count, "downstream_counts": counts}


def build_claim_candidate_next_commands(root: Path | str, packet_id: str) -> list[dict[str, Any]]:
    """Return informational review-planning commands only."""
    return [
        {"stage": "verify_claim_candidates", "command": f"python -m scripts.search_claim_candidate_cli verify-packet --root . --packet-id {packet_id}", "executed": False},
        {"stage": "plan_review", "command": f"python -m scripts.search_candidate_review_cli plan-review --root . --evidence-packet-id <evidence-packet-id> --claim-packet-id {packet_id} --review-packet-id web_candidate_review_packet_search_demo_001", "executed": False},
    ]


def write_search_claim_candidate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated reports and one append-only report event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown("Search Claim Candidate Report", data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_claim_candidate_report", "audited_object_type": "Search Claim Candidate Report", "event": "search_claim_candidate_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "claim_packet_id": data.get("claim_packet_id", ""), "claim_candidate_count": data.get("claim_candidate_count", 0)}, "trigger": "search_claim_candidate_cli", "reason": "Explicit candidate-only Claim mapping boundary was reported.", "ordering_information": ordering, "component": "search_claim_candidate_cli"})
    except AuditRecorderError as error:
        raise SearchClaimCandidateCLIError(str(error)) from error
    return data


def _report(root: Path | str, plan: Mapping[str, Any], status: str, created: bool, issues: list[dict[str, Any]]) -> dict[str, Any]:
    evidence_id = str(plan.get("evidence_candidate_packet_id", "")); claim_id = str(plan.get("proposed_claim_candidate_packet_id", "")); packet = {}
    try: packet = read_object(root, "lifecycle", claim_id) if claim_id else {}
    except (FileNotFoundError, ObjectStoreError): pass
    process_count = sum(1 for item in packet.get("candidates", []) if item.get("proposed_claim_type") == PROCESS_CLAIM_TYPE)
    counts = _downstream_counts(root, claim_id)
    return {"status": status, "passed": status == "passed" and not issues, "mode": "generate_candidates", "evidence_packet_id": evidence_id, "claim_packet_id": claim_id, "explicit_confirmation_received": status != "blocked", "generation_plan_valid": validate_claim_candidate_generation_plan(root, plan)["passed"] if status == "blocked" else status == "passed", "claim_candidate_packet_created": created, "evidence_candidate_count": int(plan.get("evidence_candidate_count", 0)), "claim_candidate_count": len(packet.get("candidates", [])), "process_related_candidate_count": process_count, "formal_evidence_created_count": counts["evidence"], "formal_claim_created_count": counts["claim"], "review_packet_created_count": counts["review_packet"], "bom_created_count": counts["bom"], "candidate_only_boundary_passed": status == "passed" and not issues, "warnings": list(plan.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": list(plan.get("next_manual_steps", [])), "next_recommended_step": "Create a separate pending structured Review Packet."}


def _claim_packet_count(root: Path | str, evidence_id: str) -> int:
    return sum(1 for data in _json_objects(Path(root) / "stores" / "lifecycle") if data.get("candidate_type") == "web_claim_candidate" and data.get("evidence_candidate_packet_id") == evidence_id)
def _downstream_counts(root: Path | str, token: str) -> dict[str, int]:
    counts = {"review_packet": 0, "evidence": 0, "claim": 0, "bom": 0, "conflict": 0, "unknown_gap": 0}
    for data in _json_objects(Path(root) / "stores" / "review"):
        if token and token in json.dumps(data) and data.get("object_type") == "Review Packet": counts["review_packet"] += 1
    for store in ("evidence", "claim", "bom", "conflict", "unknown_gap"):
        for data in _json_objects(Path(root) / "stores" / store):
            if token and token in json.dumps(data): counts[store] += 1
    return counts
def _json_objects(directory: Path) -> list[dict[str, Any]]:
    objects = []
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if isinstance(data, dict): objects.append(data)
    return objects
def _limitations() -> list[str]: return ["Evidence Candidate is not Evidence.", "Claim Candidate is not Claim.", "Review and conversion remain separate explicit stages."]
def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchClaimCandidateCLIError(f"{field} must be a safe local object id")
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
    while (directory / f"audit_search_claim_candidate_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_claim_candidate_demo_run_{ordering:06d}", ordering
def _markdown(title: str, report: Mapping[str, Any]) -> str:
    lines = [f"# {title}", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit Claim Candidate generation."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--evidence-packet-id", required=True)
    for command in ("plan-generation", "generate-candidates"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--evidence-packet-id", required=True); child.add_argument("--packet-id", required=True); child.add_argument("--candidate-id", action="append")
        if command == "generate-candidates": child.add_argument("--confirm-generation", action="store_true")
    for command in ("verify-packet", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--packet-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_claim_candidate_status(args.root, args.evidence_packet_id)
        elif args.command in {"plan-generation", "generate-candidates"}:
            plan = build_claim_candidate_generation_plan(args.root, args.evidence_packet_id, args.packet_id, args.candidate_id); result = plan if args.command == "plan-generation" else execute_confirmed_claim_candidate_generation(args.root, plan, args.confirm_generation)
        elif args.command == "verify-packet": result = verify_claim_candidate_packet_boundary(args.root, args.packet_id)
        else: result = {"status": "passed", "passed": True, "packet_id": args.packet_id, "next_manual_steps": build_claim_candidate_next_commands(args.root, args.packet_id)}
    except SearchClaimCandidateCLIError as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
