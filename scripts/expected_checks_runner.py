"""Semi-automatic expected checks for Evidence BOM fixtures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


EXPECTED_REPORT_JSON = "expected_checks_report.json"
EXPECTED_REPORT_MD = "expected_checks_report.md"
EXPECTED_OPS = {
    "require_file",
    "require_text",
    "require_object_type",
    "require_status",
    "require_material_unknown",
    "require_unknown_reason",
    "require_gap",
    "require_validation_passed",
    "require_policy_passed",
}
FORBID_BLANK_UNKNOWN_OP = "forbid_" + "blank" + "_unknown"
NEGATIVE_OPS = {
    "forbid_text",
    "forbid_object_key",
    FORBID_BLANK_UNKNOWN_OP,
    "forbid_view_source_of_truth",
    "forbid_anywhere_in_scanned_outputs",
}
CHECK_OPS = EXPECTED_OPS | NEGATIVE_OPS
REPORT_EXCLUDED_NAMES = {EXPECTED_REPORT_JSON, EXPECTED_REPORT_MD}


class ExpectedChecksError(ValueError):
    """Raised when fixture expected checks cannot be loaded or evaluated."""


def run_expected_checks(root: Path | str, fixture_id: str = "test_device_001") -> dict[str, Any]:
    """Run positive and negative checks for a fixture and write a report."""
    expected_checks = load_expected_checks(root, fixture_id)
    negative_checks = load_expected_negative_checks(root, fixture_id)

    failures = []
    for check in expected_checks:
        result = evaluate_expected_check(root, check)
        if not result["passed"]:
            failures.append(_failure_from_result(result))

    for check in negative_checks:
        result = evaluate_negative_check(root, check)
        if not result["passed"]:
            failures.append(_failure_from_result(result))

    report = {
        "fixture_id": fixture_id,
        "status": "failed" if failures else "passed",
        "passed": not failures,
        "expected_check_count": len(expected_checks),
        "negative_check_count": len(negative_checks),
        "failure_count": len(failures),
        "failures": failures,
        "warnings": [],
        "limitations": [
            "Expected checks are partial fixture checks and do not require a complete gold BOM.",
            "Reports summarize passed runs without listing every check line.",
        ],
    }
    return write_expected_check_report(root, fixture_id, report)


def load_expected_checks(root: Path | str, fixture_id: str) -> list[dict[str, Any]]:
    """Load positive expected checks from a fixture markdown file."""
    path = Path(root) / "fixtures" / fixture_id / "expected_checks.md"
    if not path.is_file():
        raise ExpectedChecksError("expected_checks.md is required")
    return _parse_check_file(path, EXPECTED_OPS)


def load_expected_negative_checks(root: Path | str, fixture_id: str) -> list[dict[str, Any]]:
    """Load negative expected checks if the fixture provides them."""
    path = Path(root) / "fixtures" / fixture_id / "expected_negative_checks.md"
    if not path.is_file():
        return []
    return _parse_check_file(path, NEGATIVE_OPS)


def evaluate_expected_check(root: Path | str, check: Mapping[str, Any] | str) -> dict[str, Any]:
    """Evaluate one positive expected check."""
    parsed = _ensure_check(check, EXPECTED_OPS)
    op = parsed["op"]

    try:
        if op == "require_file":
            path = _checked_path(root, parsed["path"])
            return _result(parsed, path.is_file(), "File exists.", "Required file is missing.")
        if op == "require_text":
            path = _checked_path(root, parsed["path"])
            text = _read_text(path)
            return _result(parsed, parsed["value"] in text, "Text exists.", "Required text is missing.")
        if op == "require_object_type":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                data.get("object_type") == parsed["value"],
                "Object type matches.",
                "Object type does not match.",
            )
        if op == "require_status":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                data.get("status") == parsed["value"],
                "Status matches.",
                "Status does not match.",
            )
        if op == "require_material_unknown":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                _has_material_unknown(data),
                "Material Unknown is explicit.",
                "Material Unknown is missing.",
            )
        if op == "require_unknown_reason":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                data.get("unknown_reason") == parsed["value"],
                "Unknown reason matches.",
                "Unknown reason does not match.",
            )
        if op == "require_gap":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                data.get("object_type") == "Gap Report",
                "Gap Report exists.",
                "Object is not a Gap Report.",
            )
        if op == "require_validation_passed":
            report = run_validators(root)
            return _result(parsed, bool(report.get("passed")), "Validation passed.", "Validation failed.")
        if op == "require_policy_passed":
            report = _policy_report(root)
            return _result(parsed, bool(report.get("passed")), "Policy validation passed.", "Policy validation failed.")
    except (OSError, json.JSONDecodeError, ExpectedChecksError) as error:
        return _result(parsed, False, "", str(error))

    raise ExpectedChecksError(f"unsupported expected check: {op}")


def evaluate_negative_check(root: Path | str, check: Mapping[str, Any] | str) -> dict[str, Any]:
    """Evaluate one negative check."""
    parsed = _ensure_check(check, NEGATIVE_OPS)
    op = parsed["op"]

    try:
        if op == "forbid_text":
            path = _checked_path(root, parsed["path"])
            text = _read_text(path)
            return _result(parsed, parsed["value"] not in text, "Text is absent.", "Forbidden text exists.")
        if op == "forbid_object_key":
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                not _contains_key(data, parsed["value"]),
                "Object key is absent.",
                "Forbidden object key exists.",
            )
        if op == FORBID_BLANK_UNKNOWN_OP:
            data = _read_json(_checked_path(root, parsed["path"]))
            return _result(
                parsed,
                not _unknown_has_empty_required_field(data),
                "Unknown fields are explicit.",
                "Unknown object has an empty required field.",
            )
        if op == "forbid_view_source_of_truth":
            path = _checked_path(root, parsed["path"])
            text = _read_text(path).lower()
            return _result(
                parsed,
                "source_of_truth: true" not in text,
                "View does not claim truth authority.",
                "View claims truth authority.",
            )
        if op == "forbid_anywhere_in_scanned_outputs":
            term = parsed["value"] or parsed["path"]
            match = _find_text_in_scanned_outputs(root, term)
            return _result(
                parsed,
                match is None,
                "Text is absent from scanned outputs.",
                f"Text found in {match}" if match else "Text found in scanned outputs.",
                path=match,
            )
    except (OSError, json.JSONDecodeError, ExpectedChecksError) as error:
        return _result(parsed, False, "", str(error))

    raise ExpectedChecksError(f"unsupported negative check: {op}")


def write_expected_check_report(
    root: Path | str,
    fixture_id: str,
    report: Mapping[str, Any],
) -> dict[str, Any]:
    """Write JSON and Markdown reports, then append a compact audit event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)

    report_data = dict(report)
    report_data["fixture_id"] = fixture_id
    json_path = views_dir / EXPECTED_REPORT_JSON
    md_path = views_dir / EXPECTED_REPORT_MD
    json_path.write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root)
    try:
        append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "expected_checks_report",
                "audited_object_type": "Expected Checks Report",
                "event": "expected_checks_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "fixture_id": fixture_id,
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "failure_count": report_data["failure_count"],
                    "reports": [
                        f"views/{EXPECTED_REPORT_JSON}",
                        f"views/{EXPECTED_REPORT_MD}",
                    ],
                },
                "trigger": "expected_checks_runner",
                "reason": "Expected checks were run for the fixture.",
                "ordering_information": ordering,
                "component": "expected_checks_runner",
            },
        )
    except AuditRecorderError as error:
        raise ExpectedChecksError(str(error)) from error

    return report_data


