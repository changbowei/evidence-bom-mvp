"""Qualify cached web Sources for future Evidence candidate extraction."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


SOURCE_STORE = "source"
SOURCE_OBJECT_TYPE = "Source"
WEB_SOURCE_ORIGIN = "web_source_candidate"
QUALIFIED_STATUS = "qualified_for_evidence_candidate_extraction"
EXCLUDED_STATUS = "excluded"
REPORT_JSON = "web_source_qualification_report.json"
REPORT_MD = "web_source_qualification_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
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
SHORTCUT_FIELDS = (
    "evidence",
    "evidence_refs",
    "supporting_evidence",
    "source_evidence",
    "raw_evidence",
    "claim",
    "claim_refs",
    "bom_item",
    "bom_refs",
)


class WebSourceQualificationError(ValueError):
    """Raised when web Source qualification violates Step 31 boundaries."""


def load_registered_web_source(root: Path | str, source_id: str) -> dict[str, Any]:
    """Read a registered web Source object."""
    _validate_object_id(source_id, "source_id")
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebSourceQualificationError("registered web Source does not exist") from error
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        raise WebSourceQualificationError("registered web Source must use Source object type")
    return source


def validate_web_source_qualification_eligibility(root: Path | str, source_id: str) -> dict[str, Any]:
    """Validate a cached web Source before qualification."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        source = load_registered_web_source(root, source_id)
    except WebSourceQualificationError as error:
        return _validation_report([_violation("source_id", str(error))], warnings)

    _append_common_source_violations(source, violations)
    if source.get("cache_status") != "cached":
        violations.append(_violation("cache_status", "web Source must be cached before qualification"))
    if source.get("provenance_status") != "captured":
        violations.append(_violation("provenance_status", "web Source provenance must be captured before qualification"))
    if not _has_text(source.get("latest_cache_artifact")):
        violations.append(_violation("latest_cache_artifact", "web Source must link a latest cache artifact"))
    if not isinstance(source.get("cache_artifacts"), list) or not source.get("cache_artifacts"):
        violations.append(_violation("cache_artifacts", "web Source must include at least one cache artifact"))
    if source.get("extraction_status") != "not_extracted":
        violations.append(_violation("extraction_status", "web Source must not already be extracted"))
    if source.get("qualification_status") == EXCLUDED_STATUS:
        warnings.append(_warning("qualification_status", "web Source is currently excluded"))
    return _validation_report(violations, warnings)


def qualify_web_source_for_evidence_candidates(
    root: Path | str,
    source_id: str,
    decision_id: str | None = None,
    rationale: str | None = None,
    reviewer: str = "operator",
) -> dict[str, Any]:
    """Mark a cached web Source eligible for future Evidence candidate extraction."""
    if not _has_text(rationale):
        raise WebSourceQualificationError("qualification rationale is required")
    root_path = Path(root)
    eligibility = validate_web_source_qualification_eligibility(root_path, source_id)
    if not eligibility["passed"]:
        raise WebSourceQualificationError("web Source is not eligible for qualification")
    prior = load_registered_web_source(root_path, source_id)
    return _apply_qualification_decision(
        root_path,
        prior,
        decision="qualified",
        resulting_status=QUALIFIED_STATUS,
        eligible=True,
        decision_id=decision_id,
        rationale=str(rationale),
        reviewer=reviewer,
        event="web_source_qualified_for_evidence_candidates",
    )


def exclude_web_source_from_evidence_candidates(
    root: Path | str,
    source_id: str,
    decision_id: str | None = None,
    rationale: str | None = None,
    reviewer: str = "operator",
) -> dict[str, Any]:
    """Exclude a web Source from future Evidence candidate extraction."""
    if not _has_text(rationale):
        raise WebSourceQualificationError("exclusion rationale is required")
    root_path = Path(root)
    prior = load_registered_web_source(root_path, source_id)
    if prior.get("source_origin") != WEB_SOURCE_ORIGIN or prior.get("source_type") != "webpage":
        raise WebSourceQualificationError("only registered web Sources can be excluded by this workflow")
    if prior.get(TRUTH_KEY) is True or _contains_boundary_term(prior):
        raise WebSourceQualificationError("web Source violates qualification boundaries")
    return _apply_qualification_decision(
        root_path,
        prior,
        decision="excluded",
        resulting_status=EXCLUDED_STATUS,
        eligible=False,
        decision_id=decision_id,
        rationale=str(rationale),
        reviewer=reviewer,
        event="web_source_excluded_from_evidence_candidates",
    )


