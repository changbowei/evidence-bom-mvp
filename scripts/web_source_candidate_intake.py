"""Manual Web Source Candidate intake without web fetching or Source creation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


LIFECYCLE_STORE = "lifecycle"
LIFECYCLE_OBJECT_TYPE = "Candidate Lifecycle"
WEB_CANDIDATE_TYPE = "web_source_candidate"
WEB_CANDIDATE_OBJECT_TYPE = "Web Source Candidate"
INTAKE_STATUS = "candidate_intake"
REPORT_JSON = "web_source_candidate_intake_report.json"
REPORT_MD = "web_source_candidate_intake_report.md"
ALLOWED_PROVIDERS = {"manual", "mock_search_result_adapter"}
DISALLOWED_OBJECT_TYPES = {"Source", "Evidence", "Claim", "BOM Item"}
DISALLOWED_CANDIDATE_TYPES = {
    "final" + "_bom",
    "bom_item_final",
    "selected" + "_process",
    "manufacturing" + "_feasibility",
}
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
REQUIRED_PACKET_FIELDS = (
    "object_type",
    "object_id",
    "candidate_type",
    "status",
    "lifecycle_target",
    "current_state",
    "previous_state",
    "resulting_state",
    "transition_reason",
    "provider",
    "candidates",
)
REQUIRED_CANDIDATE_FIELDS = (
    "candidate_object_type",
    "candidate_id",
    "search_query",
    "result_title",
    "result_url",
    "result_snippet",
    "discovered_at",
    "discovery_method",
    "proposed_source_type",
    "target_device_context",
    "applicability_hint",
    "authority_hint",
    "risk_flags",
    "candidate_status",
    "qualification_required",
    "cache_required",
    "audit_required",
    "notes",
)


class WebSourceCandidateIntakeError(ValueError):
    """Raised when Web Source Candidate intake violates MVP boundaries."""


def build_web_source_candidate_packet(
    packet_id: str | None = None,
    search_query: str = "",
    result_title: str = "",
    result_url: str = "",
    result_snippet: str = "",
    target_device_context: str = "",
    proposed_source_type: str = "webpage",
    discovered_at: str = "manual_intake",
    discovery_method: str = "manual",
    applicability_hint: str = "unknown",
    authority_hint: str = "unknown",
    risk_flags: Sequence[str] | None = None,
    notes: str = "",
    candidate_id: str | None = None,
    transition_reason: str = "Manual web result recorded as a candidate for later qualification and caching.",
) -> dict[str, Any]:
    """Build a candidate-only packet from local CLI/user-supplied metadata."""
    object_id = packet_id or f"web_source_candidate_packet_manual_{_slug(result_title or search_query or result_url)}"
    _validate_object_id(object_id, "packet_id")
    candidate_object_id = candidate_id or f"{object_id}_candidate_001"
    _validate_object_id(candidate_object_id, "candidate_id")
    return {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": object_id,
        "candidate_type": WEB_CANDIDATE_TYPE,
        "status": INTAKE_STATUS,
        "lifecycle_target": WEB_CANDIDATE_TYPE,
        "current_state": INTAKE_STATUS,
        "previous_state": "none",
        "resulting_state": INTAKE_STATUS,
        "transition_reason": transition_reason,
        "provider": "manual",
        "candidates": [
            {
                "candidate_object_type": WEB_CANDIDATE_OBJECT_TYPE,
                "candidate_id": candidate_object_id,
                "search_query": search_query,
                "result_title": result_title,
                "result_url": result_url,
                "result_snippet": result_snippet,
                "discovered_at": discovered_at,
                "discovery_method": discovery_method,
                "proposed_source_type": proposed_source_type,
                "target_device_context": target_device_context,
                "applicability_hint": applicability_hint,
                "authority_hint": authority_hint,
                "risk_flags": list(risk_flags or []),
                "candidate_status": "candidate",
                "qualification_required": True,
                "cache_required": True,
                "audit_required": True,
                "notes": notes,
            }
        ],
    }


def validate_web_source_candidate_packet(packet: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation results for a Web Source Candidate packet."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(packet, Mapping):
        return _validation_report([_violation("packet", "candidate packet must be a mapping")], warnings)

    missing_packet = [field for field in REQUIRED_PACKET_FIELDS if field not in packet]
    for field in missing_packet:
        violations.append(_violation(field, "required packet field is missing"))

    object_type = packet.get("object_type")
    if object_type in DISALLOWED_OBJECT_TYPES:
        violations.append(_violation("object_type", "candidate packet must not be a knowledge object"))
    elif object_type != LIFECYCLE_OBJECT_TYPE:
        violations.append(_violation("object_type", "candidate packet must use Candidate Lifecycle object type"))

    object_id = packet.get("object_id")
    if not _safe_object_id(object_id):
        violations.append(_violation("object_id", "packet id must be a safe local object id"))

    candidate_type = packet.get("candidate_type")
    if candidate_type in DISALLOWED_CANDIDATE_TYPES:
        violations.append(_violation("candidate_type", "candidate type crosses the MVP boundary"))
    elif candidate_type != WEB_CANDIDATE_TYPE:
        violations.append(_violation("candidate_type", "candidate type must be web_source_candidate"))

    if packet.get("status") != INTAKE_STATUS:
        violations.append(_violation("status", "packet status must be candidate_intake"))
    if packet.get("provider") not in ALLOWED_PROVIDERS:
        violations.append(_violation("provider", "candidate packet provider is not supported"))
    for field in ("lifecycle_target", "current_state", "previous_state", "resulting_state", "transition_reason"):
        if not _has_text(packet.get(field)):
            violations.append(_violation(field, "required lifecycle field is blank"))

    candidates = packet.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        violations.append(_violation("candidates", "packet must contain at least one candidate"))
        candidates = []

    if _contains_boundary_term(packet):
        violations.append(_violation("policy_boundary", "packet contains a disallowed boundary marker"))
    if _claims_truth_authority(packet):
        violations.append(_violation("truth_authority", "candidate packet must not claim truth authority"))

    for index, candidate in enumerate(candidates):
        _validate_candidate(candidate, index, violations, warnings)

    return _validation_report(violations, warnings)


def write_web_source_candidate_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a Web Source Candidate packet under stores/lifecycle."""
    root_path = Path(root)
    result = validate_web_source_candidate_packet(packet)
    if not result["passed"]:
        raise WebSourceCandidateIntakeError("web source candidate packet validation failed")

    packet_data = dict(packet)
    packet_id = str(packet_data["object_id"])
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    if packet_path.exists():
        raise WebSourceCandidateIntakeError("web source candidate packet already exists")

    audit_id, ordering = _next_audit_id(root_path, f"{packet_id}_created")
    packet_data["audit_event"] = audit_id
    try:
        created = create_object(root_path, LIFECYCLE_STORE, packet_id, packet_data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": packet_id,
                "audited_object_type": LIFECYCLE_OBJECT_TYPE,
                "event": "web_source_candidate_packet_created",
                "prior_state": {"object_id": packet_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_source_candidate_intake",
                "reason": "Manual Web Source Candidate packet was recorded for later qualification and caching.",
                "ordering_information": ordering,
                "component": "web_source_candidate_intake",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebSourceCandidateIntakeError(str(error)) from error
    return created


def list_web_source_candidate_packets(root: Path | str) -> list[str]:
    """List Web Source Candidate packet ids from the lifecycle store."""
    packet_ids: list[str] = []
    try:
        lifecycle_ids = list_objects(root, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebSourceCandidateIntakeError(str(error)) from error
    for object_id in lifecycle_ids:
        try:
            data = read_object(root, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if data.get("object_type") == LIFECYCLE_OBJECT_TYPE and data.get("candidate_type") == WEB_CANDIDATE_TYPE:
            packet_ids.append(object_id)
    return sorted(packet_ids)


def validate_web_source_candidate_packets(root: Path | str) -> dict[str, Any]:
    """Validate all Web Source Candidate packets without writing reports."""
    root_path = Path(root)
    packets = []
    violations = []
    warnings = []
    candidate_count = 0
    valid_candidate_count = 0
    invalid_candidate_count = 0
    for packet_id in list_web_source_candidate_packets(root_path):
        data = read_object(root_path, LIFECYCLE_STORE, packet_id)
        result = validate_web_source_candidate_packet(data)
        packet_candidate_count = len(data.get("candidates", [])) if isinstance(data.get("candidates"), list) else 0
        candidate_count += packet_candidate_count
        if result["passed"]:
            valid_candidate_count += packet_candidate_count
        else:
            invalid_candidate_count += packet_candidate_count
            violations.extend(
                dict(violation, packet_id=packet_id)
                for violation in result["violations"]
            )
        warnings.extend(dict(warning, packet_id=packet_id) for warning in result["warnings"])
        packets.append(
            {
                "packet_id": packet_id,
                "status": "passed" if result["passed"] else "failed",
                "passed": result["passed"],
                "candidate_count": packet_candidate_count,
            }
        )
    passed = not violations
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "packet_count": len(packets),
        "candidate_count": candidate_count,
        "valid_candidate_count": valid_candidate_count,
        "invalid_candidate_count": invalid_candidate_count,
        "packets": packets,
        "violations": violations,
        "warnings": warnings,
    }


def run_web_source_candidate_intake_check(root: Path | str) -> dict[str, Any]:
    """Validate current Web Source Candidate intake state and write a report."""
    validation = validate_web_source_candidate_packets(root)
    report = {
        "status": validation["status"],
        "passed": validation["passed"],
        "packet_count": validation["packet_count"],
        "candidate_count": validation["candidate_count"],
        "valid_candidate_count": validation["valid_candidate_count"],
        "invalid_candidate_count": validation["invalid_candidate_count"],
        "packets": validation["packets"],
        "violations": validation["violations"],
        "warnings": validation["warnings"],
        "blocking_issues": [
            {
                "rule": violation["field"],
                "message": violation["message"],
                "packet_id": violation.get("packet_id", ""),
                "blocking": True,
            }
            for violation in validation["violations"]
        ],
        "limitations": [
            "Candidate intake records proposed web sources only.",
            "No page fetching, Source registration, Evidence creation, Claim creation, or BOM integration happens in this step.",
            "Qualification and cache capture remain required before any downstream use.",
        ],
        "next_recommended_step": "Codex Step 29 - Manual URL Import and Web Source Registry Adapter",
    }
    return write_web_source_candidate_intake_report(root, report)


def write_web_source_candidate_intake_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write intake reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path, "intake_check_run")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_source_candidate_intake_report",
                "audited_object_type": "Web Source Candidate Intake Report",
                "event": "web_source_candidate_intake_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "packet_count": report_data["packet_count"],
                    "candidate_count": report_data["candidate_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_source_candidate_intake",
                "reason": "Web Source Candidate intake packets were validated without runtime web access.",
                "ordering_information": ordering,
                "component": "web_source_candidate_intake",
            },
        )
    except AuditRecorderError as error:
        raise WebSourceCandidateIntakeError(str(error)) from error
    return report_data


def _validate_candidate(candidate: Any, index: int, violations: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> None:
    prefix = f"candidates[{index}]"
    if not isinstance(candidate, Mapping):
        violations.append(_violation(prefix, "candidate must be a mapping"))
        return
    for field in REQUIRED_CANDIDATE_FIELDS:
        if field not in candidate:
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is missing"))

    object_type = candidate.get("object_type")
    if object_type in DISALLOWED_OBJECT_TYPES:
        violations.append(_violation(f"{prefix}.object_type", "candidate must not be a knowledge object"))
    candidate_object_type = candidate.get("candidate_object_type")
    if candidate_object_type in DISALLOWED_OBJECT_TYPES:
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate must remain candidate-only"))
    if candidate_object_type != WEB_CANDIDATE_OBJECT_TYPE:
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate object type must be Web Source Candidate"))

    if not _safe_object_id(candidate.get("candidate_id")):
        violations.append(_violation(f"{prefix}.candidate_id", "candidate id must be a safe local id"))
    for field in ("result_url", "search_query", "target_device_context"):
        if not _has_text(candidate.get(field)):
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is blank"))
    if _has_text(candidate.get("result_url")) and not _looks_like_url(str(candidate["result_url"])):
        warnings.append(_warning(f"{prefix}.result_url", "URL string is recorded but not fetched; review syntax before qualification"))

    for field in ("qualification_required", "cache_required", "audit_required"):
        if candidate.get(field) is not True:
            violations.append(_violation(f"{prefix}.{field}", "required boundary flag must be true"))
    if candidate.get("candidate_status") != "candidate":
        violations.append(_violation(f"{prefix}.candidate_status", "candidate status must be candidate"))

    if _candidate_claims_evidence(candidate):
        violations.append(_violation(prefix, "candidate must not claim that search result metadata is Evidence"))
    if _candidate_claims_direct_bom(candidate):
        violations.append(_violation(prefix, "candidate must not claim direct BOM creation"))
    if _candidate_claims_qualified_source(candidate):
        violations.append(_violation(prefix, "candidate must not mark itself as a qualified Source"))
    if candidate.get(TRUTH_KEY) is True:
        violations.append(_violation(f"{prefix}.{TRUTH_KEY}", "candidate must not claim truth authority"))


def _candidate_claims_evidence(candidate: Mapping[str, Any]) -> bool:
    evidence_word = "Evidence"
    marker_keys = {"snippet_is_" + evidence_word.lower(), "url_is_" + evidence_word.lower(), "is_" + evidence_word.lower()}
    if any(candidate.get(key) is True for key in marker_keys):
        return True
    text = json.dumps(candidate, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "snippet is evidence",
            "url is evidence",
            "search result is evidence",
            "candidate is evidence",
        )
    )


def _candidate_claims_direct_bom(candidate: Mapping[str, Any]) -> bool:
    text = json.dumps(candidate, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "direct bom creation",
            "directly create bom",
            "create bom item",
            "web-to-bom",
            "web to bom",
        )
    )