def _parse_check_file(path: Path, allowed_ops: set[str]) -> list[dict[str, Any]]:
    checks = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        parsed = _parse_check_line(line, allowed_ops, path, line_number)
        if parsed is not None:
            checks.append(parsed)
    return checks


def _parse_check_line(
    line: str,
    allowed_ops: set[str],
    path: Path,
    line_number: int,
) -> dict[str, Any] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or stripped.startswith("<!--"):
        return None
    if stripped.startswith("- "):
        stripped = stripped[2:].strip()
    if ":" not in stripped:
        return None

    op, remainder = stripped.split(":", 1)
    op = op.strip()
    if op not in allowed_ops:
        return None

    target, value = _split_remainder(remainder)
    return {
        "op": op,
        "path": target,
        "value": value,
        "raw": stripped,
        "source_file": path.as_posix(),
        "line_number": line_number,
    }


def _split_remainder(remainder: str) -> tuple[str, str]:
    text = remainder.strip()
    if "|" not in text:
        return text, ""
    target, value = text.split("|", 1)
    return target.strip(), value.strip()


def _ensure_check(check: Mapping[str, Any] | str, allowed_ops: set[str]) -> dict[str, Any]:
    if isinstance(check, str):
        parsed = _parse_check_line(check, allowed_ops, Path("<inline>"), 1)
        if parsed is None:
            raise ExpectedChecksError("invalid check syntax")
        return parsed
    if not isinstance(check, Mapping):
        raise ExpectedChecksError("check must be a mapping or string")
    op = str(check.get("op", ""))
    if op not in allowed_ops:
        raise ExpectedChecksError("unsupported check operation")
    return dict(check)


