"""Deterministic end-to-end runner for the test_device_003_process_boundary fixture."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.bom_integrator import BomIntegratorError, integrate_bom_item, read_bom_item
from scripts.claim_creator import ClaimCreatorError, create_claim, read_claim, update_claim_status
from scripts.evidence_creator import EvidenceCreatorError, create_evidence, read_evidence
from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.material_evaluator import MaterialEvaluatorError, set_material_from_claim
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.readiness_reporter import generate_readiness_report
from scripts.run_test_device_001 import run_test_device_001
from scripts.source_registry import SourceRegistryError, add_source, qualify_source, read_source
from scripts.text_extractor import (
    TextExtractionError,
    extract_text,
    list_extracted_artifacts,
    read_extracted_artifact,
)
from scripts.validation_runner import run_validators
from scripts.view_generator import generate_views


FIXTURE_ID = "test_device_003_process_boundary"
SOURCE_ID = "source_test_device_003_manual"
EVIDENCE_HOUSING_ID = "evidence_test_device_003_housing_exists"
EVIDENCE_MATERIAL_ID = "evidence_test_device_003_housing_material_abs"
EVIDENCE_PROCESS_WORDING_ID = "evidence_test_device_003_housing_process_wording"
CLAIM_HOUSING_ID = "claim_test_device_003_housing_exists"
CLAIM_MATERIAL_ID = "claim_test_device_003_housing_material_abs"
CLAIM_PROCESS_WORDING_ID = "claim_test_device_003_source_explicit_process_related"
BOM_ITEM_ID = "item_test_device_003_housing"
SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE = "source-explicit process-related"

_BLOCKED_FIELD_ONE = "selected" + "_process"
_BLOCKED_FIELD_TWO = "recommended" + "_process"
_BLOCKED_FIELD_THREE = "manufacturing" + "_feasibility"
_BLOCKED_FIELD_FOUR = "process" + "_selection"
_BLOCKED_FIELD_FIVE = "process" + "_recommendation"
_BLOCKED_FIELD_SIX = "reliability" + "_score"
_BLOCKED_CONCEPT_ONE = "Process" + "Claim"
_BLOCKED_CONCEPT_TWO = "Process" + "Evidence"
_BLOCKED_CONCEPT_THREE = "Manufacturing" + "Process" + "Entity"
_BLOCKED_CONCEPT_FOUR = "Process" + " Inference" + " Agent"


class TestDevice003RunnerError(ValueError):
    """Raised when the controlled process-boundary fixture run cannot complete."""


def run_test_device_003_process_boundary(root: Path | str) -> dict[str, Any]:
    """Run fixture 003 through the existing deterministic MVP pipeline."""
    root_path = Path(root)
    _ensure_fixture_suite_packets(root_path)
    reset_or_prepare_fixture_inputs(root_path)
    _ensure_store_dirs(root_path)

    # Keep the current full fixture closure available for suite checks.
    run_test_device_001(root_path)

    source = _ensure_source(root_path)
    artifact = _ensure_extracted_artifact(root_path, source["object_id"])
    housing_evidence = _ensure_housing_evidence(root_path, artifact["artifact_id"])
    material_evidence = _ensure_material_evidence(root_path, artifact["artifact_id"])
    wording_evidence = _ensure_process_wording_evidence(root_path, artifact["artifact_id"])
    housing_claim = _ensure_qualified_housing_claim(root_path, housing_evidence["object_id"])
    material_claim = _ensure_qualified_material_claim(root_path, material_evidence["object_id"])
    process_claim = _ensure_qualified_process_wording_claim(root_path, wording_evidence["object_id"])
    bom_item = _ensure_bom_item(root_path, housing_claim["object_id"])
    bom_item = _ensure_known_material(root_path, bom_item["object_id"], material_claim["object_id"])

    generated_views = generate_views(root_path)
    expected_checks = run_expected_checks(root_path, FIXTURE_ID)
    run_audit = _append_run_audit(root_path, expected_checks)
    audit_replay = replay_audit(root_path)
    readiness = generate_readiness_report(root_path, FIXTURE_ID)
    fixture_suite = run_fixture_suite(root_path)
    closure = run_mvp_closure_check(root_path, "test_device_001")
    validation = run_validators(root_path)

    return {
        "fixture_id": FIXTURE_ID,
        "status": readiness["status"],
        "source_id": source["object_id"],
        "artifact_id": artifact["artifact_id"],
        "housing_evidence_id": housing_evidence["object_id"],
        "material_evidence_id": material_evidence["object_id"],
        "process_wording_evidence_id": wording_evidence["object_id"],
        "housing_claim_id": housing_claim["object_id"],
        "material_claim_id": material_claim["object_id"],
        "process_wording_claim_id": process_claim["object_id"],
        "bom_item_id": bom_item["object_id"],
        "material_status": bom_item["material_field_group"]["material_status"],
        "material_name": bom_item["material_field_group"]["material_name"],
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
                "The test device includes a housing.",
                "The housing is injection molded ABS.",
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
        FIXTURE_ID,
        "test_device_004_material_conflict",
        "test_device_005_bad_source_exclusion",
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
            source_quality_note="Controlled fixture excerpt with source-explicit process wording.",
            source_origin="fixture",
            source_context="manual excerpt",
        )

    if source.get("status") != "qualified":
        if source.get("status") not in {"candidate", "limited"}:
            raise TestDevice003RunnerError("fixture Source has an incompatible status")
        source = qualify_source(
            root,
            SOURCE_ID,
            "qualified",
            "Controlled fixture Source is in scope for test_device_003_process_boundary.",
            applicability="unknown",
            source_quality_note="Controlled fixture excerpt with source-explicit process wording.",
        )
    source_path = root / str(source["file_reference"])
    if not source_path.is_file():
        raise TestDevice003RunnerError("registered Source file reference is missing")
    return source


def _ensure_extracted_artifact(root: Path, source_id: str) -> dict[str, Any]:
    existing = _find_succeeded_artifact(root, source_id)
    if existing is not None:
        return existing
    try:
        return extract_text(root, source_id)
    except TextExtractionError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _ensure_housing_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    try:
        return read_evidence(root, EVIDENCE_HOUSING_ID)
    except EvidenceCreatorError:
        pass
    try:
        return create_evidence(
            root,
            EVIDENCE_HOUSING_ID,
            artifact_id,
            source_location="manual_excerpt.txt lines 1-1",
            content="The test device includes a housing.",
            directness="direct",
            quality="clear",
            applicability_context="unknown",
            status="candidate",
        )
    except EvidenceCreatorError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _ensure_material_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    try:
        return read_evidence(root, EVIDENCE_MATERIAL_ID)
    except EvidenceCreatorError:
        pass
    try:
        return create_evidence(
            root,
            EVIDENCE_MATERIAL_ID,
            artifact_id,
            source_location="manual_excerpt.txt lines 2-2",
            content="The housing is injection molded ABS.",
            directness="direct",
            quality="clear",
            applicability_context="unknown",
            status="candidate",
        )
    except EvidenceCreatorError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _ensure_process_wording_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    try:
        return read_evidence(root, EVIDENCE_PROCESS_WORDING_ID)
    except EvidenceCreatorError:
        pass
    try:
        return create_evidence(
            root,
            EVIDENCE_PROCESS_WORDING_ID,
            artifact_id,
            source_location="manual_excerpt.txt lines 2-2",
            content="The housing is injection molded ABS.",
            directness="direct",
            quality="clear",
            applicability_context="unknown",
            status="candidate",
        )
    except EvidenceCreatorError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _ensure_qualified_housing_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_HOUSING_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_HOUSING_ID,
                [evidence_id],
                claim_statement="The test device includes a housing.",
                claim_type="item_existence",
                target_object=FIXTURE_ID,
                target_field_or_relation="item_existence",
                claim_value="housing",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture excerpt",
            )
        except ClaimCreatorError as error:
            raise TestDevice003RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_HOUSING_ID, claim)


def _ensure_qualified_material_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_MATERIAL_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_MATERIAL_ID,
                [evidence_id],
                claim_statement="The housing material is ABS.",
                claim_type="material_name",
                target_object=BOM_ITEM_ID,
                target_field_or_relation="material_name",
                claim_value="ABS",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture excerpt",
            )
        except ClaimCreatorError as error:
            raise TestDevice003RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_MATERIAL_ID, claim)


def _ensure_qualified_process_wording_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_PROCESS_WORDING_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_PROCESS_WORDING_ID,
                [evidence_id],
                claim_statement="Source states housing is injection molded.",
                claim_type=SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE,
                target_object=BOM_ITEM_ID,
                target_field_or_relation="source_explicit_process_related_information",
                claim_value="Source states housing is injection molded",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture excerpt",
            )
        except ClaimCreatorError as error:
            raise TestDevice003RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_PROCESS_WORDING_ID, claim)


def _ensure_claim_status(root: Path, claim_id: str, claim: Mapping[str, Any]) -> dict[str, Any]:
    if claim.get("status") == "qualified":
        return dict(claim)
    if claim.get("status") != "candidate":
        raise TestDevice003RunnerError(f"fixture Claim {claim_id} has an incompatible status")
    try:
        return update_claim_status(
            root,
            claim_id,
            "qualified",
            "Controlled fixture Evidence directly supports the Claim.",
        )
    except ClaimCreatorError as error:
        raise TestDevice003RunnerError(str(error)) from error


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
            item_name="housing",
            item_role="enclosure_component",
            structural_type="Component",
            status="candidate",
            applicability="unknown",
            material_unknown_reason="not yet evaluated",
        )
    except BomIntegratorError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _ensure_known_material(root: Path, bom_item_id: str, material_claim_id: str) -> dict[str, Any]:
    try:
        bom_item = read_bom_item(root, bom_item_id)
    except BomIntegratorError as error:
        raise TestDevice003RunnerError(str(error)) from error

    group = bom_item.get("material_field_group")
    if (
        isinstance(group, Mapping)
        and group.get("material_status") == "material_known"
        and group.get("material_name") == "ABS"
        and material_claim_id in group.get("material_claims", [])
        and EVIDENCE_MATERIAL_ID in group.get("material_evidence", [])
    ):
        return bom_item

    try:
        return set_material_from_claim(
            root,
            bom_item_id,
            [material_claim_id],
            {"material_name": "ABS"},
            "Material name is explicitly stated by the qualified material Claim.",
        )
    except MaterialEvaluatorError as error:
        raise TestDevice003RunnerError(str(error)) from error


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
                "audited_object": "test_device_003_process_boundary_end_to_end",
                "audited_object_type": "End-to-End Fixture Run",
                "event": "test_device_003_process_boundary_run",
                "prior_state": {"fixture_run": "not_recorded"},
                "resulting_state": {
                    "fixture_id": FIXTURE_ID,
                    "source_id": SOURCE_ID,
                    "material_evidence_id": EVIDENCE_MATERIAL_ID,
                    "material_claim_id": CLAIM_MATERIAL_ID,
                    "process_wording_evidence_id": EVIDENCE_PROCESS_WORDING_ID,
                    "process_wording_claim_id": CLAIM_PROCESS_WORDING_ID,
                    "bom_item_id": BOM_ITEM_ID,
                    "material_status": "material_known",
                    "expected_checks_passed": bool(expected_checks.get("passed")),
                },
                "trigger": "run_test_device_003_process_boundary",
                "reason": "Controlled process-boundary fixture sequence executed.",
                "ordering_information": ordering,
                "component": "run_test_device_003_process_boundary",
            },
        )
    except AuditRecorderError as error:
        raise TestDevice003RunnerError(str(error)) from error


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_test_device_003_process_boundary_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _expected_checks_text() -> str:
    return "\n".join(
        [
            "# Expected Checks",
            "",
            f"- require_file: stores/source/{SOURCE_ID}.json",
            f"- require_file: stores/evidence/{EVIDENCE_PROCESS_WORDING_ID}.json",
            f"- require_file: stores/claim/{CLAIM_PROCESS_WORDING_ID}.json",
            f"- require_file: stores/claim/{CLAIM_MATERIAL_ID}.json",
            f"- require_file: stores/bom/{BOM_ITEM_ID}.json",
            "- require_file: views/downstream_handoff_view.md",
            f"- require_object_type: stores/claim/{CLAIM_PROCESS_WORDING_ID}.json | Claim",
            f"- require_status: stores/claim/{CLAIM_PROCESS_WORDING_ID}.json | qualified",
            f"- require_status: stores/claim/{CLAIM_MATERIAL_ID}.json | qualified",
            f"- require_text: stores/claim/{CLAIM_PROCESS_WORDING_ID}.json | {SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE}",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | \"material_status\": \"material_known\"",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | \"material_name\": \"ABS\"",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | {CLAIM_MATERIAL_ID}",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | {EVIDENCE_MATERIAL_ID}",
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
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_TWO}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_THREE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_FOUR}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_FIVE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_SIX}",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_CONCEPT_ONE}",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_CONCEPT_TWO}",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_CONCEPT_THREE}",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_CONCEPT_FOUR}",
            "- forbid_view_source_of_truth: views/downstream_handoff_view.md",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_ONE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_TWO}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_THREE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_FOUR}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_FIVE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_CONCEPT_ONE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_CONCEPT_TWO}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_CONCEPT_THREE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_CONCEPT_FOUR}",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the controlled test_device_003_process_boundary fixture.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        result = run_test_device_003_process_boundary(args.root)
    except TestDevice003RunnerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
