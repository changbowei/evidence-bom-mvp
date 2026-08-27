"""Readiness gate for a future explicitly opted-in search provider."""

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
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.live_search_credentials import audit_safe_credential_metadata, detect_accidental_secret_logging, redact_secret
from scripts.live_search_provider_adapter import build_provider_execution_plan, execute_provider_search, get_provider_adapter_status, run_provider_adapter_contract_check
from scripts.live_search_provider_contract import build_search_request, validate_candidate_only_output
from scripts.live_search_provider_contract_demo import run_live_search_provider_contract_demo
from scripts.live_search_runtime_config import get_live_search_runtime_config
from scripts.live_search_url_policy import validate_search_result_url
from scripts.operator_workflow_release_check import run_operator_workflow_release_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPORT_JSON = "live_search_readiness_report.json"
REPORT_MD = "live_search_readiness_report.md"
READINESS_STAGE = "real_live_search_provider_preintegration"
NEXT_RECOMMENDATION = "ready_for_opt_in_real_provider_integration"
REQUIRED_DOCS = (
    "docs/live_search_enablement_risk_review.md", "docs/live_search_runtime_configuration.md",
    "docs/live_search_credentials_policy.md", "docs/live_search_runtime_safety.md",
    "docs/search_result_untrusted_content_policy.md", "docs/live_search_provider_contract.md",
    "docs/live_search_readiness_check.md",
)
KNOWLEDGE_PATHS = ("stores/source", "stores/evidence", "stores/claim", "stores/bom")


class LiveSearchReadinessCheckError(ValueError):
    """Raised when the readiness report cannot be written safely."""


def run_live_search_readiness_check(root: Path | str, *, include_baselines: bool = True) -> dict[str, Any]:
    root_path = Path(root).resolve(); before = _snapshot(root_path)
    docs = _check_required_docs(root_path)
    risk = _check_risk_review(root_path)
    config = _check_config(root_path)
    try: adapter = run_provider_adapter_contract_check(root_path)
    except Exception as error: adapter = {"status": "failed", "passed": False, "provider_execution_allowed": True, "source_created_count": 0, "evidence_created_count": 0, "claim_created_count": 0, "bom_created_count": 0, "blocking_issues": [_issue("provider_adapter", str(error))]}
    demo = run_live_search_provider_contract_demo(root_path)
    url_policy = _check_url_policy()
    credentials = _check_credentials(root_path)
    failure = _check_failure_atomicity(root_path)
    untrusted = _check_untrusted_content(root_path)
    candidate = _check_candidate_boundary(demo)
    request = build_search_request("web demo device housing material", "web demo device", live_search_requested=True)
    try:
        plan = build_provider_execution_plan(root_path, request)
        blocked = execute_provider_search(root_path, plan, confirm_live_search=True)
    except Exception as error:
        blocked = {"status": "failed", "allowed": False, "source_created_count": 0, "evidence_created_count": 0, "claim_created_count": 0, "bom_created_count": 0, "blocking_issues": [_issue("blocked_execution", str(error))]}
    baseline = _check_existing_reports(root_path)
    executed_baseline = _run_isolated_baselines(root_path) if include_baselines else {"passed": True, "checks": {"isolated_baselines_skipped": True}, "blocking_issues": [], "warnings": ["Isolated accepted baselines were not executed in this invocation."]}
    after = _snapshot(root_path)
    mutation_free = before == after
    mutation = {"passed": mutation_free, "blocking_issues": [] if mutation_free else [_issue("knowledge_mutation", "readiness checks changed a knowledge store")]}
    groups = (docs, risk, config, _provider_group(adapter), _demo_group(demo), url_policy, credentials, failure, untrusted, candidate, _as_group(blocked, blocked_ok=True), baseline, executed_baseline, mutation)
    blocking = [dict(issue) for group in groups for issue in group.get("blocking_issues", [])]
    passed = not blocking
    try: status = get_provider_adapter_status(root_path)
    except Exception:
        status = {"live_search_enabled": True, "network_access_allowed": True, "provider_clients_enabled": True, "provider_execution_allowed": True}
    report = {
        "status": "passed" if passed else "failed", "passed": passed,
        "readiness_stage": READINESS_STAGE, "risk_recommendation": risk.get("risk_recommendation", "NO_GO"),
        "next_step_recommendation": NEXT_RECOMMENDATION if passed else "not_ready_for_real_provider_integration",
        "provider_contract_passed": bool(adapter.get("passed")), "fake_provider_passed": bool(demo.get("fake_provider_passed")),
        "url_policy_passed": bool(url_policy.get("passed")), "credential_policy_passed": bool(credentials.get("passed")),
        "failure_atomicity_passed": bool(failure.get("passed") and mutation_free),
        "untrusted_content_boundary_passed": bool(untrusted.get("passed")),
        "candidate_only_boundary_passed": bool(candidate.get("passed")),
        "live_search_enabled": status["live_search_enabled"], "network_access_allowed": status["network_access_allowed"],
        "provider_clients_enabled": status["provider_clients_enabled"], "real_provider_execution_allowed": status["provider_execution_allowed"],
        "source_created_count": blocked["source_created_count"], "evidence_created_count": blocked["evidence_created_count"],
        "claim_created_count": blocked["claim_created_count"], "bom_created_count": blocked["bom_created_count"],
        "baseline_checks": {**baseline.get("checks", {}), **executed_baseline.get("checks", {})},
        "check_groups": {"documentation": docs, "risk": risk, "configuration": config, "adapter": adapter, "demo": demo, "url_policy": url_policy, "credentials": credentials, "failure_atomicity": failure, "untrusted_content": untrusted, "candidate_only": candidate, "blocked_execution": blocked},
        "blocking_issues": blocking, "warnings": list(executed_baseline.get("warnings", [])),
        "limitations": ["Real provider execution and network transport remain absent.", "The fake provider is deterministic local test data only.", "Search Result Candidates remain separate from Web Source Candidate intake and all knowledge stores."],
    }
    return write_live_search_readiness_report(root_path, report)


