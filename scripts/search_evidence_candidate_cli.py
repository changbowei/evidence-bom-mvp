"""Operator-guided deterministic Evidence Candidate extraction from cached Sources."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_evidence_candidate_extractor import (
    WebEvidenceCandidateExtractorError,
    build_web_evidence_candidate_packet,
    extract_candidate_excerpts_from_cached_content,
    load_latest_web_cache_artifact,
    validate_web_evidence_candidate_packet,
    write_web_evidence_candidate_packet,
)


REPORT_JSON = "search_evidence_candidate_report.json"
REPORT_MD = "search_evidence_candidate_report.md"
PACKET_PREFIX = "web_evidence_candidate_packet_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = ("selected" + "_process", "recommended" + "_process", "manufacturing" + "_feasibility", "process" + "_selection", "process" + "_recommendation", "reliability" + "_score", "Process" + "Claim", "Process" + "Evidence", "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent")


class SearchEvidenceCandidateCLIError(ValueError):
    """Raised when candidate extraction violates explicit stage boundaries."""


def collect_evidence_candidate_status(root: Path | str, source_id: str) -> dict[str, Any]:
    """Return read-only candidate extraction eligibility status."""
    issues: list[dict[str, Any]] = []
    try: source = read_object(root, "source", source_id) if _has_text(source_id) else {}
    except (FileNotFoundError, ObjectStoreError) as error: source = {}; issues.append(_issue("source_id", f"Source does not exist: {error}"))
    if not _has_text(source_id): issues.append(_issue("source_id", "source_id must be explicitly supplied"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "mode": "status", "source_id": source_id, "source_found": bool(source), "cache_status": source.get("cache_status", "unknown"), "provenance_status": source.get("provenance_status", "not_captured"), "qualification_status": source.get("qualification_status", "unknown"), "evidence_candidate_eligible": source.get("evidence_candidate_eligible", False), "existing_packet_count": _packet_count(root, source_id), "blocking_issues": issues, "limitations": _limitations()}


def build_evidence_candidate_extraction_plan(root: Path | str, source_id: str, packet_id: str, target_terms: Sequence[str]) -> dict[str, Any]:
    """Build a read-only deterministic extraction plan."""
    if not _has_text(source_id): raise SearchEvidenceCandidateCLIError("source_id must be explicitly supplied")
    if not _has_text(packet_id): raise SearchEvidenceCandidateCLIError("packet_id must be explicitly supplied")
    terms = list(dict.fromkeys(term.strip() for term in target_terms if _has_text(term)))
    if not terms: raise SearchEvidenceCandidateCLIError("at least one target term must be supplied")
    _validate_id(source_id, "source_id"); _validate_id(packet_id, "packet_id")
    try: artifact = load_latest_web_cache_artifact(root, source_id)
    except WebEvidenceCandidateExtractorError as error: raise SearchEvidenceCandidateCLIError(str(error)) from error
    plan = {"object_type": "Evidence Candidate Extraction Plan", "source_id": source_id, "cache_artifact_id": artifact.get("artifact_id", ""), "content_path": artifact.get("content_path", ""), "content_sha256": artifact.get("content_sha256", ""), "packet_id": packet_id, "target_terms": terms, "operator_confirmation_required": True, "extraction_confirmed": False, "deterministic_local_extraction_only": True, "verbatim_excerpt_required": True, "source_location_required": True, "evidence_candidate_packet_created": False, "formal_evidence_created": False, "claim_candidate_created": False, "claim_created": False, "bom_created": False, "warnings": ["Evidence Candidates are not formal Evidence."], "next_manual_steps": build_evidence_candidate_next_commands(root, packet_id)}
    validation = validate_evidence_candidate_extraction_plan(root, plan)
    if not validation["passed"]: raise SearchEvidenceCandidateCLIError("Evidence Candidate extraction plan is not valid")
    return plan


def validate_evidence_candidate_extraction_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate qualified Source, cache hash, explicit target terms, and packet boundary."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping): return _validation([_issue("plan", "extraction plan must be an object")])
    if plan.get("object_type") != "Evidence Candidate Extraction Plan": violations.append(_issue("object_type", "plan must use Evidence Candidate Extraction Plan object type"))
    for field in ("source_id", "cache_artifact_id", "content_path", "content_sha256", "packet_id"):
        if not _has_text(plan.get(field)): violations.append(_issue(field, "required extraction plan field is missing"))
    if not isinstance(plan.get("target_terms"), list) or not all(_has_text(item) for item in plan.get("target_terms", [])): violations.append(_issue("target_terms", "at least one non-empty target term is required"))
    for field in ("operator_confirmation_required", "deterministic_local_extraction_only", "verbatim_excerpt_required", "source_location_required"):
        if plan.get(field) is not True: violations.append(_issue(field, "candidate extraction boundary flag must be true"))
    for field in ("extraction_confirmed", "evidence_candidate_packet_created", "formal_evidence_created", "claim_candidate_created", "claim_created", "bom_created"):
        if plan.get(field) is not False: violations.append(_issue(field, "planning must not perform extraction or downstream work"))
    if _claims_truth(plan) or _contains_boundary_term(plan): violations.append(_issue("policy_boundary", "extraction plan contains a disallowed boundary marker"))
    packet_id = str(plan.get("packet_id", ""))
    if packet_id and not packet_id.startswith(PACKET_PREFIX): violations.append(_issue("packet_id", f"packet_id must start with {PACKET_PREFIX}"))
    if packet_id and (Path(root) / "stores" / "lifecycle" / f"{packet_id}.json").exists(): violations.append(_issue("packet_id", "candidate packet already exists"))
    source_id = str(plan.get("source_id", ""))
    try:
        source = read_object(root, "source", source_id); artifact = load_latest_web_cache_artifact(root, source_id)
    except (FileNotFoundError, ObjectStoreError, WebEvidenceCandidateExtractorError) as error:
        violations.append(_issue("source_id", f"Source is not eligible for extraction: {error}")); return _validation(violations)
    expected = {"object_type": "Source", "source_type": "webpage", "cache_status": "cached", "provenance_status": "captured", "qualification_status": "qualified_for_evidence_candidate_extraction", "evidence_candidate_eligible": True}
    for field, value in expected.items():
        if source.get(field) != value: violations.append(_issue(field, f"Source must have {field}={value!r}"))
    if source.get(TRUTH_KEY) is True or _contains_boundary_term(source): violations.append(_issue("source_boundary", "Source violates extraction policy boundaries"))
    for field in ("artifact_id", "content_path", "content_sha256"):
        plan_field = "cache_artifact_id" if field == "artifact_id" else field
        if plan.get(plan_field) != artifact.get(field): violations.append(_issue(plan_field, "plan does not match validated cache artifact"))
    return _validation(violations)


def execute_confirmed_evidence_candidate_extraction(root: Path | str, plan: Mapping[str, Any], confirm_extraction: bool = False) -> dict[str, Any]:
    """Create one candidate-only packet after explicit confirmation."""
    if not confirm_extraction: return _report(root, plan, "blocked", False, [_issue("explicit_confirmation", "extraction requires --confirm-extraction")])
    validation = validate_evidence_candidate_extraction_plan(root, plan)
    if not validation["passed"]: return _report(root, plan, "failed", False, validation["violations"])
    try:
        excerpts = extract_candidate_excerpts_from_cached_content(root, str(plan["source_id"]), {"target_terms": list(plan["target_terms"])})
        packet = build_web_evidence_candidate_packet(root, str(plan["source_id"]), excerpts, packet_id=str(plan["packet_id"]))
        write_web_evidence_candidate_packet(root, packet)
    except WebEvidenceCandidateExtractorError as error:
        return _report(root, plan, "failed", False, [_issue("extraction", str(error))])
    boundary = verify_evidence_candidate_packet_boundary(root, str(plan["packet_id"]))
    report = _report(root, plan, "passed" if boundary["passed"] else "failed", True, boundary["violations"])
    return write_search_evidence_candidate_report(root, report)


def verify_evidence_candidate_packet_boundary(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Verify packet candidates are verbatim, located, and candidate-only."""
    try: packet = read_object(root, "lifecycle", packet_id)
    except (FileNotFoundError, ObjectStoreError) as error: return _validation([_issue("packet_id", f"candidate packet does not exist: {error}")])
    result = validate_web_evidence_candidate_packet(root, packet)
    issues = [_issue(item.get("field", "packet"), item.get("message", "invalid packet")) for item in result.get("violations", [])]
    if packet.get("object_type") != "Candidate Lifecycle" or packet.get("candidate_type") != "web_evidence_candidate": issues.append(_issue("candidate_boundary", "packet must remain Candidate Lifecycle"))
    if any(candidate.get("candidate_object_type") != "Evidence Candidate" for candidate in packet.get("candidates", [])): issues.append(_issue("candidate_boundary", "all entries must be Evidence Candidate objects"))
    downstream = _downstream_counts(root, str(packet.get("source_id", "")))
    if any(downstream.values()): issues.append(_issue("downstream_boundary", "extraction created a downstream knowledge object"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "candidate_count": len(packet.get("candidates", [])), "downstream_counts": downstream}


def build_evidence_candidate_next_commands(root: Path | str, packet_id: str) -> list[dict[str, Any]]:
    """Return informational next commands without executing Claim or review stages."""
    return [{"stage": "verify_packet", "command": f"python -m scripts.search_evidence_candidate_cli verify-packet --root . --packet-id {packet_id}", "executed": False}, {"stage": "claim_candidate_planning", "command": "Use the separate Claim Candidate workflow only after packet review.", "executed": False}]


def write_search_evidence_candidate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated reports and append one report audit event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try: append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_evidence_candidate_report", "audited_object_type": "Search Evidence Candidate Report", "event": "search_evidence_candidate_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "packet_id": data.get("packet_id", ""), "evidence_candidate_count": data.get("evidence_candidate_count", 0)}, "trigger": "search_evidence_candidate_cli", "reason": "Explicit candidate-only extraction boundary was reported.", "ordering_information": ordering, "component": "search_evidence_candidate_cli"})
    except AuditRecorderError as error: raise SearchEvidenceCandidateCLIError(str(error)) from error
    return data


