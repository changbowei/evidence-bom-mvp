"""Operator-guided registration of one explicit Web Source Candidate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.live_search_adapter import get_live_search_adapter_config
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_fetch_adapter import get_fetch_adapter_config
from scripts.web_source_registry_adapter import (
    WebSourceRegistryAdapterError,
    load_web_source_candidate_packet,
    register_web_source_from_candidate,
    select_web_source_candidate,
    validate_registered_web_source,
    validate_web_source_candidate_for_registration,
)


REPORT_JSON = "search_source_registration_report.json"
REPORT_MD = "search_source_registration_report.md"
SOURCE_ID_PREFIX = "source_web_search_registration_"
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


class SearchSourceRegistrationCLIError(ValueError):
    """Raised when operator-guided Source registration violates its boundary."""


def collect_registration_status(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Return read-only registration status for one candidate packet."""
    root_path = Path(root)
    try:
        candidates = list_selectable_candidates(root_path, packet_id)
        issues: list[dict[str, Any]] = []
    except SearchSourceRegistrationCLIError as error:
        candidates = []
        issues = [_issue("candidate_packet", str(error))]
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "mode": "status",
        "packet_id": packet_id,
        "packet_exists": (root_path / "stores" / "lifecycle" / f"{packet_id}.json").is_file(),
        "candidate_count": len(candidates),
        "selectable_candidates": candidates,
        "operator_selection_required": True,
        "rank_is_not_authority": True,
        "live_search_enabled": bool(get_live_search_adapter_config(root_path).get("live_search_enabled")),
        "live_fetch_enabled": bool(get_fetch_adapter_config(root_path).get("live_fetch_enabled")),
        "blocking_issues": issues,
        "limitations": _limitations(),
    }


def list_selectable_candidates(root: Path | str, packet_id: str) -> list[dict[str, Any]]:
    """List every valid candidate without selecting one by position or rank."""
    try:
        packet = load_web_source_candidate_packet(root, packet_id)
    except WebSourceRegistryAdapterError as error:
        raise SearchSourceRegistrationCLIError(str(error)) from error
    candidates: list[dict[str, Any]] = []
    for position, candidate in enumerate(packet.get("candidates", []), start=1):
        if not isinstance(candidate, Mapping):
            continue
        validation = validate_web_source_candidate_for_registration(packet, candidate)
        candidates.append(
            {
                "candidate_id": candidate.get("candidate_id", ""),
                "result_title": candidate.get("result_title", ""),
                "result_url": candidate.get("result_url", ""),
                "result_snippet": candidate.get("result_snippet", ""),
                "rank": candidate.get("rank"),
                "packet_position": position,
                "rank_is_not_authority": True,
                "qualification_required": candidate.get("qualification_required") is True,
                "cache_required": candidate.get("cache_required") is True,
                "audit_required": candidate.get("audit_required") is True,
                "selectable": validation["passed"],
                "violations": validation["violations"],
            }
        )
    return candidates


def build_source_registration_plan(
    root: Path | str,
    packet_id: str,
    candidate_id: str,
    source_id: str,
) -> dict[str, Any]:
    """Build a read-only plan for one explicitly selected candidate."""
    if not _has_text(candidate_id):
        raise SearchSourceRegistrationCLIError("candidate_id must be explicitly supplied")
    if not _has_text(source_id):
        raise SearchSourceRegistrationCLIError("source_id must be explicitly supplied")
    _validate_object_id(source_id, "source_id")
    try:
        packet = load_web_source_candidate_packet(root, packet_id)
        candidate = select_web_source_candidate(packet, candidate_id)
    except WebSourceRegistryAdapterError as error:
        raise SearchSourceRegistrationCLIError(str(error)) from error
    candidate_validation = validate_web_source_candidate_for_registration(packet, candidate)
    plan = {
        "object_type": "Source Registration Plan",
        "packet_id": packet_id,
        "candidate_id": candidate_id,
        "proposed_source_id": source_id,
        "result_title": candidate.get("result_title", ""),
        "result_url": candidate.get("result_url", ""),
        "result_snippet": candidate.get("result_snippet", ""),
        "search_query": candidate.get("search_query", ""),
        "target_device_context": candidate.get("target_device_context", ""),
        "rank": candidate.get("rank"),
        "rank_is_not_authority": True,
        "operator_selection_required": True,
        "registration_confirmed": False,
        "source_registration_only": True,
        "qualification_required": candidate.get("qualification_required") is True,
        "cache_required": candidate.get("cache_required") is True,
        "audit_required": candidate.get("audit_required") is True,
        "fetch_performed": False,
        "cache_performed": False,
        "qualification_performed": False,
        "evidence_creation_performed": False,
        "claim_creation_performed": False,
        "bom_creation_performed": False,
        "warnings": [
            "Search rank is metadata, not authority and not an automatic selection rule.",
            "The URL and discovery snippet are candidate metadata, not Evidence.",
        ],
        "next_manual_steps": _next_manual_steps(source_id),
    }
    validation = validate_source_registration_plan(root, plan)
    if not candidate_validation["passed"] or not validation["passed"]:
        raise SearchSourceRegistrationCLIError("source registration plan is not valid")
    return plan