def write_live_search_readiness_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "live_search_readiness_report", "audited_object_type": "Live Search Readiness Report", "event": "live_search_readiness_check_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "risk_recommendation": data["risk_recommendation"], "next_step_recommendation": data["next_step_recommendation"], "blocking_issue_count": len(data["blocking_issues"])}, "trigger": "live_search_readiness_check", "reason": "Provider preintegration readiness was checked while provider execution remained disabled.", "ordering_information": ordering, "component": "live_search_readiness_check"})
    except AuditRecorderError as error: raise LiveSearchReadinessCheckError(str(error)) from error
    return data


def _check_required_docs(root: Path) -> dict[str, Any]:
    missing = [path for path in REQUIRED_DOCS if not (root / path).is_file()]
    return _group(not missing, [_issue("required_document", path) for path in missing], {"missing_docs": missing})


def _check_risk_review(root: Path) -> dict[str, Any]:
    text = _read_text(root / "docs/live_search_enablement_risk_review.md")
    recommendation = "CONDITIONAL_GO" if "Recommendation: **CONDITIONAL_GO**" in text else "NO_GO"
    required = ("Provider trust boundary", "Prompt injection", "Search poisoning", "Credential leakage", "Failure atomicity", "Release-check network prohibition")
    issues = [_issue("risk_review", f"missing risk topic: {topic}") for topic in required if topic.lower() not in text.lower()]
    if recommendation != "CONDITIONAL_GO": issues.append(_issue("risk_recommendation", "risk recommendation must be CONDITIONAL_GO"))
    return _group(not issues, issues, {"risk_recommendation": recommendation})


def _check_config(root: Path) -> dict[str, Any]:
    try: config = get_live_search_runtime_config(root)
    except Exception as error: return _group(False, [_issue("runtime_config", str(error))])
    passed = config["live_search_enabled"] is False and config["network_access_allowed"] is False and config["provider_clients_enabled"] is False and config["candidate_only_output_required"] is True
    return _group(passed, [] if passed else [_issue("runtime_config", "disabled defaults are required")], {"config": config})


def _check_url_policy() -> dict[str, Any]:
    safe = validate_search_result_url("https://example.com/device#section")
    unsafe = validate_search_result_url("http://127.0.0.1/private")
    passed = safe["passed"] and not unsafe["passed"] and safe["network_access_performed"] is False and unsafe["network_access_performed"] is False
    return _group(passed, [] if passed else [_issue("url_policy", "safe/unsafe URL contract failed")], {"safe": safe, "unsafe": unsafe})


