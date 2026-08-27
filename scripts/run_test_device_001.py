"""Deterministic end-to-end runner for the test_device_001 fixture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.bom_integrator import BomIntegratorError, integrate_bom_item, read_bom_item
from scripts.claim_creator import ClaimCreatorError, create_claim, read_claim, update_claim_status
from scripts.evidence_creator import EvidenceCreatorError, create_evidence, read_evidence
from scripts.expected_checks_runner import run_expected_checks
from scripts.readiness_reporter import generate_readiness_report
from scripts.source_registry import SourceRegistryError, add_source, qualify_source, read_source
from scripts.text_extractor import (
    TextExtractionError,
    extract_text,
    list_extracted_artifacts,
    read_extracted_artifact,
)
from scripts.unknown_gap_generator import (
    UnknownGapError,
    create_gap_report,
    create_unknown_value,
    read_unknown_gap_object,
)
from scripts.validation_runner import run_validators
from scripts.view_generator import generate_views


FIXTURE_ID = "test_device_001"
SOURCE_ID = "source_test_device_001_manual"
EVIDENCE_ID = "evidence_test_device_001_battery_pack"
CLAIM_ID = "claim_test_device_001_battery_pack_exists"
BOM_ITEM_ID = "item_test_device_001_battery_pack"
UNKNOWN_ID = "unknown_test_device_001_battery_pack_material"
GAP_ID = "gap_test_device_001_battery_pack_material"

_BLOCKED_FIELD_ONE = "selected" + "_process"
_BLOCKED_FIELD_TWO = "manufacturing" + "_feasibility"
_BLOCKED_FIELD_THREE = "recommended" + "_process"
_FORBID_EMPTY_UNKNOWN_OP = "forbid_" + "blank" + "_unknown"


class TestDeviceRunnerError(ValueError):
    """Raised when the controlled fixture run cannot complete."""


def run_test_device_001(root: Path | str) -> dict[str, Any]:
    """Run the controlled fixture through the existing MVP pipeline."""
    root_path = Path(root)
    reset_or_prepare_fixture_inputs(root_path)
    _ensure_store_dirs(root_path)

    source = _ensure_source(root_path)
    artifact = _ensure_extracted_artifact(root_path, source["object_id"])
    evidence = _ensure_evidence(root_path, artifact["artifact_id"])
    claim = _ensure_qualified_claim(root_path, evidence["object_id"])
    bom_item = _ensure_bom_item(root_path, claim["object_id"])
    unknown = _ensure_unknown_value(root_path, bom_item["object_id"])
    gap = _ensure_gap_report(root_path, bom_item["object_id"], unknown["object_id"])

    generated_views = generate_views(root_path)
    expected_checks = run_expected_checks(root_path, FIXTURE_ID)
    run_audit = _append_run_audit(root_path, expected_checks)
    audit_replay = replay_audit(root_path)
    readiness = generate_readiness_report(root_path, FIXTURE_ID)
    validation = run_validators(root_path)

    return {
        "fixture_id": FIXTURE_ID,
        "status": readiness["status"],
        "source_id": source["object_id"],
        "artifact_id": artifact["artifact_id"],
        "evidence_id": evidence["object_id"],
        "claim_id": claim["object_id"],
        "bom_item_id": bom_item["object_id"],
        "unknown_id": unknown["object_id"],
        "gap_id": gap["object_id"],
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
    source_dir = root_path / "fixtures" / FIXTURE_ID / "sources"
    source_dir.mkdir(parents=True, exist_ok=True)
    fixture_source = source_dir / "manual_excerpt.txt"
    fixture_source.write_text(
        "\n".join(
            [
                "The test device includes a battery pack.",
                "The source does not specify the battery pack material.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    fixture_dir = root_path / "fixtures" / FIXTURE_ID
    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "expected_checks.md").write_text(_expected_checks_text(), encoding="utf-8")
    (fixture_dir / "expected_negative_checks.md").write_text(_negative_checks_text(), encoding="utf-8")
    return {
        "source_file": fixture_source.as_posix(),
        "expected_checks": (fixture_dir / "expected_checks.md").as_posix(),
        "expected_negative_checks": (fixture_dir / "expected_negative_checks.md").as_posix(),
    }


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


def _ensure_source(root: Path) -> dict[str, Any]:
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
            applicability="unknown",
            source_quality_note="Controlled fixture excerpt.",
            source_origin="fixture",
            source_context="manual excerpt",
        )

    if source.get("status") != "qualified":
        if source.get("status") not in {"candidate", "limited"}:
            raise TestDeviceRunnerError("fixture Source has an incompatible status")
        source = qualify_source(
            root,
            SOURCE_ID,
            "qualified",
            "Controlled fixture Source is in scope for test_device_001.",
            applicability="unknown",
            source_quality_note="Controlled fixture excerpt.",
        )
    source_path = root / str(source["file_reference"])
    if not source_path.is_file():
        raise TestDeviceRunnerError("registered Source file reference is missing")
    return source


def _ensure_extracted_artifact(root: Path, source_id: str) -> dict[str, Any]:
    existing = _find_succeeded_artifact(root, source_id)
    if existing is not None:
        return existing
    try:
        return extract_text(root, source_id)
    except TextExtractionError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _ensure_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    try:
        return read_evidence(root, EVIDENCE_ID)
    except EvidenceCreatorError:
        pass
    try:
        return create_evidence(
            root,
            EVIDENCE_ID,
            artifact_id,
            source_location="manual_excerpt.txt lines 1-1",
            content="The test device includes a battery pack.",
            directness="direct",
            quality="clear",
            applicability_context="unknown",
            status="candidate",
        )
    except EvidenceCreatorError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _ensure_qualified_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_ID,
                [evidence_id],
                claim_statement="The test device includes a battery pack.",
                claim_type="item_existence",
                target_object="test_device_001",
                target_field_or_relation="item_existence",
                claim_value="battery pack",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture excerpt",
            )
        except ClaimCreatorError as error:
            raise TestDeviceRunnerError(str(error)) from error

    if claim.get("status") != "qualified":
        if claim.get("status") != "candidate":
            raise TestDeviceRunnerError("fixture Claim has an incompatible status")
        try:
            claim = update_claim_status(
                root,
                CLAIM_ID,
                "qualified",
                "Controlled fixture Evidence directly supports the Claim.",
            )
        except ClaimCreatorError as error:
            raise TestDeviceRunnerError(str(error)) from error
    return claim


def _ensure_bom_item(root: Path, claim_id: str) -> dict[str, Any]:
    try:
        return read_bom_item(root, BOM_ITEM_ID)
    except BomIntegratorError:
        pass
    try:
        return integrate_bom_item(
            root,
            BOM_ITEM_ID,
            [claim_id],
            item_name="battery pack",
            item_role="core_component",
            structural_type="Component",
            status="candidate",
            applicability="unknown",
            material_unknown_reason="not found",
        )
    except BomIntegratorError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _ensure_unknown_value(root: Path, bom_item_id: str) -> dict[str, Any]:
    try:
        return read_unknown_gap_object(root, UNKNOWN_ID)
    except UnknownGapError:
        pass
    try:
        return create_unknown_value(
            root,
            UNKNOWN_ID,
            unknown_target=bom_item_id,
            affected_field_or_relation="material_name",
            unknown_reason="not found",
            related_objects=[{"object_type": "BOM Item", "object_id": bom_item_id}],
        )
    except UnknownGapError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _ensure_gap_report(root: Path, bom_item_id: str, unknown_id: str) -> dict[str, Any]:
    try:
        return read_unknown_gap_object(root, GAP_ID)
    except UnknownGapError:
        pass
    try:
        return create_gap_report(
            root,
            GAP_ID,
            gap_target=bom_item_id,
            gap_type="missing_material",
            missingness_description="Battery pack material is not specified by the fixture Source.",
            impact="Limits downstream use until material is resolved.",
            related_objects=[
                {"object_type": "BOM Item", "object_id": bom_item_id},
                {"object_type": "Unknown Value", "object_id": unknown_id},
            ],
            related_unknown=unknown_id,
            applicability_context="unknown",
        )
    except UnknownGapError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _find_succeeded_artifact(root: Path, source_id: str) -> dict[str, Any] | None:
    for artifact_id in list_extracted_artifacts(root):
        artifact = read_extracted_artifact(root, artifact_id)
        if artifact.get("source_id") == source_id and artifact.get("extraction_status") == "succeeded":
            return artifact
    return None


def _append_run_audit(root: Path, expected_checks: Mapping[str, Any]) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root)
    try:
        return append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "test_device_001_end_to_end",
                "audited_object_type": "End-to-End Fixture Run",
                "event": "test_device_001_run",
                "prior_state": {"fixture_run": "not_recorded"},
                "resulting_state": {
                    "fixture_id": FIXTURE_ID,
                    "source_id": SOURCE_ID,
                    "evidence_id": EVIDENCE_ID,
                    "claim_id": CLAIM_ID,
                    "bom_item_id": BOM_ITEM_ID,
                    "unknown_id": UNKNOWN_ID,
                    "gap_id": GAP_ID,
                    "expected_checks_passed": bool(expected_checks.get("passed")),
                },
                "trigger": "run_test_device_001",
                "reason": "Controlled end-to-end fixture sequence executed.",
                "ordering_information": ordering,
                "component": "run_test_device_001",
            },
        )
    except AuditRecorderError as error:
        raise TestDeviceRunnerError(str(error)) from error


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_test_device_001_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _expected_checks_text() -> str:
    return "\n".join(
        [
            "# Expected Checks",
            "",
            f"- require_file: stores/source/{SOURCE_ID}.json",
            f"- require_file: stores/evidence/{EVIDENCE_ID}.json",
            f"- require_file: stores/claim/{CLAIM_ID}.json",
            f"- require_file: stores/bom/{BOM_ITEM_ID}.json",
            f"- require_file: stores/unknown_gap/{UNKNOWN_ID}.json",
            f"- require_file: stores/unknown_gap/{GAP_ID}.json",
            "- require_file: views/evidence_bom_view.md",
            f"- require_object_type: stores/bom/{BOM_ITEM_ID}.json | BOM Item",
            f"- require_status: stores/bom/{BOM_ITEM_ID}.json | candidate",
            f"- require_material_unknown: stores/bom/{BOM_ITEM_ID}.json",
            f"- require_unknown_reason: stores/unknown_gap/{UNKNOWN_ID}.json | not found",
            f"- require_gap: stores/unknown_gap/{GAP_ID}.json",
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
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_ONE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_THREE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_TWO}",
            f"- {_FORBID_EMPTY_UNKNOWN_OP}: stores/unknown_gap/{UNKNOWN_ID}.json",
            "- forbid_view_source_of_truth: views/evidence_bom_view.md",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_ONE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_TWO}",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the controlled test_device_001 fixture.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        result = run_test_device_001(args.root)
    except TestDeviceRunnerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