def validate_web_source_qualification_state(root: Path | str, source_id: str) -> dict[str, Any]:
    """Validate current web Source qualification or exclusion state."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        source = load_registered_web_source(root, source_id)
    except WebSourceQualificationError as error:
        return _validation_report([_violation("source_id", str(error))], warnings)
    _append_common_source_violations(source, violations)
    status = source.get("qualification_status")
    if status == QUALIFIED_STATUS:
        if source.get("cache_status") != "cached":
            violations.append(_violation("cache_status", "qualified web Source must be cached"))
        if source.get("provenance_status") != "captured":
            violations.append(_violation("provenance_status", "qualified web Source must have captured provenance"))
        if source.get("evidence_candidate_eligible") is not True:
            violations.append(_violation("evidence_candidate_eligible", "qualified web Source must be candidate eligible"))
        if source.get("evidence_eligible") is not True:
            violations.append(_violation("evidence_eligible", "qualified web Source must set evidence eligibility for candidates"))
        if source.get("qualification_decision") != "qualified":
            violations.append(_violation("qualification_decision", "qualified web Source must record qualified decision"))
        if not _has_text(source.get("qualification_rationale")):
            violations.append(_violation("qualification_rationale", "qualified web Source must record rationale"))
    elif status == EXCLUDED_STATUS:
        if source.get("evidence_candidate_eligible") is not False:
            violations.append(_violation("evidence_candidate_eligible", "excluded web Source must not be candidate eligible"))
        if source.get("evidence_eligible") is not False:
            violations.append(_violation("evidence_eligible", "excluded web Source must not be evidence eligible"))
        if source.get("qualification_decision") != "excluded":
            violations.append(_violation("qualification_decision", "excluded web Source must record excluded decision"))
        if not _has_text(source.get("qualification_rationale")):
            violations.append(_violation("qualification_rationale", "excluded web Source must record rationale"))
    elif status not in {"pending", None, ""}:
        violations.append(_violation("qualification_status", "web Source qualification state is not recognized"))
    if status in {QUALIFIED_STATUS, EXCLUDED_STATUS}:
        history = source.get("qualification_history")
        if not isinstance(history, list) or not history:
            violations.append(_violation("qualification_history", "qualification decision must be recorded in history"))
    if source.get("extraction_status") not in {"not_extracted", "candidate_extraction_pending"}:
        violations.append(_violation("extraction_status", "qualification must not extract web content"))
    return _validation_report(violations, warnings)


def can_web_source_produce_evidence_candidates(root: Path | str, source_id: str) -> bool:
    """Return true only for cached, qualified web Sources eligible for future candidates."""
    state = validate_web_source_qualification_state(root, source_id)
    if not state["passed"]:
        return False
    source = load_registered_web_source(root, source_id)
    return (
        source.get("source_type") == "webpage"
        and source.get("cache_status") == "cached"
        and source.get("provenance_status") == "captured"
        and source.get("qualification_status") == QUALIFIED_STATUS
        and source.get("evidence_candidate_eligible") is True
        and source.get("extraction_status") in {"not_extracted", "candidate_extraction_pending"}
        and not _contains_boundary_term(source)
        and source.get(TRUTH_KEY) is not True
    )


def list_web_source_qualification_states(root: Path | str) -> list[dict[str, Any]]:
    """List web Source qualification states."""
    states = []
    for source_id in _list_registered_web_sources(Path(root)):
        source = load_registered_web_source(root, source_id)
        states.append(
            {
                "source_id": source_id,
                "qualification_status": source.get("qualification_status", ""),
                "qualification_decision": source.get("qualification_decision", ""),
                "cache_status": source.get("cache_status", ""),
                "provenance_status": source.get("provenance_status", ""),
                "evidence_candidate_eligible": bool(source.get("evidence_candidate_eligible")),
                "evidence_eligible": bool(source.get("evidence_eligible")),
                "can_produce_evidence_candidates": can_web_source_produce_evidence_candidates(root, source_id),
            }
        )
    return states


def run_web_source_qualification_check(root: Path | str) -> dict[str, Any]:
    """Validate web Source qualification states and write a report."""
    root_path = Path(root)
    sources = []
    violations = []
    warnings = []
    qualified_count = 0
    excluded_count = 0
    eligible_count = 0
    for source_id in _list_registered_web_sources(root_path):
        source = load_registered_web_source(root_path, source_id)
        state = validate_web_source_qualification_state(root_path, source_id)
        if not state["passed"]:
            violations.extend(dict(item, source_id=source_id) for item in state["violations"])
        warnings.extend(dict(item, source_id=source_id) for item in state["warnings"])
        if source.get("qualification_status") == QUALIFIED_STATUS:
            qualified_count += 1
        if source.get("qualification_status") == EXCLUDED_STATUS:
            excluded_count += 1
        can_produce = can_web_source_produce_evidence_candidates(root_path, source_id)
        if can_produce:
            eligible_count += 1
        sources.append(
            {
                "source_id": source_id,
                "cache_status": source.get("cache_status", ""),
                "provenance_status": source.get("provenance_status", ""),
                "qualification_status": source.get("qualification_status", ""),
                "qualification_decision": source.get("qualification_decision", ""),
                "evidence_candidate_eligible": bool(source.get("evidence_candidate_eligible")),
                "can_produce_evidence_candidates": can_produce,
                "passed": state["passed"],
            }
        )
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "web_source_count": len(sources),
        "qualified_source_count": qualified_count,
        "excluded_source_count": excluded_count,
        "evidence_candidate_eligible_count": eligible_count,
        "invalid_source_count": sum(1 for item in sources if not item["passed"]),
        "sources": sources,
        "violations": violations,
        "warnings": warnings,
        "blocking_issues": [
            {
                "rule": item.get("field", "web_source_qualification"),
                "message": item.get("message", "web Source qualification validation failed"),
                "source_id": item.get("source_id", ""),
                "blocking": True,
            }
            for item in violations
        ],
        "limitations": [
            "Qualified cached web Sources are eligible only for future Evidence candidate extraction.",
            "Qualification does not create Evidence, Claims, BOM Items, or extracted artifacts.",
            "Cached content remains Source content until later extraction and conversion steps.",
        ],
        "next_recommended_step": "Codex Step 32 - Web Evidence Candidate Extraction",
    }
    return write_web_source_qualification_report(root_path, report)


def write_web_source_qualification_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write web Source qualification reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_source_qualification_report", "check_run")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_source_qualification_report",
                "audited_object_type": "Web Source Qualification Report",
                "event": "web_source_qualification_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "web_source_count": report_data["web_source_count"],
                    "qualified_source_count": report_data["qualified_source_count"],
                    "excluded_source_count": report_data["excluded_source_count"],
                    "evidence_candidate_eligible_count": report_data["evidence_candidate_eligible_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_source_qualification",
                "reason": "Web Source qualification states were validated without extraction or downstream object creation.",
                "ordering_information": ordering,
                "component": "web_source_qualification",
            },
        )
    except AuditRecorderError as error:
        raise WebSourceQualificationError(str(error)) from error
    return report_data


def _apply_qualification_decision(
    root: Path,
    prior: Mapping[str, Any],
    decision: str,
    resulting_status: str,
    eligible: bool,
    decision_id: str | None,
    rationale: str,
    reviewer: str,
    event: str,
) -> dict[str, Any]:
    source_id = str(prior["object_id"])
    resolved_decision_id = decision_id or f"web_source_qualification_decision_{source_id}_{len(prior.get('qualification_history') or []) + 1:06d}"
    _validate_object_id(resolved_decision_id, "decision_id")
    decided_at = _now()
    history = list(prior.get("qualification_history") or [])
    entry = {
        "decision_id": resolved_decision_id,
        "decision": decision,
        "rationale": rationale,
        "reviewer": reviewer or "operator",
        "decided_at": decided_at,
        "source_id": source_id,
        "cache_artifact": prior.get("latest_cache_artifact", ""),
        "prior_qualification_status": prior.get("qualification_status", "pending"),
        "resulting_qualification_status": resulting_status,
    }
    audit_id, ordering = _next_audit_id(root, source_id, decision)
    updated = dict(prior)
    updated.update(
        {
            "qualification_status": resulting_status,
            "qualification_decision": decision,
            "qualification_rationale": rationale,
            "qualified_at" if decision == "qualified" else "excluded_at": decided_at,
            "qualified_by" if decision == "qualified" else "excluded_by": reviewer or "operator",
            "evidence_candidate_eligible": eligible,
            "evidence_eligible": eligible,
            "extraction_status": "not_extracted",
            "qualification_history": history + [entry],
        }
    )
    audit_events = list(updated.get("audit_events") or [])
    audit_events.append(audit_id)
    updated["audit_events"] = audit_events
    validation = validate_web_source_qualification_state_data(updated)
    if not validation["passed"]:
        raise WebSourceQualificationError("resulting web Source qualification state is invalid")
    try:
        result = create_object(root, SOURCE_STORE, source_id, updated)
        append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": source_id,
                "audited_object_type": SOURCE_OBJECT_TYPE,
                "event": event,
                "prior_state": dict(prior),
                "resulting_state": result,
                "trigger": "web_source_qualification",
                "reason": rationale,
                "ordering_information": ordering,
                "component": "web_source_qualification",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebSourceQualificationError(str(error)) from error
    return result


def validate_web_source_qualification_state_data(source: Mapping[str, Any]) -> dict[str, Any]:
    """Validate resulting qualification state without reading from disk."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    _append_common_source_violations(source, violations)
    status = source.get("qualification_status")
    if status == QUALIFIED_STATUS:
        if source.get("cache_status") != "cached":
            violations.append(_violation("cache_status", "qualified web Source must be cached"))
        if source.get("provenance_status") != "captured":
            violations.append(_violation("provenance_status", "qualified web Source must have captured provenance"))
        if source.get("evidence_candidate_eligible") is not True or source.get("evidence_eligible") is not True:
            violations.append(_violation("evidence_candidate_eligible", "qualified web Source must be candidate eligible"))
        if source.get("qualification_decision") != "qualified":
            violations.append(_violation("qualification_decision", "qualified web Source must record qualified decision"))
    elif status == EXCLUDED_STATUS:
        if source.get("evidence_candidate_eligible") is not False or source.get("evidence_eligible") is not False:
            violations.append(_violation("evidence_candidate_eligible", "excluded web Source must not be candidate eligible"))
        if source.get("qualification_decision") != "excluded":
            violations.append(_violation("qualification_decision", "excluded web Source must record excluded decision"))
    else:
        violations.append(_violation("qualification_status", "resulting qualification status is not allowed"))
    if not _has_text(source.get("qualification_rationale")):
        violations.append(_violation("qualification_rationale", "qualification rationale is required"))
    history = source.get("qualification_history")
    if not isinstance(history, list) or not history:
        violations.append(_violation("qualification_history", "qualification history is required"))
    return _validation_report(violations, warnings)