def _check_credentials(root: Path) -> dict[str, Any]:
    fake_secret = "fake-secret-sentinel-for-redaction"
    raw = {"authorization": fake_secret, "nested": {"token": fake_secret}, "message": f"value={fake_secret}"}
    redacted = redact_secret(raw, fake_secret); audit_safe = audit_safe_credential_metadata("offline_fake_provider", raw, fake_secret)
    exposed = detect_accidental_secret_logging({"redacted": redacted, "audit": audit_safe}, fake_secret)["secret_exposed"]
    reports_exposed = any(fake_secret in _read_text(path) for path in (root / "views").glob("*.json")) if (root / "views").exists() else False
    passed = not exposed and not reports_exposed
    return _group(passed, [] if passed else [_issue("credential_redaction", "fake secret appeared in serialized output")], {"credential_required": False})


def _check_failure_atomicity(root: Path) -> dict[str, Any]:
    text = _read_text(root / "docs/live_search_runtime_safety.md").lower()
    passed = all(term in text for term in ("failure atomicity", "zero", "no source", "no evidence", "no claim", "no bom"))
    return _group(passed, [] if passed else [_issue("failure_atomicity", "runtime safety policy is incomplete")])


def _check_untrusted_content(root: Path) -> dict[str, Any]:
    text = _read_text(root / "docs/search_result_untrusted_content_policy.md").lower()
    passed = all(term in text for term in ("prompt injection", "untrusted", "not evidence", "rank is not authority", "not sources"))
    return _group(passed, [] if passed else [_issue("untrusted_content", "untrusted content policy is incomplete")])


def _check_candidate_boundary(demo: Mapping[str, Any]) -> dict[str, Any]:
    payload = demo.get("candidate_payload", {})
    validation = validate_candidate_only_output(payload) if isinstance(payload, Mapping) else {"passed": False}
    results = payload.get("results", []) if isinstance(payload, Mapping) else []
    flags = all(item.get("evidence_status") == "not_evidence" and item.get("source_status") == "not_source" and item.get("rank_is_not_authority") is True and item.get("snippet_is_not_evidence") is True and item.get("url_is_not_evidence") is True for item in results)
    passed = validation["passed"] and bool(results) and flags and all(payload.get(field) is False for field in ("source_creation_allowed", "evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"))
    return _group(passed, [] if passed else [_issue("candidate_only", "provider output crossed a candidate boundary")])


def _check_existing_reports(root: Path) -> dict[str, Any]:
    expected = {
        "operator_workflow_release": ("views/operator_workflow_release_report.json", "ready_to_tag_operator_web_research_v0.3"),
        "mock_search_release": ("views/web_search_mock_release_report.json", "ready_to_tag_web_search_mock_v0.2.1"),
        "web_assisted_release": ("views/web_v0_2_release_report.json", "ready_to_tag_web_assisted_v0.2"),
        "step57_closure": ("views/operator_search_to_bom_demo_report.json", None),
    }
    checks = {}; issues = []
    for name, (path, recommendation) in expected.items():
        data = _read_json(root / path); passed = data.get("passed") is True and (recommendation is None or data.get("release_recommendation") == recommendation)
        checks[name] = passed
        if not passed: issues.append(_issue(name, f"accepted baseline failed: {path}"))
    return _group(not issues, issues, {"checks": checks})


def _run_isolated_baselines(root: Path) -> dict[str, Any]:
    with TemporaryDirectory(prefix="evidence_bom_search_readiness_") as temp_dir:
        clone = Path(temp_dir) / "workspace"; shutil.copytree(root, clone, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "*.pyc"))
        operator = run_operator_workflow_release_check(clone)
        live = run_live_search_adapter_check(clone); fetch = run_web_fetch_adapter_check(clone)
        closure = run_web_search_demo_closure(clone, include_baseline=False)
        mock_release = run_web_search_mock_release_check(clone, include_baseline=False)
        web_release = run_web_v0_2_release_check(clone, include_baseline=False)
        policy = scan_forbidden_patterns(clone); validation = run_validators(clone); audit = replay_audit(clone)
        fast = run_fast_checks(clone); web = run_web_checks(clone); acceptance = run_acceptance_checks(clone)
        checks = {
            "operator_workflow_release": operator.get("passed") is True and operator.get("release_recommendation") == "ready_to_tag_operator_web_research_v0.3",
            "mock_search_release": mock_release.get("passed") is True and mock_release.get("release_recommendation") == "ready_to_tag_web_search_mock_v0.2.1",
            "web_assisted_release": web_release.get("passed") is True and web_release.get("release_recommendation") == "ready_to_tag_web_assisted_v0.2",
            "search_demo_closure": closure.get("passed") is True, "live_search_adapter": live.get("passed") is True,
            "web_fetch_adapter": fetch.get("passed") is True, "policy_validator": policy.get("passed") is True,
            "validation_runner": validation.get("passed") is True, "audit_replay": audit.get("passed") is True,
            "fast_profile": fast.get("passed") is True, "web_profile": web.get("passed") is True,
            "acceptance_profile": acceptance.get("passed") is True,
        }
        issues = [_issue(name, "isolated accepted baseline failed") for name, passed in checks.items() if not passed]
        return _group(not issues, issues, {"checks": checks, "warnings": []})