def validate_source_registration_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate explicit selection and non-downstream registration boundaries."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "registration plan must be an object")])
    required_text = (
        "packet_id",
        "candidate_id",
        "proposed_source_id",
        "result_title",
        "result_url",
        "search_query",
        "target_device_context",
    )
    for field in required_text:
        if not _has_text(plan.get(field)):
            violations.append(_issue(field, "required registration plan field is missing"))
    if plan.get("object_type") != "Source Registration Plan":
        violations.append(_issue("object_type", "plan must use Source Registration Plan object type"))
    for field in ("rank_is_not_authority", "operator_selection_required", "source_registration_only", "qualification_required", "cache_required", "audit_required"):
        if plan.get(field) is not True:
            violations.append(_issue(field, "registration boundary flag must be true"))
    if plan.get("registration_confirmed") is not False:
        violations.append(_issue("registration_confirmed", "planning must not claim registration confirmation"))
    for field in ("fetch_performed", "cache_performed", "qualification_performed", "evidence_creation_performed", "claim_creation_performed", "bom_creation_performed"):
        if plan.get(field) is not False:
            violations.append(_issue(field, "registration plan must not perform downstream work"))
    source_id = plan.get("proposed_source_id")
    if _has_text(source_id):
        try:
            _validate_object_id(source_id, "proposed_source_id")
        except SearchSourceRegistrationCLIError as error:
            violations.append(_issue("proposed_source_id", str(error)))
        if not str(source_id).startswith(SOURCE_ID_PREFIX):
            violations.append(_issue("proposed_source_id", f"source_id must start with {SOURCE_ID_PREFIX}"))
        if (Path(root) / "stores" / "source" / f"{source_id}.json").exists():
            violations.append(_issue("proposed_source_id", "Source already exists"))
        if (Path(root) / "sources" / f"{source_id}.txt").exists():
            violations.append(_issue("proposed_source_id", "Source metadata stub already exists"))
    if _claims_truth(plan):
        violations.append(_issue(TRUTH_KEY, "registration plan must not claim truth authority"))
    if _contains_boundary_term(plan):
        violations.append(_issue("policy_boundary", "registration plan contains a disallowed boundary marker"))
    if not violations:
        try:
            packet = load_web_source_candidate_packet(root, str(plan["packet_id"]))
            candidate = select_web_source_candidate(packet, str(plan["candidate_id"]))
            candidate_result = validate_web_source_candidate_for_registration(packet, candidate)
            if not candidate_result["passed"]:
                violations.extend(_issue("candidate", item.get("message", "candidate validation failed")) for item in candidate_result["violations"])
            comparisons = {
                "result_title": candidate.get("result_title", ""),
                "result_url": candidate.get("result_url", ""),
                "result_snippet": candidate.get("result_snippet", ""),
                "search_query": candidate.get("search_query", ""),
                "target_device_context": candidate.get("target_device_context", ""),
            }
            for field, expected in comparisons.items():
                if plan.get(field) != expected:
                    violations.append(_issue(field, "plan field does not match the explicitly selected candidate"))
        except (WebSourceRegistryAdapterError, KeyError) as error:
            violations.append(_issue("candidate", str(error)))
    return _validation(violations)


def register_selected_candidate(
    root: Path | str,
    plan: Mapping[str, Any],
    confirm_registration: bool = False,
) -> dict[str, Any]:
    """Register exactly one selected candidate, only after explicit confirmation."""
    if not confirm_registration:
        return _registration_report(
            root,
            plan,
            status="blocked",
            source=None,
            blocking_issues=[_issue("explicit_confirmation", "registration requires --confirm-registration")],
        )
    validation = validate_source_registration_plan(root, plan)
    if not validation["passed"]:
        return _registration_report(root, plan, status="failed", source=None, blocking_issues=validation["violations"])
    try:
        source = register_web_source_from_candidate(
            root,
            str(plan["packet_id"]),
            candidate_id=str(plan["candidate_id"]),
            source_id=str(plan["proposed_source_id"]),
        )
    except WebSourceRegistryAdapterError as error:
        return _registration_report(root, plan, status="failed", source=None, blocking_issues=[_issue("registration", str(error))])
    boundary = verify_registered_source_boundary(root, str(plan["proposed_source_id"]))
    downstream = check_no_downstream_objects(root, str(plan["proposed_source_id"]))
    issues = list(boundary["violations"]) + list(downstream["blocking_issues"])
    report = _registration_report(root, plan, status="passed" if not issues else "failed", source=source, blocking_issues=issues)
    return write_source_registration_demo_report(root, report)