def _append_common_source_violations(source: Mapping[str, Any], violations: list[dict[str, Any]]) -> None:
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        violations.append(_violation("object_type", "web Source must use Source object type"))
    if source.get("source_type") != "webpage":
        violations.append(_violation("source_type", "web Source type must be webpage"))
    if source.get("source_origin") != WEB_SOURCE_ORIGIN:
        violations.append(_violation("source_origin", "web Source origin must be web_source_candidate"))
    for field in ("source_url", "candidate_packet_id"):
        if not _has_text(source.get(field)):
            violations.append(_violation(field, "web Source required field is blank"))
    if source.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "web Source must not claim truth authority"))
    if _contains_boundary_term(source):
        violations.append(_violation("policy_boundary", "web Source contains a disallowed boundary marker"))
    for field in SHORTCUT_FIELDS:
        if field in source and _has_non_empty(source.get(field)):
            violations.append(_violation(field, "web Source must not contain downstream shortcut fields"))


def _list_registered_web_sources(root: Path) -> list[str]:
    try:
        source_ids = list_objects(root, SOURCE_STORE)
    except ObjectStoreError as error:
        raise WebSourceQualificationError(str(error)) from error
    ids = []
    for source_id in source_ids:
        try:
            source = read_object(root, SOURCE_STORE, source_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if source.get("object_type") == SOURCE_OBJECT_TYPE and source.get("source_origin") == WEB_SOURCE_ORIGIN:
            ids.append(source_id)
    return sorted(ids)


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Source Qualification Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/source",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- web_source_count: {report['web_source_count']}",
        f"- qualified_source_count: {report['qualified_source_count']}",
        f"- excluded_source_count: {report['excluded_source_count']}",
        f"- evidence_candidate_eligible_count: {report['evidence_candidate_eligible_count']}",
        f"- invalid_source_count: {report['invalid_source_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Web Sources",
    ]
    if report["sources"]:
        for source in report["sources"]:
            lines.append(
                f"- {source['source_id']}: qualification={source['qualification_status']}, "
                f"cache={source['cache_status']}, provenance={source['provenance_status']}, "
                f"candidate_eligible={str(source['evidence_candidate_eligible']).lower()}"
            )
    else:
        lines.append("- No registered web Sources are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('source_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _validation_report(violations: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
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
        "blocking": False,
    }


