"""Inspection-only runtime and audit growth profiler for local MVP checks."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event


REPORT_JSON = "test_runtime_profile_report.json"
REPORT_MD = "test_runtime_profile_report.md"


class TestRuntimeProfilerError(ValueError):
    """Raised when the runtime profile report cannot be written."""


def collect_test_runtime_summary(root: Path | str) -> dict[str, Any]:
    """Collect runtime guidance without running the test suite."""
    root_path = Path(root)
    test_files = sorted((root_path / "tests").glob("test*.py")) if (root_path / "tests").exists() else []
    test_count = 0
    for path in test_files:
        text = _read_text(path)
        test_count += text.count("def test_")

    audit_inventory = collect_audit_inventory(root_path)
    report_inventory = collect_report_inventory(root_path)
    expensive_warnings = detect_expensive_test_patterns(root_path)
    warnings = list(expensive_warnings)
    latest_full_runtime = _latest_known_full_runtime(root_path)
    if latest_full_runtime:
        warnings.append(f"Latest documented full discovery runtime note: {latest_full_runtime}")

    blocking_issues: list[dict[str, Any]] = []
    status = "failed" if blocking_issues else ("warning" if warnings else "passed")
    return {
        "status": status,
        "passed": not blocking_issues,
        "audit_event_count": audit_inventory["audit_event_count"],
        "report_count": report_inventory["report_count"],
        "profile_summary": {
            "test_file_count": len(test_files),
            "estimated_test_count": test_count,
            "audit_inventory": audit_inventory,
            "report_inventory": report_inventory,
            "latest_known_full_runtime": latest_full_runtime,
        },
        "expensive_pattern_warnings": expensive_warnings,
        "recommended_daily_commands": [
            "python -m scripts.check_profiles fast --root .",
            "python -m unittest tests/test_<target>.py -v",
            "python -m scripts.check_profiles runtime-summary --root .",
        ],
        "recommended_step_acceptance_commands": [
            "python -m scripts.check_profiles fast --root .",
            "python -m scripts.check_profiles web --root .",
            "python -m scripts.check_profiles acceptance --root .",
            "python -m unittest tests/test_<step>.py -v",
        ],
        "recommended_release_commands": [
            "python -m scripts.check_profiles release --root .",
            "python -m scripts.web_v0_2_release_check --root .",
            "python -m unittest discover -s tests",
        ],
        "warnings": warnings,
        "blocking_issues": blocking_issues,
        "limitations": [
            "Runtime profiling is inspection-only and does not execute full test discovery.",
            "Audit inventory is reported without deleting, compacting, or rewriting events.",
            "Generated reports may refresh through explicit profile or release commands.",
        ],
        "next_recommended_step": "Codex Step 43 - Disabled-by-default Web Fetch Adapter Planning",
    }


def collect_audit_inventory(root: Path | str) -> dict[str, Any]:
    """Return audit event counts and common event categories without mutation."""
    root_path = Path(root)
    audit_dir = root_path / "stores" / "audit"
    event_counts: Counter[str] = Counter()
    file_count = 0
    if audit_dir.exists():
        for path in sorted(audit_dir.glob("*.json")):
            if not path.is_file():
                continue
            file_count += 1
            data = _read_json(path)
            event = str(data.get("event", "unknown_event"))
            event_counts[event] += 1
    largest = [
        {"event": event, "count": count}
        for event, count in event_counts.most_common(10)
    ]
    return {
        "audit_event_count": file_count,
        "largest_audit_event_categories": largest,
        "repeated_report_generation_events": [
            item for item in largest if "report" in item["event"] or "check" in item["event"]
        ],
    }


def collect_report_inventory(root: Path | str) -> dict[str, Any]:
    """Count generated reports and web pipeline report files."""
    root_path = Path(root)
    views_dir = root_path / "views"
    json_reports: list[str] = []
    md_reports: list[str] = []
    web_reports: list[str] = []
    if views_dir.exists():
        for path in sorted(views_dir.glob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root_path).as_posix()
            if path.suffix == ".json":
                json_reports.append(relative)
            elif path.suffix == ".md":
                md_reports.append(relative)
            if path.name.startswith("web_") and "report" in path.name:
                web_reports.append(relative)
    return {
        "report_count": len(json_reports) + len(md_reports),
        "json_report_count": len(json_reports),
        "markdown_report_count": len(md_reports),
        "web_pipeline_report_count": len(web_reports),
        "web_pipeline_reports": web_reports,
    }


def detect_expensive_test_patterns(root: Path | str) -> list[dict[str, Any]]:
    """Warn about unit tests that appear to invoke heavy check orchestration."""
    root_path = Path(root)
    tests_dir = root_path / "tests"
    if not tests_dir.exists():
        return []
    patterns = (
        ("unittest discover", "full test discovery reference inside tests"),
        ("check_profiles release", "release profile CLI reference inside tests"),
        ("run_release_checks(", "release profile function call inside tests"),
        ("mvp_toolkit run-checks", "MVP toolkit full-check CLI reference inside tests"),
        ("run_core_checks(", "MVP toolkit full-check function call inside tests"),
        ("replay_audit(", "Audit Replay function call inside tests"),
        ("run_mvp_release_check(", "MVP release check function call inside tests"),
        ("run_web_v0_2_release_check(", "web v0.2 release check function call inside tests"),
    )
    warnings: list[dict[str, Any]] = []
    for path in sorted(tests_dir.glob("test*.py")):
        text = _read_text(path)
        for pattern, message in patterns:
            count = text.count(pattern)
            if count:
                warnings.append(
                    {
                        "path": path.relative_to(root_path).as_posix(),
                        "pattern": pattern,
                        "count": count,
                        "message": message,
                    }
                )
    return warnings


def write_test_runtime_profile_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write runtime profile reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "test_runtime_profile_report",
                "audited_object_type": "Test Runtime Profile Report",
                "event": "test_runtime_profile_report_generated",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "audit_event_count": report_data["audit_event_count"],
                    "report_count": report_data["report_count"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "test_runtime_profiler",
                "reason": "Runtime profile report was generated without changing knowledge stores or audit history.",
                "ordering_information": ordering,
                "component": "test_runtime_profiler",
            },
        )
    except AuditRecorderError as error:
        raise TestRuntimeProfilerError(str(error)) from error
    return report_data


def run_test_runtime_profile(root: Path | str) -> dict[str, Any]:
    """Collect and write the runtime profile report."""
    return write_test_runtime_profile_report(root, collect_test_runtime_summary(root))


def _latest_known_full_runtime(root: Path) -> str:
    candidates = (
        root / "docs" / "test_runtime_optimization_v2.md",
        root / "docs" / "test_runtime_and_audit_hygiene.md",
    )
    for path in candidates:
        text = _read_text(path)
        for line in text.splitlines():
            lowered = line.lower()
            if "full" in lowered and "runtime" in lowered and any(char.isdigit() for char in line):
                return line.strip("- ").strip()
    return ""


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Test Runtime Profile Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: test runtime profiler",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- audit_event_count: {report['audit_event_count']}",
        f"- report_count: {report['report_count']}",
        f"- expensive_pattern_warning_count: {len(report['expensive_pattern_warnings'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Recommended Daily Commands",
    ]
    lines.extend(f"- `{command}`" for command in report["recommended_daily_commands"])
    lines.append("")
    lines.append("## Recommended Step Acceptance Commands")
    lines.extend(f"- `{command}`" for command in report["recommended_step_acceptance_commands"])
    lines.append("")
    lines.append("## Recommended Release Commands")
    lines.extend(f"- `{command}`" for command in report["recommended_release_commands"])
    lines.append("")
    lines.append("## Warnings")
    if report["warnings"]:
        for warning in report["warnings"]:
            if isinstance(warning, Mapping):
                lines.append(f"- {warning.get('path', 'repo')}: {warning.get('message', 'warning')}")
            else:
                lines.append(f"- {warning}")
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_test_runtime_profile_report_generated_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect Evidence BOM MVP test runtime and audit growth.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    profile_parser = subparsers.add_parser("profile")
    profile_parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)

    if args.command == "profile":
        result = run_test_runtime_profile(args.root)
    else:  # pragma: no cover - argparse prevents this path.
        parser.exit(1, "unknown command\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
