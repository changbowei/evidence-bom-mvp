"""Operator-facing local walkthrough for candidate-only mock search intake."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.live_search_adapter import LiveSearchAdapterError, get_live_search_adapter_config
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_fetch_adapter import WebFetchAdapterError, get_fetch_adapter_config
from scripts.web_search_result_adapter import (
    FIXTURE_PAYLOAD,
    PROVIDER,
    WebSearchResultAdapterError,
    build_search_result_candidates,
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
)
from scripts.web_source_candidate_intake import (
    INTAKE_STATUS,
    LIFECYCLE_OBJECT_TYPE,
    LIFECYCLE_STORE,
    WEB_CANDIDATE_OBJECT_TYPE,
    WEB_CANDIDATE_TYPE,
    validate_web_source_candidate_packet,
)


DEFAULT_PACKET_ID = "web_source_candidate_packet_mock_search_001"
REPORT_JSON = "search_workflow_demo_report.json"
REPORT_MD = "search_workflow_demo_report.md"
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
DOWNSTREAM_STORES = ("source", "evidence", "claim", "bom")


class SearchWorkflowCLIError(ValueError):
    """Raised when the local search workflow demo violates candidate boundaries."""


def collect_search_workflow_status(root: Path | str) -> dict[str, Any]:
    """Collect a read-only status summary for the local search workflow."""
    root_path = Path(root)
    blocking_issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        live_config = get_live_search_adapter_config(root_path)
    except LiveSearchAdapterError as error:
        live_config = {}
        blocking_issues.append(_issue("live_search_config", str(error), "config"))
    try:
        fetch_config = get_fetch_adapter_config(root_path)
    except WebFetchAdapterError as error:
        fetch_config = {}
        blocking_issues.append(_issue("web_fetch_config", str(error), "config"))

    fixture = validate_mock_search_fixture(root_path, FIXTURE_PAYLOAD)
    if not fixture["passed"]:
        blocking_issues.extend(dict(item) for item in fixture["blocking_issues"])
    packet = collect_candidate_packet_summary(root_path, DEFAULT_PACKET_ID)
    if not packet["packet_exists"]:
        warnings.append(_warning("candidate_packet_missing", "Default candidate packet is not present; run demo with --create-packet to create a candidate-only packet."))
    elif not packet["passed"]:
        blocking_issues.extend(dict(item) for item in packet["blocking_issues"])
    downstream = check_no_downstream_objects(root_path)
    blocking_issues.extend(dict(item) for item in downstream["blocking_issues"])

    live_enabled = live_config.get("live_search_enabled") is True
    network_allowed = live_config.get("network_access_allowed") is True
    live_fetch_enabled = fetch_config.get("live_fetch_enabled") is True
    if live_enabled:
        blocking_issues.append(_issue("live_search_enabled", "live search must remain disabled", "config"))
    if network_allowed:
        blocking_issues.append(_issue("network_access_allowed", "network access must remain disabled", "config"))
    if live_fetch_enabled:
        blocking_issues.append(_issue("live_fetch_enabled", "live fetch must remain disabled", "config"))

    passed = not blocking_issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "mode": "status",
        "fixture_path": FIXTURE_PAYLOAD,
        "mock_search_fixture_available": fixture["fixture_exists"],
        "packet_id": DEFAULT_PACKET_ID,
        "packet_exists": packet["packet_exists"],
        "packet_created": False,
        "candidate_count": packet["candidate_count"] if packet["packet_exists"] else fixture["candidate_count"],
        "live_search_enabled": live_enabled,
        "network_access_allowed": network_allowed,
        "live_fetch_enabled": live_fetch_enabled,
        "source_object_created_count": downstream["counts"]["source"],
        "evidence_created_count": downstream["counts"]["evidence"],
        "claim_created_count": downstream["counts"]["claim"],
        "bom_created_count": downstream["counts"]["bom"],
        "candidate_only_boundary_passed": packet["passed"] if packet["packet_exists"] else fixture["passed"],
        "web_search_mock_release_status": _report_status(root_path / "views" / "web_search_mock_release_report.json"),
        "web_v0_2_release_status": _report_status(root_path / "views" / "web_v0_2_release_report.json"),
        "next_commands": build_next_step_commands(root_path, DEFAULT_PACKET_ID),
        "warnings": warnings,
        "blocking_issues": blocking_issues,
        "limitations": _limitations(),
        "next_recommended_step": "Run the local demo or continue manually with explicit Source registration.",
    }


def validate_mock_search_fixture(root: Path | str, input_file: Path | str) -> dict[str, Any]:
    """Validate local mock search JSON and its Search Result Candidates."""
    root_path = Path(root)
    fixture_path = _resolve_input_path(root_path, input_file)
    issues: list[dict[str, Any]] = []
    candidate_count = 0
    payload: dict[str, Any] = {}
    candidates: list[dict[str, Any]] = []
    try:
        payload = load_mock_search_results(root_path, input_file)
        candidates = build_search_result_candidates(root_path, payload)
        candidate_count = len(candidates)
    except WebSearchResultAdapterError as error:
        issues.append(_issue("mock_search_fixture", str(error), str(input_file)))
    if payload.get(TRUTH_KEY) is True or _contains_boundary_term(payload):
        issues.append(_issue("fixture_boundary", "mock search fixture contains a disallowed boundary marker", str(input_file)))
    passed = not issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_exists": fixture_path.is_file(),
        "fixture_path": str(input_file),
        "candidate_count": candidate_count,
        "payload": payload,
        "search_result_candidates": candidates,
        "blocking_issues": issues,
        "warnings": [],
    }


def create_or_validate_candidate_packet(
    root: Path | str,
    input_file: Path | str,
    packet_id: str,
    *,
    create_packet: bool = False,
) -> dict[str, Any]:
    """Validate an existing packet or explicitly create one through mock intake."""
    root_path = Path(root)
    _validate_object_id(packet_id, "packet_id")
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    packet_created = False
    if not packet_path.is_file() and create_packet:
        try:
            payload = load_mock_search_results(root_path, input_file)
            convert_search_results_to_web_source_candidate_packet(root_path, payload, packet_id=packet_id)
            packet_created = True
        except WebSearchResultAdapterError as error:
            raise SearchWorkflowCLIError(str(error)) from error
    summary = collect_candidate_packet_summary(root_path, packet_id)
    summary["packet_created"] = packet_created
    return summary


def collect_candidate_packet_summary(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Read and validate a candidate-only Web Source Candidate packet."""
    root_path = Path(root)
    _validate_object_id(packet_id, "packet_id")
    path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    if not path.is_file():
        return {
            "status": "failed",
            "passed": False,
            "packet_exists": False,
            "packet_id": packet_id,
            "packet_created": False,
            "candidate_count": 0,
            "candidate_only_boundary_passed": False,
            "packet": {},
            "blocking_issues": [_issue("candidate_packet_missing", "candidate packet does not exist", path.as_posix())],
            "warnings": [],
        }
    try:
        packet = read_object(root_path, LIFECYCLE_STORE, packet_id)
    except (ObjectStoreError, OSError, json.JSONDecodeError) as error:
        return {
            "status": "failed",
            "passed": False,
            "packet_exists": True,
            "packet_id": packet_id,
            "packet_created": False,
            "candidate_count": 0,
            "candidate_only_boundary_passed": False,
            "packet": {},
            "blocking_issues": [_issue("candidate_packet_read", str(error), path.as_posix())],
            "warnings": [],
        }

    validation = validate_web_source_candidate_packet(packet)
    candidates = packet.get("candidates") if isinstance(packet.get("candidates"), list) else []
    issues: list[dict[str, Any]] = []
    if not validation["passed"]:
        issues.extend(_issue("candidate_packet_validation", item.get("message", "candidate packet validation failed"), path.as_posix()) for item in validation["violations"])
    expected = (
        (packet.get("object_type") == LIFECYCLE_OBJECT_TYPE, "packet_object_type"),
        (packet.get("candidate_type") == WEB_CANDIDATE_TYPE, "packet_candidate_type"),
        (packet.get("provider") == PROVIDER, "packet_provider"),
        (packet.get("status") == INTAKE_STATUS, "packet_status"),
        (packet.get(TRUTH_KEY) is not True, "packet_truth_boundary"),
        (not _contains_boundary_term(packet), "packet_policy_boundary"),
    )
    for condition, rule in expected:
        if not condition:
            issues.append(_issue(rule, "candidate packet boundary check failed", path.as_posix()))
    for index, candidate in enumerate(candidates, start=1):
        candidate_ok = (
            candidate.get("candidate_object_type") == WEB_CANDIDATE_OBJECT_TYPE
            and candidate.get("candidate_status") == "candidate"
            and candidate.get("qualification_required") is True
            and candidate.get("cache_required") is True
            and candidate.get("audit_required") is True
            and candidate.get("evidence_status") == "not_evidence"
            and candidate.get("source_status") == "not_source"
            and candidate.get(TRUTH_KEY) is not True
            and not _contains_boundary_term(candidate)
        )
        if not candidate_ok:
            issues.append(_issue(f"candidate_boundary:{index}", "Web Source Candidate is not candidate-only", path.as_posix()))
    passed = not issues and bool(candidates)
    if not candidates:
        issues.append(_issue("candidate_count", "candidate packet must contain candidates", path.as_posix()))
        passed = False
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "packet_exists": True,
        "packet_id": packet_id,
        "packet_created": False,
        "candidate_count": len(candidates),
        "candidate_only_boundary_passed": passed,
        "packet": packet,
        "blocking_issues": issues,
        "warnings": [],
    }