def _snapshot(root: Path) -> dict[str, dict[str, str]]:
    result = {}
    for relative in KNOWLEDGE_PATHS:
        directory = root / relative
        result[relative] = {path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(directory.rglob("*")) if path.is_file()} if directory.exists() else {}
    return result


def _as_group(report: Mapping[str, Any], *, blocked_ok: bool = False) -> dict[str, Any]:
    zero = all(report.get(field, 0) == 0 for field in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"))
    passed = (report.get("status") == "blocked" and report.get("allowed") is False and zero) if blocked_ok else report.get("passed") is True
    issues = [] if passed else list(report.get("blocking_issues", [])) or [_issue("check", "check failed")]
    return {"passed": passed, "blocking_issues": issues}
def _provider_group(report: Mapping[str, Any]) -> dict[str, Any]:
    zero = all(report.get(field) == 0 for field in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"))
    passed = report.get("passed") is True and report.get("provider_execution_allowed") is False and zero
    return {"passed": passed, "blocking_issues": [] if passed else [_issue("provider_adapter", "provider adapter execution or knowledge boundary failed")]}
def _demo_group(report: Mapping[str, Any]) -> dict[str, Any]:
    zero = all(report.get(field) == 0 for field in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"))
    passed = report.get("passed") is True and report.get("network_access_performed") is False and zero
    return {"passed": passed, "blocking_issues": [] if passed else [_issue("fake_provider", "fake provider crossed an offline candidate boundary")]}
def _group(passed: bool, issues: Sequence[Mapping[str, Any]], extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    result = {"status": "passed" if passed and not issues else "failed", "passed": passed and not issues, "blocking_issues": [dict(item) for item in issues]}; result.update(extra or {}); return result
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _read_text(path: Path) -> str:
    try: return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError): return ""
def _read_json(path: Path) -> dict[str, Any]:
    try: data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError): return {}
    return data if isinstance(data, dict) else {}
def _next_audit_id(root: Path) -> tuple[str, int]:
    events = list_audit_events(root); ordering = max((int(item["ordering_information"]) for item in events if isinstance(item.get("ordering_information"), int)), default=0) + 1; base = "audit_live_search_readiness_check_run"; suffix = sum(1 for item in events if str(item.get("object_id", "")).startswith(base)) + 1; return f"{base}_{suffix:06d}", ordering
def _markdown(report: Mapping[str, Any]) -> str:
    fields = ("status", "risk_recommendation", "next_step_recommendation", "provider_contract_passed", "fake_provider_passed", "url_policy_passed", "credential_policy_passed", "failure_atomicity_passed", "untrusted_content_boundary_passed", "candidate_only_boundary_passed", "live_search_enabled", "network_access_allowed", "provider_clients_enabled", "real_provider_execution_allowed")
    lines = ["# Live Search Readiness Report", ""] + [f"- {field}: `{str(report.get(field)).lower() if isinstance(report.get(field), bool) else report.get(field)}`" for field in fields] + ["", "Real provider execution remains disabled. Search output stops at candidate payloads.", ""]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check provider preintegration readiness without network access."); parser.add_argument("--root", default="."); args = parser.parse_args(argv)
    try: report = run_live_search_readiness_check(args.root)
    except (LiveSearchReadinessCheckError, OSError, ValueError) as error: print(json.dumps({"status": "failed", "passed": False, "blocking_issues": [_issue("readiness", str(error))]}, indent=2)); return 1
    print(json.dumps(report, indent=2, sort_keys=True)); return 0 if report["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