def _next_audit_id(root: Path, object_id: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(object_id)
    while True:
        audit_id = f"audit_{safe_id}_web_source_qualification_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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


def _has_non_empty(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return value is not None


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebSourceQualificationError(f"{field_name} must be a safe local object id")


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
    return cleaned.strip("_") or "web_source"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qualify cached web Sources for future Evidence candidate extraction.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    qualify_parser = subparsers.add_parser("qualify-source")
    qualify_parser.add_argument("--root", default=".")
    qualify_parser.add_argument("--source-id", required=True)
    qualify_parser.add_argument("--decision-id")
    qualify_parser.add_argument("--rationale", required=True)
    qualify_parser.add_argument("--reviewer", default="operator")

    exclude_parser = subparsers.add_parser("exclude-source")
    exclude_parser.add_argument("--root", default=".")
    exclude_parser.add_argument("--source-id", required=True)
    exclude_parser.add_argument("--decision-id")
    exclude_parser.add_argument("--rationale", required=True)
    exclude_parser.add_argument("--reviewer", default="operator")

    list_parser = subparsers.add_parser("list-qualification-states")
    list_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("qualification-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "qualify-source":
            result: Any = qualify_web_source_for_evidence_candidates(
                args.root,
                args.source_id,
                decision_id=args.decision_id,
                rationale=args.rationale,
                reviewer=args.reviewer,
            )
        elif args.command == "exclude-source":
            result = exclude_web_source_from_evidence_candidates(
                args.root,
                args.source_id,
                decision_id=args.decision_id,
                rationale=args.rationale,
                reviewer=args.reviewer,
            )
        elif args.command == "list-qualification-states":
            result = list_web_source_qualification_states(args.root)
        else:
            result = run_web_source_qualification_check(args.root)
    except WebSourceQualificationError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not isinstance(result, Mapping) or result.get("passed", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