def check_no_downstream_objects(root: Path | str, fixture_token: str = "mock_search") -> dict[str, Any]:
    """Verify the mock-search token appears in no downstream knowledge store."""
    root_path = Path(root)
    token = fixture_token.lower()
    counts: dict[str, int] = {}
    issues: list[dict[str, Any]] = []
    matches: dict[str, list[str]] = {}
    for store in DOWNSTREAM_STORES:
        store_dir = root_path / "stores" / store
        store_matches: list[str] = []
        if store_dir.exists():
            for path in sorted(store_dir.glob("*.json")):
                text = _read_text(path).lower()
                if token in path.name.lower() or token in text:
                    store_matches.append(path.relative_to(root_path).as_posix())
        matches[store] = store_matches
        counts[store] = len(store_matches)
        if store_matches:
            issues.append(_issue(f"downstream_{store}", f"mock search workflow must not create {store} objects", store_matches[0]))
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "counts": counts,
        "matches": matches,
        "blocking_issues": issues,
        "warnings": [],
    }


def build_next_step_commands(root: Path | str, packet_id: str) -> list[dict[str, Any]]:
    """Return informational commands without executing downstream workflow stages."""
    _validate_object_id(packet_id, "packet_id")
    return [
        {
            "step": "validate_web_source_candidates",
            "command": "python -m scripts.web_source_candidate_intake validate-candidates --root .",
            "executed": False,
        },
        {
            "step": "list_candidate_packets",
            "command": "python -m scripts.web_search_result_adapter list-candidate-packets --root .",
            "executed": False,
        },
        {
            "step": "register_source_explicitly",
            "command": f"python -m scripts.web_source_registry_adapter register-source --root . --packet-id {packet_id} --candidate-id <candidate_id> --source-id <source_id>",
            "executed": False,
        },
        {
            "step": "capture_local_cache_explicitly",
            "command": "python -m scripts.web_fetch_adapter mock-fetch --root . --source-id <source_id> --mock-input-file <local_saved_page> --artifact-id <artifact_id>",
            "executed": False,
        },
        {
            "step": "qualify_source_separately",
            "command": "python -m scripts.web_source_qualification qualify-source --root . --source-id <source_id> --rationale <reviewed_rationale>",
            "executed": False,
        },
        {
            "step": "preserve_candidate_boundary",
            "command": "Informational: never treat search snippets or URLs as Evidence.",
            "executed": False,
        },
    ]