def verify_registered_source_boundary(root: Path | str, source_id: str) -> dict[str, Any]:
    """Verify that a registered Source remains pending, uncached, and non-evidence."""
    violations: list[dict[str, Any]] = []
    try:
        source = read_object(root, "source", source_id)
        adapter_validation = validate_registered_web_source(root, source_id)
    except (FileNotFoundError, ObjectStoreError, WebSourceRegistryAdapterError) as error:
        return {"passed": False, "source": {}, "violations": [_issue("source", str(error))]}
    expected = {
        "object_type": "Source",
        "source_type": "webpage",
        "source_origin": "web_source_candidate",
        "cache_status": "not_cached",
        "qualification_status": "pending",
        "extraction_status": "not_extracted",
        "evidence_eligible": False,
    }
    for field, value in expected.items():
        if source.get(field) != value:
            violations.append(_issue(field, f"registered Source must keep {field}={value!r}"))
    if "evidence_candidate_eligible" in source and source.get("evidence_candidate_eligible") is not False:
        violations.append(_issue("evidence_candidate_eligible", "pending Source must not be candidate eligible"))
    if source.get(TRUTH_KEY) is True:
        violations.append(_issue(TRUTH_KEY, "registered Source must not claim truth authority"))
    if not adapter_validation["passed"]:
        violations.extend(_issue("registered_source", item.get("message", "adapter validation failed")) for item in adapter_validation["violations"])
    return {"passed": not violations, "source": source, "violations": violations}


def check_no_downstream_objects(root: Path | str, source_id: str) -> dict[str, Any]:
    """Check that registration created no cache, extraction, or knowledge objects."""
    root_path = Path(root)
    locations = {
        "cache": root_path / "sources" / "web_cache",
        "extracted": root_path / "extracted",
        "evidence": root_path / "stores" / "evidence",
        "claim": root_path / "stores" / "claim",
        "bom": root_path / "stores" / "bom",
        "conflict": root_path / "stores" / "conflict",
        "unknown_gap": root_path / "stores" / "unknown_gap",
        "review": root_path / "stores" / "review",
    }
    matches: dict[str, list[str]] = {}
    for name, directory in locations.items():
        found = []
        if directory.is_dir():
            for path in sorted(item for item in directory.glob("*") if item.is_file()):
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    content = ""
                if source_id in path.name or source_id in content:
                    found.append(path.relative_to(root_path).as_posix())
        matches[name] = found
    issues = [_issue(f"{name}_creation", "registration must not create downstream objects", paths=paths) for name, paths in matches.items() if paths]
    return {
        "passed": not issues,
        "counts": {name: len(paths) for name, paths in matches.items()},
        "matches": matches,
        "blocking_issues": issues,
    }


