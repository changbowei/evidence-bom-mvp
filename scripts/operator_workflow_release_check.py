"""Release gate for the deterministic operator mock-search workflow."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event, list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import get_live_search_adapter_config, run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_operator_search_to_bom_demo import run_demo_in_isolated_workspace
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import get_fetch_adapter_config, run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


RELEASE_CANDIDATE = "operator-web-research-v0.3"
READY_RECOMMENDATION = "ready_to_tag_operator_web_research_v0.3"
NOT_READY_RECOMMENDATION = "not_ready_to_tag_operator_web_research_v0.3"
STEP57_REPORT = "views/operator_search_to_bom_demo_report.json"
REPORT_JSON = "operator_workflow_release_report.json"
REPORT_MD = "operator_workflow_release_report.md"

EXPECTED_STAGES = {
    "mock_search", "source_registration", "cache", "source_qualification",
    "evidence_candidates", "claim_candidates", "review_packet", "review_decision",
    "candidate_conversion", "claim_qualification", "bom_integration", "generated_view",
}
EXPECTED_BLOCKED_ACTIONS = {
    "source_registration", "cache", "source_qualification", "evidence_candidate_extraction",
    "claim_candidate_generation", "review_packet", "review_decision", "candidate_conversion",
    "claim_qualification_decision", "claim_qualification_application",
    "bom_integration_decision", "bom_integration_application",
}
ROOT_SCAN_LOCATIONS = (
    "stores/source", "stores/evidence", "stores/claim", "stores/bom",
    "stores/review", "stores/lifecycle", "sources/web_cache", "extracted",
)
OPERATOR_DEMO_TOKENS = (
    "operator_demo", "operator_search_to_bom_demo", "search_operator_demo",
)
BOUNDARY_TERMS = (
    "selected" + "_process", "recommended" + "_process",
    "manufacturing" + "_feasibility", "process" + "_selection",
    "process" + "_recommendation", "reliability" + "_score",
    "Process" + "Claim", "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent",
)
RUNTIME_MARKERS = (
    "requests" + ".get", "urllib" + ".request" + ".urlopen", "ht" + "tpx",
    "aio" + "http", "selen" + "ium", "play" + "wright",
    "subprocess" + ".run" + "([\"cu" + "rl\"",
    "subprocess" + ".run" + "([\"w" + "get\"",
    "subprocess" + ".Popen" + "([\"cu" + "rl\"",
    "subprocess" + ".Popen" + "([\"w" + "get\"",
)
RUNTIME_SCRIPT_NAMES = (
    "search_workflow_cli.py", "search_source_registration_cli.py", "search_source_cache_cli.py",
    "search_source_qualification_cli.py", "search_evidence_candidate_cli.py",
    "search_claim_candidate_cli.py", "search_candidate_review_cli.py",
    "search_review_decision_cli.py", "search_candidate_conversion_cli.py",
    "search_claim_qualification_cli.py", "search_bom_integration_cli.py",
    "run_operator_search_to_bom_demo.py", "operator_workflow_release_check.py",
)


class OperatorWorkflowReleaseCheckError(ValueError):
    """Raised when the release report cannot be produced safely."""


def run_operator_workflow_release_check(root: Path | str) -> dict[str, Any]:
    """Run all release boundaries and write one release report."""
    root_path = Path(root).resolve()
    before = _snapshot_knowledge(root_path)
    step57 = check_step57_closure(root_path)
    confirmations = check_operator_confirmation_boundaries(root_path)
    cleanliness = check_root_store_cleanliness(root_path)
    traceability = check_traceability_boundary(root_path)
    bom_support = _check_bom_claim_support_boundary(root_path)
    material = check_material_boundary(root_path)
    process = check_process_boundary(root_path)
    live_search = check_live_search_disabled(root_path)
    live_fetch = check_live_fetch_disabled(root_path)
    network = check_network_disabled(root_path)
    fresh_closure = check_release_baseline(root_path)
    isolated_baselines = _run_isolated_baselines(root_path)
    existing = isolated_baselines["existing_release_baselines"]
    validation_audit = isolated_baselines["policy_validation_audit"]
    profiles = isolated_baselines["runtime_profiles"]
    after = _snapshot_knowledge(root_path)
    root_unchanged = before == after
    if not root_unchanged:
        cleanliness["blocking_issues"].append(_issue("root_store_mutation", "release check changed repository-root knowledge stores"))
        cleanliness["passed"] = False

    groups = (
        step57, confirmations, cleanliness, traceability, bom_support, material,
        process, live_search, live_fetch, network, fresh_closure, existing,
        validation_audit, profiles,
    )
    blocking = [dict(issue) for group in groups for issue in group.get("blocking_issues", [])]
    passed = not blocking
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "release_candidate": RELEASE_CANDIDATE,
        "release_recommendation": READY_RECOMMENDATION if passed else NOT_READY_RECOMMENDATION,
        "step57_closure_status": step57.get("step57_closure_status", "failed"),
        "isolated_operator_demo_passed": bool(step57.get("passed") and fresh_closure.get("passed")),
        "operator_confirmation_boundary_passed": bool(confirmations.get("passed")),
        "root_store_cleanliness_passed": bool(cleanliness.get("passed")),
        "traceability_boundary_passed": bool(traceability.get("passed")),
        "bom_claim_support_boundary_passed": bool(bom_support.get("passed")),
        "material_boundary_passed": bool(material.get("passed")),
        "process_boundary_passed": bool(process.get("passed")),
        "live_search_enabled": bool(live_search.get("live_search_enabled", True)),
        "live_fetch_enabled": bool(live_fetch.get("live_fetch_enabled", True)),
        "network_access_allowed": bool(live_search.get("network_access_allowed", True) or live_fetch.get("network_access_allowed", True)),
        "provider_clients_enabled": bool(live_search.get("provider_clients_enabled", True)),
        "direct_evidence_to_bom_violation_count": int(bom_support.get("direct_evidence_to_bom_violation_count", 0)),
        "process_boundary_violation_count": len(process.get("blocking_issues", [])),
        "root_demo_object_violation_count": int(cleanliness.get("violation_count", 0)),
        "policy_violation_count": int(validation_audit.get("policy_violation_count", 0)),
        "validation_violation_count": int(validation_audit.get("validation_violation_count", 0)),
        "audit_violation_count": int(validation_audit.get("audit_violation_count", 0)),
        "baseline_checks": existing.get("checks", {}),
        "runtime_profile_checks": profiles.get("checks", {}),
        "release_check_groups": {
            "step57": step57, "confirmations": confirmations, "cleanliness": cleanliness,
            "traceability": traceability, "bom_support": bom_support, "material": material,
            "process": process, "live_search": live_search, "live_fetch": live_fetch,
            "network": network, "fresh_closure": fresh_closure,
        },
        "warnings": [],
        "blocking_issues": blocking,
        "limitations": [
            "This release certifies deterministic local mock-search workflow behavior only.",
            "Live search, live URL fetch, external providers, and background research remain disabled.",
            "Generated views are projections and are not sources of truth.",
        ],
        "next_recommended_step": "Codex Step 58B - Real Live Search Enablement Risk Review",
    }
    return write_operator_workflow_release_report(root_path, report)


def check_step57_closure(root: Path | str) -> dict[str, Any]:
    """Validate the persisted Step 57 closure report contract."""
    path = Path(root) / STEP57_REPORT
    report = _read_json(path)
    checks: dict[str, bool] = {
        "report_exists": path.is_file(),
        "status_passed": report.get("status") == "passed" and report.get("passed") is True,
        "isolated_workspace": report.get("isolated_workspace_used") is True,
        "blocking_issues_empty": report.get("blocking_issues") == [],
        "all_stages_present": EXPECTED_STAGES.issubset(set(report.get("stage_results", {}))),
        "all_stages_passed": all(item.get("passed") is True for item in report.get("stage_results", {}).values()),
        "root_stores_unchanged": report.get("root_store_mutation_check", {}).get("passed") is True,
        "generated_view_passed": report.get("generated_view_checks", {}).get("passed") is True,
        "traceability_passed": report.get("traceability_checks", {}).get("passed") is True,
        "process_boundary_passed": report.get("process_boundary_preserved") is True and report.get("process_boundary_checks", {}).get("passed") is True,
        "no_direct_evidence_to_bom": report.get("direct_evidence_to_bom_violation_count") == 0,
        "runtime_disabled": report.get("live_search_performed") is False and report.get("live_fetch_performed") is False and report.get("network_access_performed") is False,
        "search_candidates": _at_least(report.get("search_result_candidate_count"), 2),
        "one_registered_source": report.get("registered_source_count") == 1,
        "one_cache_artifact": report.get("cache_artifact_count") == 1,
        "evidence_candidates": _at_least(report.get("evidence_candidate_count"), 2),
        "claim_candidates": _at_least(report.get("claim_candidate_count"), 2),
        "one_review_packet": report.get("review_packet_count") == 1,
        "one_review_decision": report.get("review_decision_count") == 1,
        "converted_evidence": _at_least(report.get("converted_evidence_count"), 2),
        "converted_claims": _at_least(report.get("converted_claim_count"), 2),
        "qualified_claims": _at_least(report.get("qualified_claim_count"), 2),
        "one_bom_item": report.get("created_bom_item_count") == 1,
        "material_abs": report.get("material_status") == "material_known" and report.get("material_name") == "ABS",
    }
    issues = _issues_from_checks(checks, STEP57_REPORT)
    return {**_group(checks, issues), "step57_closure_status": report.get("status", "missing"), "report": report}


def check_operator_confirmation_boundaries(root: Path | str) -> dict[str, Any]:
    """Verify every mutating operator stage was blocked without confirmation."""
    report = _read_json(Path(root) / STEP57_REPORT)
    blocked = report.get("blocked_action_checks", {}) if isinstance(report.get("blocked_action_checks"), Mapping) else {}
    checks: dict[str, bool] = {
        "all_blocked_actions_present": EXPECTED_BLOCKED_ACTIONS.issubset(set(blocked)),
        "all_unconfirmed_actions_blocked": all(
            blocked.get(name, {}).get("status") == "blocked" and
            blocked.get(name, {}).get("passed") is True and
            blocked.get(name, {}).get("mutation_count") == 0
            for name in EXPECTED_BLOCKED_ACTIONS
        ),
        "blocked_stage_count": report.get("operator_confirmation_checks", {}).get("blocked_stage_count", 0) >= len(EXPECTED_BLOCKED_ACTIONS),
        "no_one_shot_operator_path": _check_separate_operator_calls(Path(root)),
    }
    return _group(checks, _issues_from_checks(checks, STEP57_REPORT))


def check_release_baseline(root: Path | str) -> dict[str, Any]:
    """Execute a fresh Step 57 workflow without writing root knowledge state."""
    try:
        report = run_demo_in_isolated_workspace(root)
    except Exception as error:
        return _group({"fresh_isolated_demo": False}, [_issue("fresh_isolated_demo", str(error))])
    checks = {
        "fresh_isolated_demo": report.get("passed") is True,
        "fresh_demo_has_no_blockers": report.get("blocking_issues") == [],
        "fresh_demo_runtime_disabled": report.get("live_search_performed") is False and report.get("live_fetch_performed") is False and report.get("network_access_performed") is False,
        "fresh_demo_one_bom_item": report.get("created_bom_item_count") == 1,
        "fresh_demo_material_abs": report.get("material_status") == "material_known" and report.get("material_name") == "ABS",
    }
    return {**_group(checks, _issues_from_checks(checks, "isolated Step 57 demo")), "report": report}


def check_root_store_cleanliness(root: Path | str) -> dict[str, Any]:
    """Reject persistent Step 57 operator-demo objects in root stores."""
    root_path = Path(root); violations: list[str] = []
    for relative in ROOT_SCAN_LOCATIONS:
        directory = root_path / relative
        if not directory.exists(): continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file(): continue
            rel = path.relative_to(root_path).as_posix()
            name = path.name.lower()
            content = _read_text(path).lower() if path.suffix in {".json", ".txt", ".md"} else ""
            if any(token in name or token in content for token in OPERATOR_DEMO_TOKENS): violations.append(rel)
    checks = {"no_persistent_operator_demo_objects": not violations}
    return {**_group(checks, [_issue("root_demo_object", path) for path in violations]), "violation_count": len(violations), "affected_paths": violations}


def check_traceability_boundary(root: Path | str) -> dict[str, Any]:
    """Verify Step 57 reports complete object and candidate traceability."""
    report = _read_json(Path(root) / STEP57_REPORT)
    trace = report.get("traceability_checks", {})
    checks = {
        "traceability_group_passed": trace.get("passed") is True,
        "all_traceability_links_passed": bool(trace.get("checks")) and all(trace.get("checks", {}).values()),
        "source_evidence_claim_bom_separated": report.get("converted_claims_initially_unqualified") is True,
        "generated_view_not_truth": report.get("generated_view_checks", {}).get("passed") is True,
    }
    return _group(checks, _issues_from_checks(checks, STEP57_REPORT))


def _check_bom_claim_support_boundary(root: Path | str) -> dict[str, Any]:
    report = _read_json(Path(root) / STEP57_REPORT)
    direct_count = _integer(report.get("direct_evidence_to_bom_violation_count"), 1)
    candidate_count = _integer(report.get("evidence_candidate_to_bom_violation_count"), 0)
    supports = report.get("bom_supporting_claims")
    support_ids_valid = supports is None or (
        isinstance(supports, list) and bool(supports) and
        all(isinstance(value, str) and value.startswith("claim_") and "candidate" not in value for value in supports)
    )
    checks = {
        "no_direct_evidence_support": direct_count == 0,
        "no_evidence_candidate_support": candidate_count == 0,
        "supporting_claim_ids_only": support_ids_valid,
        "generated_view_is_projection": report.get("generated_view_checks", {}).get("passed") is True,
    }
    return {**_group(checks, _issues_from_checks(checks, STEP57_REPORT)), "direct_evidence_to_bom_violation_count": direct_count, "evidence_candidate_to_bom_violation_count": candidate_count}


def check_material_boundary(root: Path | str) -> dict[str, Any]:
    """Verify explicit ABS support without unsupported specificity."""
    report = _read_json(Path(root) / STEP57_REPORT)
    grade = report.get("material_grade", "unknown")
    composition = report.get("material_composition", "unknown")
    checks = {
        "material_known_abs": report.get("material_status") == "material_known" and report.get("material_name") == "ABS",
        "material_traceability": report.get("traceability_checks", {}).get("checks", {}).get("material_chain") is True,
        "material_claim_qualified": report.get("material_claim_qualified", True) is True,
        "formal_material_evidence": report.get("material_evidence_object_type", "Evidence") == "Evidence",
        "material_grade_unknown": _is_unknown(grade),
        "material_composition_unknown": _is_unknown(composition),
        "no_silent_conflict_suppression": _integer(report.get("material_conflict_suppression_violation_count"), 0) == 0,
        "no_unsupported_unknown_closure": _integer(report.get("unknown_closure_violation_count"), 0) == 0,
    }
    return _group(checks, _issues_from_checks(checks, STEP57_REPORT))


def check_process_boundary(root: Path | str) -> dict[str, Any]:
    """Verify source-explicit process wording remains outside BOM integration."""
    root_path = Path(root); report = _read_json(root_path / STEP57_REPORT); affected: list[str] = []
    for relative in ("stores/source", "stores/evidence", "stores/claim", "stores/bom"):
        for path in sorted((root_path / relative).glob("*.json")) if (root_path / relative).exists() else []:
            text = _read_text(path)
            if any(term in text for term in BOUNDARY_TERMS): affected.append(path.relative_to(root_path).as_posix())
    view_path = root_path / "views" / "evidence_bom_view.md"
    if view_path.is_file() and any(term in _read_text(view_path) for term in BOUNDARY_TERMS): affected.append(view_path.relative_to(root_path).as_posix())
    checks = {
        "step57_process_boundary": report.get("process_boundary_preserved") is True and report.get("process_boundary_checks", {}).get("passed") is True,
        "process_claim_not_bom_eligible": report.get("process_claim_bom_integration_eligible", False) is False,
        "process_claim_not_integrated": report.get("process_claim_bom_integration_performed", False) is False,
        "process_claim_excluded": report.get("process_claim_excluded", True) is True,
        "no_forbidden_process_fields": not affected,
    }
    return {**_group(checks, _issues_from_checks(checks, STEP57_REPORT)), "affected_paths": affected}


def check_live_search_disabled(root: Path | str) -> dict[str, Any]:
    """Validate the disabled search adapter configuration."""
    try: config = get_live_search_adapter_config(root)
    except Exception as error: return {**_group({"config_valid": False}, [_issue("live_search_config", str(error))]), "live_search_enabled": True, "network_access_allowed": True, "provider_clients_enabled": True}
    checks = {
        "live_search_disabled": config.get("live_search_enabled") is False,
        "network_disabled": config.get("network_access_allowed") is False,
        "provider_clients_disabled": config.get("provider_clients_enabled") is False,
        "live_mode_disabled": config.get("live_mode_allowed") is False,
        "default_mode_disabled": config.get("default_mode") == "disabled",
    }
    return {**_group(checks, _issues_from_checks(checks, "config/live_search_adapter_config.json")), **{key: config.get(key) for key in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled", "live_mode_allowed")}}


def check_live_fetch_disabled(root: Path | str) -> dict[str, Any]:
    """Validate the disabled fetch adapter configuration."""
    try: config = get_fetch_adapter_config(root)
    except Exception as error: return {**_group({"config_valid": False}, [_issue("live_fetch_config", str(error))]), "live_fetch_enabled": True, "network_access_allowed": True}
    checks = {
        "adapter_disabled": config.get("adapter_enabled") is False,
        "live_fetch_disabled": config.get("live_fetch_enabled") is False,
        "network_disabled": config.get("network_access_allowed") is False,
        "default_mode_disabled": config.get("default_mode") == "disabled",
        "mock_file_only": config.get("mock_fetch_enabled") is True and config.get("allowed_modes") == ["mock_file"],
    }
    return {**_group(checks, _issues_from_checks(checks, "config/web_fetch_adapter_config.json")), "live_fetch_enabled": config.get("live_fetch_enabled"), "network_access_allowed": config.get("network_access_allowed")}


def check_network_disabled(root: Path | str) -> dict[str, Any]:
    """Scan Step 50-58 scripts for executable network patterns."""
    root_path = Path(root); affected: list[dict[str, str]] = []
    for filename in RUNTIME_SCRIPT_NAMES:
        path = root_path / "scripts" / filename
        if not path.is_file(): continue
        text = _read_text(path)
        for marker in RUNTIME_MARKERS:
            if marker in text: affected.append({"path": path.relative_to(root_path).as_posix(), "marker": marker})
    checks = {"no_network_runtime_patterns": not affected}
    return {**_group(checks, [_issue("network_runtime", f"{item['marker']} in {item['path']}") for item in affected]), "affected_patterns": affected}


def check_existing_release_baselines(root: Path | str) -> dict[str, Any]:
    """Run prior release and adapter checks in a disposable copy."""
    return _run_isolated_baselines(Path(root))["existing_release_baselines"]


def check_policy_validation_audit(root: Path | str) -> dict[str, Any]:
    """Run policy, validation, and Audit Replay in a disposable copy."""
    return _run_isolated_baselines(Path(root))["policy_validation_audit"]


def write_operator_workflow_release_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write release reports and append exactly one release-check event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(root_path, {
            "object_type": "Audit Event", "object_id": audit_id, "status": "recorded",
            "audited_object": "operator_workflow_release_report",
            "audited_object_type": "Operator Workflow Release Report",
            "event": "operator_workflow_release_check_run",
            "prior_state": {"report": "not_written_in_this_run"},
            "resulting_state": {"status": data["status"], "release_candidate": data["release_candidate"], "release_recommendation": data["release_recommendation"], "blocking_issue_count": len(data["blocking_issues"])},
            "trigger": "operator_workflow_release_check",
            "reason": "Deterministic operator mock-search workflow release readiness was checked while live search and fetch remained disabled.",
            "ordering_information": ordering, "component": "operator_workflow_release_check",
        })
    except AuditRecorderError as error: raise OperatorWorkflowReleaseCheckError(str(error)) from error
    return data


def _run_isolated_baselines(root: Path) -> dict[str, Any]:
    with TemporaryDirectory(prefix="evidence_bom_operator_release_") as temp_dir:
        clone = Path(temp_dir) / "workspace"
        shutil.copytree(root, clone, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "*.pyc"))
        policy = scan_forbidden_patterns(clone); validation = run_validators(clone); audit = replay_audit(clone)
        live = run_live_search_adapter_check(clone); fetch = run_web_fetch_adapter_check(clone)
        search_closure = run_web_search_demo_closure(clone, include_baseline=False)
        mock_release = run_web_search_mock_release_check(clone, include_baseline=False)
        web_release = run_web_v0_2_release_check(clone, include_baseline=False)
        fast = run_fast_checks(clone); web = run_web_checks(clone); acceptance = run_acceptance_checks(clone)
        existing_checks = {
            "mock_search_release": mock_release.get("passed") is True and mock_release.get("release_recommendation") == "ready_to_tag_web_search_mock_v0.2.1",
            "search_demo_closure": search_closure.get("passed") is True,
            "live_search_adapter": live.get("passed") is True,
            "web_fetch_adapter": fetch.get("passed") is True,
            "web_v0_2_release": web_release.get("passed") is True and web_release.get("release_recommendation") == "ready_to_tag_web_assisted_v0.2",
        }
        policy_checks = {"policy_validator": policy.get("passed") is True, "validation_runner": validation.get("passed") is True, "audit_replay": audit.get("passed") is True}
        profile_checks = {"fast": fast.get("passed") is True, "web": web.get("passed") is True, "acceptance": acceptance.get("passed") is True}
        return {
            "existing_release_baselines": _group(existing_checks, _issues_from_checks(existing_checks, "isolated release baseline")),
            "policy_validation_audit": {
                **_group(policy_checks, _issues_from_checks(policy_checks, "isolated validation baseline")),
                "policy_violation_count": len(policy.get("violations", [])),
                "validation_violation_count": sum(len(item.get("violations", [])) for item in validation.get("rule_reports", [])),
                "audit_violation_count": len(audit.get("violations", [])),
            },
            "runtime_profiles": _group(profile_checks, _issues_from_checks(profile_checks, "isolated runtime profiles")),
        }


def _check_separate_operator_calls(root: Path) -> bool:
    path = root / "scripts" / "run_operator_search_to_bom_demo.py"
    text = _read_text(path)
    if not path.is_file() or "TemporaryDirectory" not in text: return False
    markers = (
        "register_selected_candidate", "execute_confirmed_mock_cache", "apply_confirmed_qualification",
        "execute_confirmed_evidence_candidate_extraction", "execute_confirmed_claim_candidate_generation",
        "execute_confirmed_review_packet_creation", "write_confirmed_review_decision",
        "execute_confirmed_conversion", "write_confirmed_claim_qualification_decision",
        "execute_confirmed_claim_qualification", "write_confirmed_bom_integration_decision",
        "execute_confirmed_bom_integration",
    )
    return all(marker in text for marker in markers) and "_blocked_without_mutation" in text


def _snapshot_knowledge(root: Path) -> dict[str, dict[str, str]]:
    return {relative: _snapshot_tree(root / relative) for relative in ROOT_SCAN_LOCATIONS}


def _snapshot_tree(path: Path) -> dict[str, str]:
    if not path.exists(): return {}
    return {item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest() for item in sorted(path.rglob("*")) if item.is_file()}


def _group(checks: Mapping[str, bool], issues: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"status": "passed" if not issues else "failed", "passed": not issues, "checks": dict(checks), "blocking_issues": [dict(item) for item in issues]}


def _issues_from_checks(checks: Mapping[str, bool], path: str) -> list[dict[str, Any]]:
    return [_issue(name, f"release boundary failed at {path}") for name, passed in checks.items() if not passed]


def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file(): return {}
    try: data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError): return {}
    return data if isinstance(data, dict) else {}
def _read_text(path: Path) -> str:
    try: return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError): return ""
def _at_least(value: Any, minimum: int) -> bool: return isinstance(value, int) and not isinstance(value, bool) and value >= minimum
def _integer(value: Any, default: int) -> int: return value if isinstance(value, int) and not isinstance(value, bool) else default
def _is_unknown(value: Any) -> bool: return value == "unknown" or (isinstance(value, Mapping) and value.get("status") == "unknown")


def _next_audit_id(root: Path) -> tuple[str, int]:
    events = list_audit_events(root); ordering = max((int(item["ordering_information"]) for item in events if isinstance(item.get("ordering_information"), int)), default=0) + 1
    base = "audit_operator_workflow_release_check_run"; suffix = sum(1 for item in events if str(item.get("object_id", "")).startswith(base)) + 1
    return f"{base}_{suffix:06d}", ordering


def _markdown(report: Mapping[str, Any]) -> str:
    fields = (
        "release_candidate", "release_recommendation", "isolated_operator_demo_passed",
        "operator_confirmation_boundary_passed", "root_store_cleanliness_passed",
        "traceability_boundary_passed", "bom_claim_support_boundary_passed",
        "material_boundary_passed", "process_boundary_passed", "live_search_enabled",
        "live_fetch_enabled", "network_access_allowed", "provider_clients_enabled",
    )
    lines = ["# Operator Workflow Release Report", "", f"- status: `{report.get('status')}`"]
    lines.extend(f"- {field}: `{str(report.get(field)).lower() if isinstance(report.get(field), bool) else report.get(field)}`" for field in fields)
    lines.extend(["", "## Scope", "", "This gate certifies the deterministic local mock-search operator workflow only.", "Live search, live fetch, external providers, and one-shot research-to-BOM behavior remain outside release scope.", ""])
    if report.get("blocking_issues"):
        lines.extend(["## Blocking Issues", ""] + [f"- `{item.get('rule')}`: {item.get('message')}" for item in report["blocking_issues"]] + [""])
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check operator-web-research-v0.3 release readiness.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try: report = run_operator_workflow_release_check(args.root)
    except (OperatorWorkflowReleaseCheckError, OSError, ValueError) as error:
        print(json.dumps({"status": "failed", "passed": False, "release_candidate": RELEASE_CANDIDATE, "release_recommendation": NOT_READY_RECOMMENDATION, "blocking_issues": [_issue("release_check", str(error))]}, indent=2)); return 1
    print(json.dumps(report, indent=2, sort_keys=True)); return 0 if report["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