def run_search_workflow_demo(
    root: Path | str,
    input_file: Path | str | None = None,
    packet_id: str | None = None,
    create_packet: bool = False,
) -> dict[str, Any]:
    """Run the local candidate-only walkthrough and write its generated report."""
    root_path = Path(root)
    resolved_input = input_file or FIXTURE_PAYLOAD
    resolved_packet = packet_id or DEFAULT_PACKET_ID
    fixture = validate_mock_search_fixture(root_path, resolved_input)
    before = {store: _snapshot_store(root_path, store) for store in DOWNSTREAM_STORES}
    try:
        packet = create_or_validate_candidate_packet(
            root_path,
            resolved_input,
            resolved_packet,
            create_packet=create_packet,
        )
    except SearchWorkflowCLIError as error:
        packet = {
            "passed": False,
            "packet_exists": False,
            "packet_created": False,
            "candidate_count": 0,
            "blocking_issues": [_issue("candidate_packet", str(error), f"stores/lifecycle/{resolved_packet}.json")],
        }
    downstream = check_no_downstream_objects(root_path)
    after = {store: _snapshot_store(root_path, store) for store in DOWNSTREAM_STORES}
    store_unchanged = before == after

    status = collect_search_workflow_status(root_path)
    blocking_issues: list[dict[str, Any]] = []
    blocking_issues.extend(dict(item) for item in fixture["blocking_issues"])
    blocking_issues.extend(dict(item) for item in packet.get("blocking_issues", []))
    blocking_issues.extend(dict(item) for item in downstream["blocking_issues"])
    if not store_unchanged:
        blocking_issues.append(_issue("downstream_store_mutation", "demo changed a downstream knowledge store", "stores"))
    for field in ("live_search_enabled", "network_access_allowed", "live_fetch_enabled"):
        if status.get(field) is not False:
            blocking_issues.append(_issue(field, f"{field} must remain false", "config"))

    candidate_boundary = bool(packet.get("passed")) and store_unchanged and downstream["passed"]
    passed = not blocking_issues and fixture["passed"] and candidate_boundary
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "mode": "create_packet" if create_packet else "demo",
        "fixture_path": str(resolved_input),
        "packet_id": resolved_packet,
        "packet_exists": bool(packet.get("packet_exists")),
        "packet_created": bool(packet.get("packet_created")),
        "candidate_count": int(packet.get("candidate_count", 0)),
        "live_search_enabled": status["live_search_enabled"],
        "network_access_allowed": status["network_access_allowed"],
        "live_fetch_enabled": status["live_fetch_enabled"],
        "source_object_created_count": downstream["counts"]["source"],
        "evidence_created_count": downstream["counts"]["evidence"],
        "claim_created_count": downstream["counts"]["claim"],
        "bom_created_count": downstream["counts"]["bom"],
        "candidate_only_boundary_passed": candidate_boundary,
        "next_commands": build_next_step_commands(root_path, resolved_packet),
        "warnings": fixture["warnings"] + packet.get("warnings", []) + downstream["warnings"],
        "blocking_issues": blocking_issues,
        "limitations": _limitations(),
        "next_recommended_step": "Choose an informational next command and run it explicitly after operator review.",
    }
    return write_search_workflow_demo_report(root_path, report)