def _report(root: Path | str, plan: Mapping[str, Any], status: str, created: bool, issues: list[dict[str, Any]]) -> dict[str, Any]:
    packet_id = str(plan.get("packet_id", "")); source_id = str(plan.get("source_id", "")); packet = {}
    try: packet = read_object(root, "lifecycle", packet_id) if packet_id else {}
    except (FileNotFoundError, ObjectStoreError): pass
    counts = _downstream_counts(root, source_id)
    return {"status": status, "passed": status == "passed" and not issues, "mode": "extract_candidates", "source_id": source_id, "packet_id": packet_id, "explicit_confirmation_received": status != "blocked", "extraction_plan_valid": validate_evidence_candidate_extraction_plan(root, plan)["passed"] if status == "blocked" else status == "passed", "evidence_candidate_packet_created": created, "evidence_candidate_count": len(packet.get("candidates", [])), "formal_evidence_created_count": counts["evidence"], "claim_candidate_created_count": counts["claim_candidate"], "claim_created_count": counts["claim"], "bom_created_count": counts["bom"], "candidate_only_boundary_passed": status == "passed" and not issues, "warnings": list(plan.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": list(plan.get("next_manual_steps", [])), "next_recommended_step": "Review Evidence Candidates before separate Claim Candidate generation."}


def _packet_count(root: Path | str, source_id: str) -> int:
    directory = Path(root) / "stores" / "lifecycle"; count = 0
    for path in directory.glob("*.json") if directory.is_dir() else []:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if data.get("candidate_type") == "web_evidence_candidate" and data.get("source_id") == source_id: count += 1
    return count
def _downstream_counts(root: Path | str, token: str) -> dict[str, int]:
    counts = {key: 0 for key in ("evidence", "claim_candidate", "claim", "bom", "conflict", "unknown_gap", "review", "extracted")}
    for key in ("evidence", "claim", "bom", "conflict", "unknown_gap", "review"):
        directory = Path(root) / "stores" / key
        if directory.is_dir(): counts[key] = sum(1 for path in directory.glob("*.json") if token and (token in path.name or token in path.read_text(encoding="utf-8", errors="replace")))
    lifecycle = Path(root) / "stores" / "lifecycle"
    if lifecycle.is_dir():
        for path in lifecycle.glob("*.json"):
            try: data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError): continue
            if data.get("candidate_type") == "web_claim_candidate" and token and token in json.dumps(data): counts["claim_candidate"] += 1
    extracted = Path(root) / "extracted"
    if extracted.is_dir(): counts["extracted"] = sum(1 for path in extracted.glob("*") if path.is_file() and token in path.read_text(encoding="utf-8", errors="replace"))
    return counts
def _limitations() -> list[str]: return ["Cached content remains Source content.", "Evidence Candidates are not formal Evidence.", "Claim Candidate generation and all downstream stages remain separate."]
def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchEvidenceCandidateCLIError(f"{field} must be a safe local object id")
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
    while (directory / f"audit_search_evidence_candidate_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_evidence_candidate_demo_run_{ordering:06d}", ordering
def _markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search Evidence Candidate Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"})
    lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit deterministic Evidence Candidate extraction."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--source-id", required=True)
    for command in ("plan-extraction", "extract-candidates"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--source-id", required=True); child.add_argument("--packet-id", required=True); child.add_argument("--target-term", action="append", required=True)
        if command == "extract-candidates": child.add_argument("--confirm-extraction", action="store_true")
    verify = sub.add_parser("verify-packet"); verify.add_argument("--root", default="."); verify.add_argument("--packet-id", required=True)
    nxt = sub.add_parser("next-commands"); nxt.add_argument("--root", default="."); nxt.add_argument("--packet-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_evidence_candidate_status(args.root, args.source_id)
        elif args.command in {"plan-extraction", "extract-candidates"}:
            plan = build_evidence_candidate_extraction_plan(args.root, args.source_id, args.packet_id, args.target_term); result = plan if args.command == "plan-extraction" else execute_confirmed_evidence_candidate_extraction(args.root, plan, args.confirm_extraction)
        elif args.command == "verify-packet": result = verify_evidence_candidate_packet_boundary(args.root, args.packet_id)
        else: result = {"status": "passed", "passed": True, "packet_id": args.packet_id, "next_manual_steps": build_evidence_candidate_next_commands(args.root, args.packet_id)}
    except SearchEvidenceCandidateCLIError as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
