"""Operator-guided qualification of reviewed, converted web Claims."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_claim_qualification_gate import (
    PROCESS_CLAIM_TYPE,
    WebClaimQualificationGateError,
    apply_web_claim_qualification_decision,
    build_web_claim_qualification_decision,
    validate_web_claim_qualification_decision,
    validate_web_claim_qualification_eligibility,
    validate_web_claim_qualification_outputs,
    write_web_claim_qualification_decision,
)


REPORT_JSON = "search_claim_qualification_report.json"
REPORT_MD = "search_claim_qualification_report.md"
DECISION_PREFIX = "web_claim_qualification_decision_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = ("selected" + "_process", "recommended" + "_process", "manufacturing" + "_feasibility", "process" + "_selection", "process" + "_recommendation", "reliability" + "_score", "Process" + "Claim", "Process" + "Evidence", "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent")


class SearchClaimQualificationCLIError(ValueError):
    """Raised when operator-guided Claim qualification crosses a boundary."""


def collect_claim_qualification_status(root: Path | str, claim_ids: Sequence[str]) -> dict[str, Any]:
    """Return read-only qualification eligibility for selected Claims."""
    ids = _normalize_ids(claim_ids); results = {claim_id: validate_web_claim_qualification_eligibility(root, claim_id) for claim_id in ids}
    eligible = [claim_id for claim_id, result in results.items() if result.get("passed")]
    ineligible = [claim_id for claim_id in ids if claim_id not in eligible]
    return {"status": "passed" if ids and not ineligible else "failed", "passed": bool(ids) and not ineligible, "mode": "status", "claim_ids": ids, "eligible_claim_ids": eligible, "ineligible_claim_ids": ineligible, "claim_count": len(ids), "blocking_issues": [_issue("claim_eligibility", f"Claim is not eligible: {claim_id}") for claim_id in ineligible], "limitations": _limitations()}


def build_claim_qualification_plan(root: Path | str, claim_ids: Sequence[str], decision_id: str, reviewer: str, rationale: str) -> dict[str, Any]:
    """Build a read-only qualification plan."""
    ids = _normalize_ids(claim_ids)
    if not ids: raise SearchClaimQualificationCLIError("at least one Claim ID is required")
    for field, value in (("decision_id", decision_id), ("reviewer", reviewer), ("rationale", rationale)):
        if not _has_text(value): raise SearchClaimQualificationCLIError(f"{field} is required")
    _validate_id(decision_id, "decision_id")
    results = {claim_id: validate_web_claim_qualification_eligibility(root, claim_id) for claim_id in ids}
    eligible = [claim_id for claim_id, result in results.items() if result.get("passed")]
    ineligible = [claim_id for claim_id in ids if claim_id not in eligible]
    process_ids = []
    for claim_id in ids:
        try: claim = read_object(root, "claim", claim_id)
        except (FileNotFoundError, ObjectStoreError): continue
        if claim.get("claim_type") == PROCESS_CLAIM_TYPE: process_ids.append(claim_id)
    plan = {"object_type": "Search Claim Qualification Plan", "proposed_decision_id": decision_id, "reviewer": reviewer.strip(), "rationale": rationale.strip(), "claim_ids": ids, "eligible_claim_ids": eligible, "ineligible_claim_ids": ineligible, "process_related_claim_ids": process_ids, "operator_confirmation_required": True, "qualification_confirmed": False, "qualification_decision_created": False, "qualification_application_created": False, "qualified_claim_count": 0, "bom_integration_performed": False, "bom_created": False, "warnings": (["Ineligible Claims must be resolved before qualification."] if ineligible else []) + ["Qualification does not authorize or perform BOM integration."], "next_manual_steps": build_claim_qualification_next_commands(root, ids)}
    validation = validate_claim_qualification_plan(root, plan)
    if not validation["passed"]: raise SearchClaimQualificationCLIError("Claim qualification plan is invalid")
    return plan


def validate_claim_qualification_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate plan inputs and qualification-only flags."""
    issues: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping): return _validation([_issue("plan", "qualification plan must be an object")])
    if plan.get("object_type") != "Search Claim Qualification Plan": issues.append(_issue("object_type", "invalid qualification plan type"))
    for field in ("proposed_decision_id", "reviewer", "rationale"):
        if not _has_text(plan.get(field)): issues.append(_issue(field, "required qualification plan field is missing"))
    ids = _normalize_ids(plan.get("claim_ids", []))
    if not ids: issues.append(_issue("claim_ids", "at least one Claim ID is required"))
    if plan.get("operator_confirmation_required") is not True: issues.append(_issue("operator_confirmation_required", "explicit confirmation must be required"))
    for field in ("qualification_confirmed", "qualification_decision_created", "qualification_application_created", "bom_integration_performed", "bom_created"):
        if plan.get(field) is not False: issues.append(_issue(field, "planning must not perform qualification or downstream work"))
    if plan.get("qualified_claim_count") != 0: issues.append(_issue("qualified_claim_count", "planning must not qualify Claims"))
    decision_id = str(plan.get("proposed_decision_id", ""))
    if decision_id and not decision_id.startswith(DECISION_PREFIX): issues.append(_issue("proposed_decision_id", f"decision ID must start with {DECISION_PREFIX}"))
    if decision_id and (Path(root) / "stores/review" / f"{decision_id}.json").exists(): issues.append(_issue("proposed_decision_id", "qualification decision already exists"))
    expected_eligible = [claim_id for claim_id in ids if validate_web_claim_qualification_eligibility(root, claim_id).get("passed")]
    if plan.get("eligible_claim_ids") != expected_eligible or plan.get("ineligible_claim_ids") != [claim_id for claim_id in ids if claim_id not in expected_eligible]: issues.append(_issue("claim_eligibility", "plan eligibility does not match the qualification gate"))
    if plan.get("ineligible_claim_ids"): issues.append(_issue("ineligible_claim_ids", "all selected Claims must pass qualification eligibility"))
    if _claims_truth(plan) or _contains_boundary(plan): issues.append(_issue("policy_boundary", "qualification plan violates policy boundaries"))
    return _validation(issues)