def write_search_workflow_demo_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write demo reports and append one report-generation Audit Event."""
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
                "audited_object": "search_workflow_demo_report",
                "audited_object_type": "Search Workflow Demo Report",
                "event": "search_workflow_demo_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "mode": report_data["mode"],
                    "packet_id": report_data["packet_id"],
                    "packet_created": report_data["packet_created"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "search_workflow_cli",
                "reason": "The operator-facing local candidate-only search workflow demo was run.",
                "ordering_information": ordering,
                "component": "search_workflow_cli",
            },
        )
    except AuditRecorderError as error:
        raise SearchWorkflowCLIError(str(error)) from error
    return report_data


def _limitations() -> list[str]:
    return [
        "The workflow accepts local mock search result JSON only.",
        "Live search, network access, and live URL fetch remain disabled.",
        "Search results, snippets, and URLs are not Evidence.",
        "Source registration and every downstream stage require separate explicit commands.",
    ]


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Search Workflow Demo Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: local candidate-only search workflow demo",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- mode: {report['mode']}",
        f"- fixture_path: {report['fixture_path']}",
        f"- packet_id: {report['packet_id']}",
        f"- packet_exists: {str(report['packet_exists']).lower()}",
        f"- packet_created: {str(report['packet_created']).lower()}",
        f"- candidate_count: {report['candidate_count']}",
        f"- live_search_enabled: {str(report['live_search_enabled']).lower()}",
        f"- network_access_allowed: {str(report['network_access_allowed']).lower()}",
        f"- live_fetch_enabled: {str(report['live_fetch_enabled']).lower()}",
        f"- candidate_only_boundary_passed: {str(report['candidate_only_boundary_passed']).lower()}",
        f"- source_object_created_count: {report['source_object_created_count']}",
        f"- evidence_created_count: {report['evidence_created_count']}",
        f"- claim_created_count: {report['claim_created_count']}",
        f"- bom_created_count: {report['bom_created_count']}",
        "",
        "## Informational Next Commands",
    ]
    for item in report["next_commands"]:
        lines.append(f"- {item['step']}: `{item['command']}` (executed: false)")
    lines.extend(["", "## Blocking Issues"])
    if report["blocking_issues"]:
        lines.extend(f"- {item['rule']}: {item['message']} ({item.get('path', '')})" for item in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.extend(["", "## Limitations"])
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _report_status(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "not_available"
    return str(data.get("status", "unknown")) if isinstance(data, Mapping) else "unknown"


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(
            any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    if isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _snapshot_store(root: Path, store: str) -> dict[str, str]:
    store_dir = root / "stores" / store
    if not store_dir.exists():
        return {}
    return {path.name: _read_text(path) for path in sorted(store_dir.glob("*.json"))}


def _resolve_input_path(root: Path, input_file: Path | str) -> Path:
    path = Path(input_file)
    return path if path.is_absolute() else root / path


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _validate_object_id(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise SearchWorkflowCLIError(f"{field} must be a safe non-empty local object id")


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": path, "blocking": True}


def _warning(rule: str, message: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "blocking": False}


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_search_workflow_demo_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local candidate-only search workflow walkthrough.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    status_parser = subparsers.add_parser("status", help="Inspect workflow status without mutating stores.")
    status_parser.add_argument("--root", default=".")

    demo_parser = subparsers.add_parser("demo", help="Validate or explicitly create a candidate-only packet.")
    demo_parser.add_argument("--root", default=".")
    demo_parser.add_argument("--input-file", default=FIXTURE_PAYLOAD)
    demo_parser.add_argument("--packet-id", default=DEFAULT_PACKET_ID)
    demo_parser.add_argument("--create-packet", action="store_true")

    next_parser = subparsers.add_parser("next-commands", help="Print informational next commands only.")
    next_parser.add_argument("--root", default=".")
    next_parser.add_argument("--packet-id", default=DEFAULT_PACKET_ID)

    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            result: Any = collect_search_workflow_status(args.root)
        elif args.command == "next-commands":
            result = {
                "status": "passed",
                "passed": True,
                "packet_id": args.packet_id,
                "commands_executed": False,
                "next_commands": build_next_step_commands(args.root, args.packet_id),
            }
        else:
            result = run_search_workflow_demo(
                args.root,
                input_file=args.input_file,
                packet_id=args.packet_id,
                create_packet=args.create_packet,
            )
    except SearchWorkflowCLIError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