def _candidate_claims_qualified_source(candidate: Mapping[str, Any]) -> bool:
    if candidate.get("qualified_source") is True:
        return True
    if candidate.get("source_status") in {"qualified", "limited"}:
        return True
    text = json.dumps(candidate, sort_keys=True).lower()
    return "qualified source" in text


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if any(term in str(key) for term in BOUNDARY_TERMS):
                return True
            if _contains_boundary_term(item):
                return True
    elif isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    elif isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == TRUTH_KEY and item is True:
                return True
            if _claims_truth_authority(item):
                return True
    elif isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    return False


def _validation_report(violations: Sequence[Mapping[str, Any]], warnings: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "passed": not violations,
        "violations": list(violations),
        "warnings": list(warnings),
    }


def _violation(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": True,
    }


def _warning(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Source Candidate Intake Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/lifecycle",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- packet_count: {report['packet_count']}",
        f"- candidate_count: {report['candidate_count']}",
        f"- valid_candidate_count: {report['valid_candidate_count']}",
        f"- invalid_candidate_count: {report['invalid_candidate_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Packets",
    ]
    if report["packets"]:
        for packet in report["packets"]:
            lines.append(f"- {packet['packet_id']}: {packet['status']} ({packet['candidate_count']} candidates)")
    else:
        lines.append("- No Web Source Candidate packets are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('packet_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _next_packet_id(root: Path) -> str:
    lifecycle_dir = root / "stores" / LIFECYCLE_STORE
    lifecycle_dir.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        packet_id = f"web_source_candidate_packet_{index:06d}"
        if not (lifecycle_dir / f"{packet_id}.json").exists():
            return packet_id
        index += 1


def _next_audit_id(root: Path, stem: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_stem = _safe_filename_part(stem)
    while True:
        audit_id = f"audit_web_source_candidate_{safe_stem}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebSourceCandidateIntakeError(f"{field_name} must be a safe local object id")


def _safe_object_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and not value.startswith(".")
    )


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "web_source_candidate"


def _slug(value: str) -> str:
    lowered = value.lower().strip()
    cleaned = "".join(char if char.isalnum() else "_" for char in lowered)
    parts = [part for part in cleaned.split("_") if part]
    return "_".join(parts[:8]) or "manual"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _looks_like_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record manual Web Source Candidate packets without fetching pages.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-candidate")
    create_parser.add_argument("--root", default=".")
    create_parser.add_argument("--packet-id")
    create_parser.add_argument("--search-query", required=True)
    create_parser.add_argument("--result-title", required=True)
    create_parser.add_argument("--result-url", required=True)
    create_parser.add_argument("--result-snippet", required=True)
    create_parser.add_argument("--target-device-context", required=True)
    create_parser.add_argument("--proposed-source-type", default="webpage")
    create_parser.add_argument("--applicability-hint", default="unknown")
    create_parser.add_argument("--authority-hint", default="unknown")
    create_parser.add_argument("--risk-flag", action="append", default=[])
    create_parser.add_argument("--notes", default="")
    create_parser.add_argument("--discovered-at", default="manual_intake")

    list_parser = subparsers.add_parser("list-candidates")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-candidates")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("intake-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "create-candidate":
            root_path = Path(args.root)
            packet_id = args.packet_id or _next_packet_id(root_path)
            packet = build_web_source_candidate_packet(
                packet_id=packet_id,
                search_query=args.search_query,
                result_title=args.result_title,
                result_url=args.result_url,
                result_snippet=args.result_snippet,
                target_device_context=args.target_device_context,
                proposed_source_type=args.proposed_source_type,
                discovered_at=args.discovered_at,
                applicability_hint=args.applicability_hint,
                authority_hint=args.authority_hint,
                risk_flags=args.risk_flag,
                notes=args.notes,
            )
            result: Any = write_web_source_candidate_packet(root_path, packet)
        elif args.command == "list-candidates":
            result = list_web_source_candidate_packets(args.root)
        elif args.command == "validate-candidates":
            result = validate_web_source_candidate_packets(args.root)
        else:
            result = run_web_source_candidate_intake_check(args.root)
    except WebSourceCandidateIntakeError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