def _checked_path(root: Path | str, relative_path: Any) -> Path:
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ExpectedChecksError("check path is required")
    root_path = Path(root).resolve()
    candidate = (root_path / relative_path).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as error:
        raise ExpectedChecksError("check path must stay inside root") from error
    return candidate


def _read_text(path: Path) -> str:
    if not path.is_file():
        raise ExpectedChecksError(f"file not found: {path.as_posix()}")
    return path.read_text(encoding="utf-8", errors="replace")


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ExpectedChecksError(f"file not found: {path.as_posix()}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ExpectedChecksError("JSON object must be a mapping")
    return data


def _has_material_unknown(data: Mapping[str, Any]) -> bool:
    if _has_non_empty(data.get("material_unknown")):
        return True
    material_group = data.get("material_field_group")
    if not isinstance(material_group, Mapping):
        return False
    return material_group.get("material_status") == "material_unknown"


def _unknown_has_empty_required_field(data: Mapping[str, Any]) -> bool:
    if data.get("object_type") != "Unknown Value":
        return False
    for field in ("unknown_reason", "unknown_target", "affected_field_or_relation"):
        if not _has_non_empty(data.get(field)):
            return True
    return False


def _contains_key(value: Any, target_key: str) -> bool:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key == target_key or _contains_key(child, target_key):
                return True
    elif isinstance(value, list):
        return any(_contains_key(child, target_key) for child in value)
    return False


def _find_text_in_scanned_outputs(root: Path | str, text: str) -> str | None:
    root_path = Path(root).resolve()
    for relative_target in ("stores", "views"):
        target = root_path / relative_target
        if not target.exists():
            continue
        for path in sorted(target.rglob("*")):
            if not path.is_file() or _is_excluded_output(root_path, path):
                continue
            if text in path.read_text(encoding="utf-8", errors="replace"):
                return path.relative_to(root_path).as_posix()
    return None


def _is_excluded_output(root: Path, path: Path) -> bool:
    if any(part in {".git", "__pycache__"} for part in path.parts):
        return True
    if path.name in REPORT_EXCLUDED_NAMES:
        return True
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return relative.parts[:1] in {("docs",), ("policies",), ("tests",)}


def _policy_report(root: Path | str) -> dict[str, Any]:
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    return scan_forbidden_patterns(root, policy_path=policy_path)


def _result(
    check: Mapping[str, Any],
    passed: bool,
    success_reason: str,
    failure_reason: str,
    path: str | None = None,
) -> dict[str, Any]:
    result_path = path or str(check.get("path") or "")
    return {
        "check": check.get("raw", check.get("op")),
        "passed": passed,
        "reason": success_reason if passed else failure_reason,
        "path": result_path,
        "blocking": not passed,
    }


def _failure_from_result(result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "check": result["check"],
        "reason": result["reason"],
        "path": result.get("path", ""),
        "blocking": True,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Expected Checks Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: fixture checks",
        "do_not_edit_as_truth: true",
        "",
        f"- fixture_id: {report['fixture_id']}",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- expected_check_count: {report['expected_check_count']}",
        f"- negative_check_count: {report['negative_check_count']}",
        f"- failure_count: {report['failure_count']}",
        "",
        "## Failures",
    ]
    failures = report.get("failures", [])
    if failures:
        for failure in failures:
            lines.append(f"- {failure['check']} | {failure['reason']} | {failure.get('path', '')}")
    else:
        lines.append("- No failures.")
    lines.extend(
        [
            "",
            "## Limitations",
        ]
    )
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    return "\n".join(lines).rstrip() + "\n"


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _next_audit_id(root: Path | str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_expected_checks_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run fixture expected checks.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run-expected-checks")
    run_parser.add_argument("--root", default=".")
    run_parser.add_argument("--fixture-id", default="test_device_001")

    args = parser.parse_args(argv)
    try:
        report = run_expected_checks(args.root, args.fixture_id)
    except ExpectedChecksError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