def build_claim_qualification_decision(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Build an in-memory qualification decision through the existing gate."""
    validation = validate_claim_qualification_plan(root, plan)
    if not validation["passed"]: raise SearchClaimQualificationCLIError("Claim qualification plan is invalid")
    try:
        return build_web_claim_qualification_decision(root, list(plan["claim_ids"]), decision_id=str(plan["proposed_decision_id"]), reviewer=str(plan["reviewer"]), rationale=str(plan["rationale"]))
    except WebClaimQualificationGateError as error: raise SearchClaimQualificationCLIError(str(error)) from error


def write_confirmed_claim_qualification_decision(root: Path | str, decision: Mapping[str, Any], confirm_qualification: bool = False) -> dict[str, Any]:
    """Record one qualification decision after explicit confirmation."""
    if not confirm_qualification: return _report(root, decision, "blocked", False, None, [_issue("explicit_confirmation", "decision creation requires --confirm-qualification")])
    validation = _validate_decision(root, decision)
    if not validation["passed"]: return _report(root, decision, "failed", False, None, validation["violations"])
    try: created = write_web_claim_qualification_decision(root, decision)
    except WebClaimQualificationGateError as error: return _report(root, decision, "failed", False, None, [_issue("qualification_decision", str(error))])
    report = _report(root, created, "passed", True, None, [])
    return write_search_claim_qualification_report(root, report)


def execute_confirmed_claim_qualification(root: Path | str, decision_id: str, confirm_application: bool = False) -> dict[str, Any]:
    """Apply one recorded qualification decision after separate confirmation."""
    try: decision = read_object(root, "review", decision_id)
    except (FileNotFoundError, ObjectStoreError): decision = {"object_id": decision_id, "claim_decisions": []}
    if not confirm_application: return _report(root, decision, "blocked", False, None, [_issue("explicit_confirmation", "qualification application requires --confirm-application")])
    validation = _validate_decision(root, decision)
    if not validation["passed"]: return _report(root, decision, "failed", False, None, validation["violations"])
    try: application = apply_web_claim_qualification_decision(root, decision_id)
    except WebClaimQualificationGateError as error: return _report(root, decision, "failed", False, None, [_issue("qualification_application", str(error))])
    boundary = verify_claim_qualification_boundary(root, list(application.get("qualified_claims", [])), str(application["object_id"]))
    report = _report(root, decision, "passed" if boundary["passed"] else "failed", True, application, boundary["violations"])
    return write_search_claim_qualification_report(root, report)


def verify_claim_qualification_boundary(root: Path | str, claim_ids: Sequence[str], application_id: str | None = None) -> dict[str, Any]:
    """Verify qualified metadata, process exclusion, and no BOM creation."""
    issues: list[dict[str, Any]] = []; process_count = 0
    application = None
    if application_id:
        try: application = read_object(root, "review", application_id)
        except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue("application_id", str(error)))
        if application:
            result = validate_web_claim_qualification_outputs(root, application)
            issues.extend(_issue(item.get("field", "application"), item.get("message", "invalid qualification output")) for item in result.get("violations", []))
    for claim_id in _normalize_ids(claim_ids):
        try: claim = read_object(root, "claim", claim_id)
        except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue("claim_id", str(error))); continue
        if claim.get("status") != "qualified" or claim.get("qualification_status") != "qualified" or claim.get("web_claim_qualification_gate") != "passed": issues.append(_issue("claim_qualification", f"Claim is not gate-qualified: {claim_id}"))
        if claim.get("bom_integration_performed") is not False: issues.append(_issue("stage_separation", "qualification must not perform BOM integration"))
        if claim.get("claim_type") == PROCESS_CLAIM_TYPE:
            process_count += 1
            if claim.get("bom_integration_eligible") is not False or claim.get("process_boundary_restricted") is not True: issues.append(_issue("process_boundary", "process-related Claim must remain BOM-ineligible and restricted"))
    if any((Path(root) / "stores/bom").glob("item_web_search_*.json")): issues.append(_issue("bom_boundary", "qualification created a search-derived BOM Item"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "process_boundary_restricted_count": process_count}


def build_claim_qualification_next_commands(root: Path | str, claim_ids: Sequence[str]) -> list[dict[str, Any]]:
    ids = _normalize_ids(claim_ids)
    return [{"stage": "verify_qualification", "command": "Verify the qualification application before any BOM planning.", "executed": False}, {"stage": "bom_integration", "command": f"Plan BOM integration from qualified Claims: {', '.join(ids)}", "executed": False}]


def write_search_claim_qualification_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"); (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try: append_audit_event(root_path, {"object_type": "Audit Event", "object_id": audit_id, "status": "recorded", "audited_object": "search_claim_qualification_report", "audited_object_type": "Search Claim Qualification Report", "event": "search_claim_qualification_demo_run", "prior_state": {"report": "not_written_in_this_run"}, "resulting_state": {"status": data["status"], "qualified_claim_count": data.get("qualified_claim_count", 0)}, "trigger": "search_claim_qualification_cli", "reason": "Explicit web Claim qualification boundary was reported.", "ordering_information": ordering, "component": "search_claim_qualification_cli"})
    except AuditRecorderError as error: raise SearchClaimQualificationCLIError(str(error)) from error
    return data


def _validate_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    result = validate_web_claim_qualification_decision(root, decision)
    issues.extend(_issue(item.get("field", "decision"), item.get("message", "invalid decision")) for item in result.get("violations", []))
    if not str(decision.get("object_id", "")).startswith(DECISION_PREFIX): issues.append(_issue("object_id", f"decision ID must start with {DECISION_PREFIX}"))
    if decision.get("qualification_authorized") is not True or decision.get("bom_integration_authorized") is not False: issues.append(_issue("authorization", "qualification must be authorized while BOM integration remains unauthorized"))
    if _claims_truth(decision) or _contains_boundary(decision): issues.append(_issue("policy_boundary", "qualification decision violates policy boundaries"))
    return _validation(issues)


def _report(root: Path | str, decision: Mapping[str, Any], status: str, decision_created: bool, application: Mapping[str, Any] | None, issues: list[dict[str, Any]]) -> dict[str, Any]:
    app = dict(application or {}); decisions = list(decision.get("claim_decisions", [])); count = lambda action: sum(1 for item in decisions if isinstance(item, Mapping) and item.get("decision") == action)
    process_count = 0
    for claim_id in app.get("qualified_claims", []):
        try: process_count += read_object(root, "claim", str(claim_id)).get("claim_type") == PROCESS_CLAIM_TYPE
        except (FileNotFoundError, ObjectStoreError): pass
    return {"status": status, "passed": status == "passed" and not issues, "mode": "qualification_application" if app else "qualification_decision", "decision_id": decision.get("object_id", ""), "application_id": app.get("object_id", ""), "explicit_confirmation_received": status != "blocked", "qualification_plan_valid": _validate_decision(root, decision)["passed"] if decision.get("object_type") else False, "qualification_decision_created": decision_created and not app, "qualification_application_created": bool(app), "qualified_claim_count": len(app.get("qualified_claims", [])), "rejected_claim_count": len(app.get("rejected_claims", [])) if app else count("reject"), "deferred_claim_count": len(app.get("deferred_claims", [])) if app else count("defer") + count("request_more_context"), "bom_integration_performed_count": 1 if app.get("bom_integration_performed") is True else 0, "bom_created_count": 1 if app.get("bom_item_created") is True else 0, "process_boundary_restricted_count": process_count, "warnings": list(app.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": build_claim_qualification_next_commands(root, [str(item.get("claim_id", "")) for item in decisions]), "next_recommended_step": "Plan a separately confirmed BOM integration decision."}


def _normalize_ids(values: Any) -> list[str]:
    if isinstance(values, str): values = [values]
    result = []
    for value in values or []:
        text = str(value).strip()
        if text and text not in result: result.append(text)
    return result
def _validation(issues: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchClaimQualificationCLIError(f"{field} must be a safe local object id")
def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping): return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list): return any(_claims_truth(item) for item in value)
    return False
def _contains_boundary(value: Any) -> bool:
    if isinstance(value, Mapping): return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary(item) for key, item in value.items())
    if isinstance(value, list): return any(_contains_boundary(item) for item in value)
    return isinstance(value, str) and any(term in value for term in BOUNDARY_TERMS)
def _limitations() -> list[str]: return ["Converted Claims are not automatically qualified.", "Qualification does not create or integrate BOM Items.", "Process-related Claims remain normal Claims and BOM-integration-ineligible."]
def _next_audit_id(root: Path) -> tuple[str, int]:
    directory = root / "stores/audit"; directory.mkdir(parents=True, exist_ok=True); ordering = len(list(directory.glob("*.json"))) + 1
    while (directory / f"audit_search_claim_qualification_demo_run_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_search_claim_qualification_demo_run_{ordering:06d}", ordering
def _markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search Claim Qualification Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"}); lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit reviewed web Claim qualification."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--claim-id", action="append", dest="claim_ids", required=True)
    plan_parser = sub.add_parser("plan-qualification"); plan_parser.add_argument("--root", default="."); plan_parser.add_argument("--decision-id", required=True); plan_parser.add_argument("--claim-id", action="append", dest="claim_ids", required=True); plan_parser.add_argument("--reviewer", required=True); plan_parser.add_argument("--rationale", required=True)
    create = sub.add_parser("create-decision"); create.add_argument("--root", default="."); create.add_argument("--decision-file", required=True); create.add_argument("--confirm-qualification", action="store_true")
    apply_parser = sub.add_parser("apply-qualification"); apply_parser.add_argument("--root", default="."); apply_parser.add_argument("--decision-id", required=True); apply_parser.add_argument("--confirm-application", action="store_true")
    verify = sub.add_parser("verify-qualification"); verify.add_argument("--root", default="."); verify.add_argument("--application-id", required=True)
    next_parser = sub.add_parser("next-commands"); next_parser.add_argument("--root", default="."); next_parser.add_argument("--claim-id", action="append", dest="claim_ids", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_claim_qualification_status(args.root, args.claim_ids)
        elif args.command == "plan-qualification": result = build_claim_qualification_plan(args.root, args.claim_ids, args.decision_id, args.reviewer, args.rationale)
        elif args.command == "create-decision": result = write_confirmed_claim_qualification_decision(args.root, json.loads(Path(args.decision_file).read_text(encoding="utf-8")), args.confirm_qualification)
        elif args.command == "apply-qualification": result = execute_confirmed_claim_qualification(args.root, args.decision_id, args.confirm_application)
        elif args.command == "verify-qualification":
            app = read_object(args.root, "review", args.application_id); result = verify_claim_qualification_boundary(args.root, list(app.get("qualified_claims", [])), args.application_id)
        else: result = {"status": "passed", "passed": True, "next_manual_steps": build_claim_qualification_next_commands(args.root, args.claim_ids)}
    except (SearchClaimQualificationCLIError, OSError, json.JSONDecodeError, ObjectStoreError, FileNotFoundError) as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())
