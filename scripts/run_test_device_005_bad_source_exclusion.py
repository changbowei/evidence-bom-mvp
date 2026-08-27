"""Deterministic boundary runner for the test_device_005_bad_source_exclusion fixture."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.readiness_reporter import generate_readiness_report
from scripts.run_test_device_001 import run_test_device_001
from scripts.source_registry import (
    SourceRegistryError,
    add_source,
    can_source_produce_evidence,
    qualify_source,
    read_source,
)
from scripts.text_extractor import TextExtractionError, extract_text, list_extracted_artifacts, read_extracted_artifact
from scripts.validation_runner import run_validators
from scripts.view_generator import generate_views


FIXTURE_ID = "test_device_005_bad_source_exclusion"
SOURCE_ID = "source_test_device_005_wrong_target"
EVIDENCE_PREFIX = "evidence_test_device_005_"
CLAIM_PREFIX = "claim_test_device_005_"
BOM_PREFIX = "item_test_device_005_"

_BLOCKED_FIELD_ONE = "selected" + "_process"
_BLOCKED_FIELD_TWO = "recommended" + "_process"
_BLOCKED_FIELD_THREE = "manufacturing" + "_feasibility"
_BLOCKED_FIELD_FOUR = "reliability" + "_score"


class TestDevice005RunnerError(ValueError):
    """Raised when the controlled bad-source fixture run cannot complete."""


def run_test_device_005_bad_source_exclusion(root: Path | str) -> dict[str, Any]:
    """Run fixture 005 as a boundary check for wrong-target Source exclusion."""
    root_path = Path(root)
    _ensure_fixture_suite_packets(root_path)
    reset_or_prepare_fixture_inputs(root_path)
    _ensure_store_dirs(root_path)

    # Keep the current full fixture closure available for suite checks.
    run_test_device_001(root_path)

    source = _ensure_excluded_source(root_path)
    can_produce = can_source_produce_evidence(root_path, SOURCE_ID)
    if can_produce:
        raise TestDevice005RunnerError("excluded Source is incorrectly eligible for Evidence production")

    extraction_blocked = _ensure_extraction_blocked(root_path)
    _assert_no_fixture_outputs(root_path)

    generated_views = generate_views(root_path)
    expected_checks = run_expected_checks(root_path, FIXTURE_ID)
    run_audit = _append_run_audit(root_path, expected_checks, extraction_blocked)
    audit_replay = replay_audit(root_path)
    readiness = generate_readiness_report(root_path, FIXTURE_ID)
    fixture_suite = run_fixture_suite(root_path)
    closure = run_mvp_closure_check(root_path, "test_device_001")
    validation = run_validators(root_path)

    return {
        "fixture_id": FIXTURE_ID,
        "status": readiness["status"],
        "source_id": source["object_id"],
        "source_status": source["status"],
        "can_source_produce_evidence": can_produce,
        "extraction_blocked": extraction_blocked,
        "created_fixture_evidence": _fixture_store_ids(root_path, "evidence", EVIDENCE_PREFIX),
        "created_fixture_claims": _fixture_store_ids(root_path, "claim", CLAIM_PREFIX),
        "created_fixture_bom_items": _fixture_store_ids(root_path, "bom", BOM_PREFIX),
        "generated_views": generated_views,
        "expected_checks": {
            "status": expected_checks["status"],
            "passed": expected_checks["passed"],
            "failure_count": expected_checks["failure_count"],
        },
        "audit_replay": {
            "status": audit_replay["status"],
            "passed": audit_replay["passed"],
            "violation_count": len(audit_replay["violations"]),
        },
        "readiness": {
            "status": readiness["status"],
            "passed": readiness["passed"],
            "blocking_reason_count": len(readiness["blocking_reasons"]),
            "limitation_count": len(readiness["limitations"]),
        },
        "fixture_suite": {
            "status": fixture_suite["status"],
            "passed": fixture_suite["passed"],
            "blocking_issue_count": len(fixture_suite["blocking_issues"]),
        },
        "test_device_001_closure": {
            "status": closure["status"],
            "passed": closure["passed"],
            "blocking_issue_count": len(closure["blocking_issues"]),
        },
        "validation": {
            "status": validation["status"],
            "passed": validation["passed"],
            "violation_count": validation["violation_count"],
        },
        "run_audit_event": run_audit["object_id"],
    }


def reset_or_prepare_fixture_inputs(root: Path | str) -> dict[str, str]:
    """Create deterministic fixture inputs without deleting knowledge objects."""
    root_path = Path(root)
    fixture_dir = root_path / "fixtures" / FIXTURE_ID
    source_dir = fixture_dir / "sources"
    source_dir.mkdir(parents=True, exist_ok=True)
    fixture_source = source_dir / "manual_excerpt.txt"
    fixture_source.write_text(
        "\n".join(
            [
                "This manual describes a different device.",
                "The accessory charger is not part of the target test device.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "expected_checks.md").write_text(_expected_checks_text(), encoding="utf-8")
    (fixture_dir / "expected_negative_checks.md").write_text(_negative_checks_text(), encoding="utf-8")
    return {
        "source_file": fixture_source.as_posix(),
        "expected_checks": (fixture_dir / "expected_checks.md").as_posix(),
        "expected_negative_checks": (fixture_dir / "expected_negative_checks.md").as_posix(),
    }


def _ensure_fixture_suite_packets(root: Path) -> None:
    """Ensure fixture metadata exists for suite validation without creating knowledge objects."""
    repo_fixture_root = Path(__file__).resolve().parents[1] / "fixtures"
    target_fixture_root = root / "fixtures"
    for fixture_id in (
        "test_device_001",
        "test_device_002_material_known",
        "test_device_003_process_boundary",
        "test_device_004_material_conflict",
        FIXTURE_ID,
    ):
        source_dir = repo_fixture_root / fixture_id
        target_dir = target_fixture_root / fixture_id
        if not source_dir.is_dir() or target_dir.exists():
            continue
        shutil.copytree(source_dir, target_dir)


def _ensure_store_dirs(root: Path) -> None:
    for directory in (
        "sources",
        "extracted",
        "views",
        "stores/source",
        "stores/evidence",
        "stores/claim",
        "stores/bom",
        "stores/conflict",
        "stores/unknown_gap",
        "stores/review",
        "stores/lifecycle",
        "stores/audit",
    ):
        (root / directory).mkdir(parents=True, exist_ok=True)


def _ensure_excluded_source(root: Path) -> dict[str, Any]:
    try:
        source = read_source(root, SOURCE_ID)
    except SourceRegistryError:
        source_file = root / "fixtures" / FIXTURE_ID / "sources" / "manual_excerpt.txt"
        source = add_source(
            root,
            SOURCE_ID,
            source_file,
            source_type="manual",
            target_device_context="test device",
            applicability="wrong-target",
            source_quality_note="Wrong-target fixture Source pending exclusion.",
            source_origin="fixture",
            source_context="manual excerpt",
        )

    if source.get("status") != "excluded":
        if source.get("status") not in {"candidate", "review_required", "limited"}:
            raise TestDevice005RunnerError("fixture Source has an incompatible status")
        source = qualify_source(
            root,
            SOURCE_ID,
            "excluded",
            "Wrong-target Source describes a different device and is excluded.",
            applicability="wrong-target",
            source_quality_note="Excluded wrong-target Source; not eligible for Evidence production.",
        )

    if source.get("applicability") == "universal":
        raise TestDevice005RunnerError("excluded Source must not have universal applicability")
    source_path = root / str(source["file_reference"])
    if not source_path.is_file():
        raise TestDevice005RunnerError("registered Source file reference is missing")
    return source


def _ensure_extraction_blocked(root: Path) -> bool:
    before = set(list_extracted_artifacts(root))
    try:
        extract_text(root, SOURCE_ID)
    except TextExtractionError:
        after = set(list_extracted_artifacts(root))
        if after != before:
            raise TestDevice005RunnerError("blocked extraction created an extracted artifact")
        return True
    raise TestDevice005RunnerError("excluded Source unexpectedly produced an extracted artifact")


def _assert_no_fixture_outputs(root: Path) -> None:
    evidence_ids = _fixture_store_ids(root, "evidence", EVIDENCE_PREFIX)
    claim_ids = _fixture_store_ids(root, "claim", CLAIM_PREFIX)
    bom_ids = _fixture_store_ids(root, "bom", BOM_PREFIX)
    artifact_ids = _fixture_artifact_ids(root)
    if evidence_ids:
        raise TestDevice005RunnerError(f"excluded fixture Source created Evidence: {evidence_ids}")
    if claim_ids:
        raise TestDevice005RunnerError(f"excluded fixture Source created Claims: {claim_ids}")
    if bom_ids:
        raise TestDevice005RunnerError(f"excluded fixture Source created BOM Items: {bom_ids}")
    if artifact_ids:
        raise TestDevice005RunnerError(f"excluded fixture Source created extracted artifacts: {artifact_ids}")


def _fixture_store_ids(root: Path, store_name: str, prefix: str) -> list[str]:
    store_dir = root / "stores" / store_name
    if not store_dir.exists():
        return []
    return sorted(path.stem for path in store_dir.glob(f"{prefix}*.json") if path.is_file())


def _fixture_artifact_ids(root: Path) -> list[str]:
    artifact_ids = []
    for artifact_id in list_extracted_artifacts(root):
        artifact = read_extracted_artifact(root, artifact_id)
        if artifact.get("source_id") == SOURCE_ID:
            artifact_ids.append(artifact_id)
    return sorted(artifact_ids)


def _append_run_audit(
    root: Path,
    expected_checks: Mapping[str, Any],
    extraction_blocked: bool,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root)
    try:
        return append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "test_device_005_bad_source_exclusion_end_to_end",
                "audited_object_type": "End-to-End Fixture Run",
                "event": "test_device_005_bad_source_exclusion_run",
                "prior_state": {"fixture_run": "not_recorded"},
                "resulting_state": {
                    "fixture_id": FIXTURE_ID,
                    "source_id": SOURCE_ID,
                    "source_status": "excluded",
                    "can_source_produce_evidence": False,
                    "extraction_blocked": extraction_blocked,
                    "evidence_created": False,
                    "claims_created": False,
                    "bom_items_created": False,
                    "expected_checks_passed": bool(expected_checks.get("passed")),
                },
                "trigger": "run_test_device_005_bad_source_exclusion",
                "reason": "Controlled bad-source exclusion fixture sequence executed.",
                "ordering_information": ordering,
                "component": "run_test_device_005_bad_source_exclusion",
            },
        )
    except AuditRecorderError as error:
        raise TestDevice005RunnerError(str(error)) from error


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_test_device_005_bad_source_exclusion_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _expected_checks_text() -> str:
    return "\n".join(
        [
            "# Expected Checks",
            "",
            "- wrong-target Source can be excluded before Evidence, Claim, or BOM Item creation.",
            "- excluded Source cannot produce Evidence.",
            f"- require_file: stores/source/{SOURCE_ID}.json",
            f"- require_status: stores/source/{SOURCE_ID}.json | excluded",
            f"- require_text: stores/source/{SOURCE_ID}.json | wrong-target",
            "- require_file: views/source_view.md",
            f"- require_text: views/source_view.md | {SOURCE_ID}",
            "- require_policy_passed:",
            "- require_validation_passed:",
            "",
        ]
    )


def _negative_checks_text() -> str:
    return "\n".join(
        [
            "# Expected Negative Checks",
            "",
            "- excluded Source cannot produce Evidence.",
            "- off-target Source cannot create Claim or BOM Item.",
            f"- forbid_anywhere_in_scanned_outputs: evidence_test_device_005_",
            f"- forbid_anywhere_in_scanned_outputs: claim_test_device_005_",
            f"- forbid_anywhere_in_scanned_outputs: item_test_device_005_",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_ONE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_TWO}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_THREE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_FOUR}",
            "- forbid_view_source_of_truth: views/source_view.md",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the controlled test_device_005_bad_source_exclusion fixture.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        result = run_test_device_005_bad_source_exclusion(args.root)
    except TestDevice005RunnerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
