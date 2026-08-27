"""Fixture registry and structure validation for Evidence BOM regression packets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


REQUIRED_FIXTURE_FILES = (
    "target.md",
    "expected_checks.md",
    "expected_negative_checks.md",
    "manual_notes.md",
)
SOURCE_DIR = "sources"
NON_KNOWLEDGE_FIXTURE_PREFIXES = ("live_search_provider_contract_",)


class FixtureRegistryError(ValueError):
    """Raised when fixture registry operations cannot complete."""


def list_fixtures(root: Path | str) -> list[str]:
    """List Evidence BOM fixture ids from directories under fixtures/."""
    fixtures_dir = Path(root) / "fixtures"
    if not fixtures_dir.exists():
        return []
    return sorted(
        path.name
        for path in fixtures_dir.iterdir()
        if path.is_dir()
        and not path.name.startswith(NON_KNOWLEDGE_FIXTURE_PREFIXES)
    )


def validate_fixture_structure(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Validate required fixture scaffolding without requiring generated stores."""
    _validate_fixture_id(fixture_id)
    root_path = Path(root)
    fixture_dir = root_path / "fixtures" / fixture_id
    violations = []

    if not fixture_dir.is_dir():
        violations.append(_violation("fixture_dir", f"Fixture directory is missing: {fixture_id}."))
        return _report(fixture_id, fixture_dir, violations, source_files=[])

    for filename in REQUIRED_FIXTURE_FILES:
        if not (fixture_dir / filename).is_file():
            violations.append(_violation(filename, f"Required fixture file is missing: {filename}."))

    sources_dir = fixture_dir / SOURCE_DIR
    source_files: list[str] = []
    if not sources_dir.is_dir():
        violations.append(_violation(SOURCE_DIR, "Fixture sources directory is missing."))
    else:
        source_files = [
            path.relative_to(fixture_dir).as_posix()
            for path in sorted(sources_dir.iterdir())
            if path.is_file() and path.name != ".gitkeep"
        ]
        if not source_files:
            violations.append(_violation(SOURCE_DIR, "Fixture must include at least one source file."))

    return _report(fixture_id, fixture_dir, violations, source_files=source_files)


def validate_all_fixture_structures(root: Path | str) -> dict[str, Any]:
    """Validate every fixture directory under fixtures/."""
    fixture_ids = list_fixtures(root)
    fixture_reports = [validate_fixture_structure(root, fixture_id) for fixture_id in fixture_ids]
    violation_count = sum(report["violation_count"] for report in fixture_reports)
    passed = all(report["passed"] for report in fixture_reports)
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_count": len(fixture_reports),
        "violation_count": violation_count,
        "fixtures": fixture_reports,
        "requires_gold_bom": False,
        "requires_generated_stores": False,
    }


def read_fixture_metadata(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Read lightweight fixture metadata from required markdown files."""
    report = validate_fixture_structure(root, fixture_id)
    if not report["passed"]:
        raise FixtureRegistryError("fixture structure is invalid")

    fixture_dir = Path(root) / "fixtures" / fixture_id
    metadata = {
        "fixture_id": fixture_id,
        "fixture_path": fixture_dir.as_posix(),
        "source_files": report["source_files"],
        "has_complete_gold_bom": False,
        "requires_generated_stores": False,
    }
    for filename in REQUIRED_FIXTURE_FILES:
        metadata[filename] = _first_heading_or_title(fixture_dir / filename)
    return metadata


def _report(
    fixture_id: str,
    fixture_dir: Path,
    violations: list[dict[str, Any]],
    source_files: list[str],
) -> dict[str, Any]:
    passed = not violations
    return {
        "fixture_id": fixture_id,
        "fixture_path": fixture_dir.as_posix(),
        "status": "passed" if passed else "failed",
        "passed": passed,
        "violation_count": len(violations),
        "violations": violations,
        "source_files": source_files,
        "requires_gold_bom": False,
        "requires_generated_stores": False,
    }


def _violation(path: str, message: str) -> dict[str, Any]:
    return {
        "path": path,
        "message": message,
        "blocking": True,
    }


def _first_heading_or_title(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
        if stripped:
            return stripped
    return ""


def _validate_fixture_id(fixture_id: Any) -> None:
    if not isinstance(fixture_id, str) or not fixture_id:
        raise FixtureRegistryError("fixture_id must be a non-empty string")
    if fixture_id in {".", ".."}:
        raise FixtureRegistryError("fixture_id cannot be a path segment")
    if "/" in fixture_id or "\\" in fixture_id:
        raise FixtureRegistryError("fixture_id cannot contain path separators")
    if fixture_id.startswith("."):
        raise FixtureRegistryError("fixture_id cannot be hidden path syntax")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List and validate fixture structures.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list-fixtures")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-fixtures")
    validate_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "list-fixtures":
            result: Mapping[str, Any] | list[str] = list_fixtures(args.root)
        else:
            result = validate_all_fixture_structures(args.root)
    except FixtureRegistryError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    if isinstance(result, Mapping):
        return 0 if result.get("passed", True) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