def write_source_registration_demo_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated registration reports and append one report Audit Event."""
    root_path = Path(root)
    views = root_path / "views"
    views.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "search_source_registration_report",
                "audited_object_type": "Search Source Registration Report",
                "event": "search_source_registration_demo_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "source_created": report_data["source_created"],
                    "source_id": report_data["source_id"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "search_source_registration_cli",
                "reason": "The explicit operator-guided Source registration boundary was reported.",
                "ordering_information": ordering,
                "component": "search_source_registration_cli",
            },
        )
    except AuditRecorderError as error:
        raise SearchSourceRegistrationCLIError(str(error)) from error
    return report_data


def _registration_report(
    root: Path | str,
    plan: Mapping[str, Any],
    status: str,
    source: Mapping[str, Any] | None,
    blocking_issues: list[dict[str, Any]],
) -> dict[str, Any]:
    source_data = dict(source or {})
    source_id = str(plan.get("proposed_source_id", ""))
    downstream = check_no_downstream_objects(root, source_id) if source_id else {"counts": {}}
    counts = downstream.get("counts", {})
    return {
        "status": status,
        "passed": status == "passed" and not blocking_issues,
        "mode": "register_source",
        "packet_id": plan.get("packet_id", ""),
        "candidate_id": plan.get("candidate_id", ""),
        "source_id": source_id,
        "candidate_found": bool(plan.get("candidate_id")),
        "explicit_confirmation_received": status != "blocked",
        "registration_plan_valid": validate_source_registration_plan(root, plan)["passed"] if status == "blocked" else not any(issue.get("rule") == "candidate" for issue in blocking_issues),
        "source_created": bool(source_data),
        "source_status": source_data.get("status", "not_created"),
        "cache_status": source_data.get("cache_status", "not_cached"),
        "qualification_status": source_data.get("qualification_status", "pending"),
        "extraction_status": source_data.get("extraction_status", "not_extracted"),
        "evidence_eligible": source_data.get("evidence_eligible", False),
        "rank_is_not_authority": plan.get("rank_is_not_authority") is True,
        "fetch_performed": False,
        "evidence_created_count": counts.get("evidence", 0),
        "claim_created_count": counts.get("claim", 0),
        "bom_created_count": counts.get("bom", 0),
        "warnings": list(plan.get("warnings", [])),
        "blocking_issues": blocking_issues,
        "limitations": _limitations(),
        "next_manual_steps": list(plan.get("next_manual_steps", [])),
        "next_recommended_step": "Run an explicit mock-file cache command only after reviewing the pending Source.",
    }


def _next_manual_steps(source_id: str) -> list[dict[str, Any]]:
    return [
        {"step": "verify_source", "command": f"python -m scripts.search_source_registration_cli verify-source --root . --source-id {source_id}", "executed": False},
        {"step": "mock_cache", "command": f"python -m scripts.web_fetch_adapter mock-fetch --root . --source-id {source_id} --mock-input-file <local-file> --artifact-id <artifact-id>", "executed": False},
        {"step": "qualify_source", "command": f"python -m scripts.web_source_qualification qualify-source --root . --source-id {source_id}", "executed": False},
    ]


def _limitations() -> list[str]:
    return [
        "Registration creates pending web Source metadata and a local metadata stub only.",
        "Search rank is not authority and no candidate is selected automatically.",
        "The Source remains uncached, unqualified, unextracted, and not Evidence eligible.",
        "Live search and live fetch remain disabled; downstream stages require separate commands.",
    ]


def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]:
    return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    if isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_claims_truth(item) for item in value)
    return False


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Search Source Registration Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "do_not_edit_as_truth: true",
        "",
    ]
    for field in (
        "status", "passed", "mode", "packet_id", "candidate_id", "source_id", "candidate_found",
        "explicit_confirmation_received", "registration_plan_valid", "source_created", "source_status",
        "cache_status", "qualification_status", "extraction_status", "evidence_eligible",
        "rank_is_not_authority", "fetch_performed", "evidence_created_count", "claim_created_count", "bom_created_count",
    ):
        lines.append(f"- {field}: {str(report.get(field, '')).lower() if isinstance(report.get(field), bool) else report.get(field, '')}")
    lines.extend(["", "## Blocking Issues"])
    lines.extend(f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", []))
    if not report.get("blocking_issues"):
        lines.append("- None.")
    lines.extend(["", "## Limitations"])
    lines.extend(f"- {item}" for item in report.get("limitations", []))
    return "\n".join(lines).rstrip() + "\n"


def _issue(rule: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"rule": rule, "message": message, "blocking": True, **extra}


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_object_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise SearchSourceRegistrationCLIError(f"{field} must be a safe local object id")


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_search_source_registration_demo_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit operator-guided Web Source Candidate registration.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "list-candidates"):
        child = subparsers.add_parser(command)
        child.add_argument("--root", default=".")
        child.add_argument("--packet-id", required=True)
    plan_parser = subparsers.add_parser("plan-registration")
    register_parser = subparsers.add_parser("register-source")
    for child in (plan_parser, register_parser):
        child.add_argument("--root", default=".")
        child.add_argument("--packet-id", required=True)
        child.add_argument("--candidate-id", required=True)
        child.add_argument("--source-id", required=True)
    register_parser.add_argument("--confirm-registration", action="store_true")
    verify_parser = subparsers.add_parser("verify-source")
    verify_parser.add_argument("--root", default=".")
    verify_parser.add_argument("--source-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            result: Any = collect_registration_status(args.root, args.packet_id)
        elif args.command == "list-candidates":
            result = {"status": "passed", "passed": True, "packet_id": args.packet_id, "rank_is_not_authority": True, "candidates": list_selectable_candidates(args.root, args.packet_id)}
        elif args.command == "plan-registration":
            result = build_source_registration_plan(args.root, args.packet_id, args.candidate_id, args.source_id)
        elif args.command == "register-source":
            plan = build_source_registration_plan(args.root, args.packet_id, args.candidate_id, args.source_id)
            result = register_selected_candidate(args.root, plan, confirm_registration=args.confirm_registration)
        else:
            boundary = verify_registered_source_boundary(args.root, args.source_id)
            downstream = check_no_downstream_objects(args.root, args.source_id)
            result = {"status": "passed" if boundary["passed"] and downstream["passed"] else "failed", "passed": boundary["passed"] and downstream["passed"], "source_id": args.source_id, "source_boundary": boundary, "downstream_boundary": downstream}
    except SearchSourceRegistrationCLIError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
