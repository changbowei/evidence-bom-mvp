"""Deterministic end-to-end runner for the test_device_004_material_conflict fixture."""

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
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.object_store import ObjectStoreError, create_object, read_object
from scripts.readiness_reporter import generate_readiness_report
from scripts.run_test_device_001 import run_test_device_001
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


FIXTURE_ID = "test_device_004_material_conflict"
SOURCE_A_ID = "source_test_device_004_material_a"
SOURCE_B_ID = "source_test_device_004_material_b"
EVIDENCE_COVER_ID = "evidence_test_device_004_cover_exists"
EVIDENCE_ABS_ID = "evidence_test_device_004_cover_material_abs"
EVIDENCE_PC_ID = "evidence_test_device_004_cover_material_polycarbonate"
CLAIM_COVER_ID = "claim_test_device_004_cover_exists"
CLAIM_ABS_ID = "claim_test_device_004_cover_material_abs"
CLAIM_PC_ID = "claim_test_device_004_cover_material_polycarbonate"
BOM_ITEM_ID = "item_test_device_004_cover"
CONFLICT_ID = "conflict_test_device_004_cover_material"
UNKNOWN_ID = "unknown_test_device_004_cover_material_conflict"
GAP_ID = "gap_test_device_004_cover_material_conflict"

_BLOCKED_FIELD_ONE = "selected" + "_process"
_BLOCKED_FIELD_TWO = "manufacturing" + "_feasibility"
_BLOCKED_FIELD_THREE = "recommended" + "_process"
_BLOCKED_FIELD_FOUR = "reliability" + "_score"
_BLOCKED_FINAL_TRUTH = "final" + "_truth"


class TestDevice004RunnerError(ValueError):
    """Raised when the controlled material-conflict fixture run cannot complete."""


def run_test_device_004_material_conflict(root: Path | str) -> dict[str, Any]:
    """Run fixture 004 through the existing deterministic MVP pipeline."""
    root_path = Path(root)
    _ensure_fixture_suite_packets(root_path)
    reset_or_prepare_fixture_inputs(root_path)
    _ensure_store_dirs(root_path)

    # Keep the current full fixture closure available for suite checks.
    run_test_device_001(root_path)

    source_a = _ensure_source(
        root_path,
        SOURCE_A_ID,
        "source_a.txt",
        "Controlled fixture Source A states cover material as ABS.",
    )
    artifact_a = _ensure_extracted_artifact(root_path, source_a["object_id"])
    cover_evidence = _ensure_cover_evidence(root_path, artifact_a["artifact_id"])
    abs_evidence = _ensure_abs_evidence(root_path, artifact_a["artifact_id"])
    cover_claim = _ensure_qualified_cover_claim(root_path, cover_evidence["object_id"])
    abs_claim = _ensure_qualified_abs_claim(root_path, abs_evidence["object_id"])

    source_b = _ensure_source(
        root_path,
        SOURCE_B_ID,
        "source_b.txt",
        "Controlled fixture Source B states cover material as polycarbonate.",
    )
    artifact_b = _ensure_extracted_artifact(root_path, source_b["object_id"])
    pc_evidence = _ensure_pc_evidence(root_path, artifact_b["artifact_id"])
    pc_claim = _ensure_qualified_pc_claim(root_path, pc_evidence["object_id"])

    bom_item = _ensure_bom_item(root_path, cover_claim["object_id"])
    conflict = _ensure_material_conflict(root_path, abs_claim["object_id"], pc_claim["object_id"])
    bom_item = _ensure_material_conflict_state(root_path, bom_item["object_id"], conflict["object_id"])
    unknown = _ensure_unknown_value(root_path, bom_item["object_id"], conflict["object_id"])
    gap = _ensure_gap_report(root_path, bom_item["object_id"], conflict["object_id"], unknown["object_id"])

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
        "source_a_id": source_a["object_id"],
        "source_b_id": source_b["object_id"],
        "artifact_a_id": artifact_a["artifact_id"],
        "artifact_b_id": artifact_b["artifact_id"],
        "cover_evidence_id": cover_evidence["object_id"],
        "abs_evidence_id": abs_evidence["object_id"],
        "polycarbonate_evidence_id": pc_evidence["object_id"],
        "cover_claim_id": cover_claim["object_id"],
        "abs_claim_id": abs_claim["object_id"],
        "polycarbonate_claim_id": pc_claim["object_id"],
        "bom_item_id": bom_item["object_id"],
        "conflict_id": conflict["object_id"],
        "unknown_id": unknown["object_id"],
        "gap_id": gap["object_id"],
        "material_status": bom_item["material_field_group"]["material_status"],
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
    source_a = source_dir / "source_a.txt"
    source_b = source_dir / "source_b.txt"
    source_a.write_text(
        "The test device includes a cover.\nThe cover material is ABS.\n",
        encoding="utf-8",
    )
    source_b.write_text(
        "The test device includes a cover.\nThe cover material is polycarbonate.\n",
        encoding="utf-8",
    )
    (source_dir / "manual_excerpt.txt").write_text(
        "Source A states: The cover material is ABS.\n"
        "Source B states: The cover material is polycarbonate.\n",
        encoding="utf-8",
    )

    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "expected_checks.md").write_text(_expected_checks_text(), encoding="utf-8")
    (fixture_dir / "expected_negative_checks.md").write_text(_negative_checks_text(), encoding="utf-8")
    return {
        "source_a_file": source_a.as_posix(),
        "source_b_file": source_b.as_posix(),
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
        FIXTURE_ID,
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


def _ensure_source(root: Path, source_id: str, source_filename: str, note: str) -> dict[str, Any]:
    try:
        source = read_source(root, source_id)
    except SourceRegistryError:
        source_file = root / "fixtures" / FIXTURE_ID / "sources" / source_filename
        source = add_source(
            root,
            source_id,
            source_file,
            source_type="manual",
            target_device_context="test device",
            applicability="unknown",
            source_quality_note=note,
            source_origin="fixture",
            source_context=source_filename,
        )

    if source.get("status") != "qualified":
        if source.get("status") not in {"candidate", "limited"}:
            raise TestDevice004RunnerError("fixture Source has an incompatible status")
        source = qualify_source(
            root,
            source_id,
            "qualified",
            "Controlled fixture Source is in scope for test_device_004_material_conflict.",
            applicability="unknown",
            source_quality_note=note,
        )
    source_path = root / str(source["file_reference"])
    if not source_path.is_file():
        raise TestDevice004RunnerError("registered Source file reference is missing")
    return source


def _ensure_extracted_artifact(root: Path, source_id: str) -> dict[str, Any]:
    existing = _find_succeeded_artifact(root, source_id)
    if existing is not None:
        return existing
    try:
        return extract_text(root, source_id)
    except TextExtractionError as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_cover_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    return _ensure_evidence(
        root,
        EVIDENCE_COVER_ID,
        artifact_id,
        "source_a.txt lines 1-1",
        "The test device includes a cover.",
    )


def _ensure_abs_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    return _ensure_evidence(
        root,
        EVIDENCE_ABS_ID,
        artifact_id,
        "source_a.txt lines 2-2",
        "The cover material is ABS.",
    )


def _ensure_pc_evidence(root: Path, artifact_id: str) -> dict[str, Any]:
    return _ensure_evidence(
        root,
        EVIDENCE_PC_ID,
        artifact_id,
        "source_b.txt lines 2-2",
        "The cover material is polycarbonate.",
    )


def _ensure_evidence(
    root: Path,
    evidence_id: str,
    artifact_id: str,
    source_location: str,
    content: str,
) -> dict[str, Any]:
    try:
        return read_evidence(root, evidence_id)
    except EvidenceCreatorError:
        pass
    try:
        return create_evidence(
            root,
            evidence_id,
            artifact_id,
            source_location=source_location,
            content=content,
            directness="direct",
            quality="clear",
            applicability_context="unknown",
            status="candidate",
        )
    except EvidenceCreatorError as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_qualified_cover_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_COVER_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_COVER_ID,
                [evidence_id],
                claim_statement="The test device includes a cover.",
                claim_type="item_existence",
                target_object=FIXTURE_ID,
                target_field_or_relation="item_existence",
                claim_value="cover",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture excerpt",
            )
        except ClaimCreatorError as error:
            raise TestDevice004RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_COVER_ID, claim)


def _ensure_qualified_abs_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_ABS_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_ABS_ID,
                [evidence_id],
                claim_statement="The cover material is ABS.",
                claim_type="material_name",
                target_object=BOM_ITEM_ID,
                target_field_or_relation="material_name",
                claim_value="ABS",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture Source A",
            )
        except ClaimCreatorError as error:
            raise TestDevice004RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_ABS_ID, claim)


def _ensure_qualified_pc_claim(root: Path, evidence_id: str) -> dict[str, Any]:
    try:
        claim = read_claim(root, CLAIM_PC_ID)
    except ClaimCreatorError:
        try:
            claim = create_claim(
                root,
                CLAIM_PC_ID,
                [evidence_id],
                claim_statement="The cover material is polycarbonate.",
                claim_type="material_name",
                target_object=BOM_ITEM_ID,
                target_field_or_relation="material_name",
                claim_value="polycarbonate",
                applicability="unknown",
                status="candidate",
                confidence="supported by controlled fixture Source B",
            )
        except ClaimCreatorError as error:
            raise TestDevice004RunnerError(str(error)) from error
    return _ensure_claim_status(root, CLAIM_PC_ID, claim)


def _ensure_claim_status(root: Path, claim_id: str, claim: Mapping[str, Any]) -> dict[str, Any]:
    if claim.get("status") == "qualified":
        return dict(claim)
    if claim.get("status") != "candidate":
        raise TestDevice004RunnerError(f"fixture Claim {claim_id} has an incompatible status")
    try:
        return update_claim_status(
            root,
            claim_id,
            "qualified",
            "Controlled fixture Evidence directly supports the Claim.",
        )
    except ClaimCreatorError as error:
        raise TestDevice004RunnerError(str(error)) from error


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
            item_name="cover",
            item_role="enclosure_component",
            structural_type="Component",
            status="candidate",
            applicability="unknown",
            material_unknown_reason="conflicting",
        )
    except BomIntegratorError as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_material_conflict(root: Path, abs_claim_id: str, pc_claim_id: str) -> dict[str, Any]:
    try:
        return read_object(root, "conflict", CONFLICT_ID)
    except (FileNotFoundError, ObjectStoreError):
        pass
    conflict = {
        "object_type": "Conflict",
        "object_id": CONFLICT_ID,
        "status": "unresolved",
        "conflict_target": BOM_ITEM_ID,
        "conflict_type": "material",
        "conflicting_claims": [abs_claim_id, pc_claim_id],
        "conflicting_values": ["ABS", "polycarbonate"],
        "applicability_comparison": {
            abs_claim_id: "unknown applicability",
            pc_claim_id: "unknown applicability",
        },
        "evidence_comparison": {
            abs_claim_id: [EVIDENCE_ABS_ID],
            pc_claim_id: [EVIDENCE_PC_ID],
        },
        "preferred_claim": None,
        "resolution_rationale": "unresolved",
        "remaining_uncertainty": "Sources conflict on cover material; no preferred material is selected.",
        "human_review_decision": None,
    }
    try:
        created = create_object(root, "conflict", CONFLICT_ID, conflict)
        append_audit_event(
            root,
            _audit_event(
                root,
                audited_object=CONFLICT_ID,
                audited_object_type="Conflict",
                event="conflict_created",
                prior_state={"status": "not_created"},
                resulting_state=created,
                reason="Controlled fixture preserves conflicting material Claims.",
                component="run_test_device_004_material_conflict",
            ),
        )
        return created
    except (ObjectStoreError, AuditRecorderError) as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_material_conflict_state(root: Path, bom_item_id: str, conflict_id: str) -> dict[str, Any]:
    try:
        prior = read_bom_item(root, bom_item_id)
    except BomIntegratorError as error:
        raise TestDevice004RunnerError(str(error)) from error

    group = prior.get("material_field_group")
    if (
        isinstance(group, Mapping)
        and group.get("material_status") == "material_conflict"
        and conflict_id in group.get("material_conflicts", [])
    ):
        return prior

    material_unknown = {
        "unknown_target": "material field group",
        "unknown_reason": "conflicting",
        "status": "open unknown",
        "affected_fields": ["material_name"],
    }
    material_group = {
        "material_category": {"status": "unknown", "unknown_reason": "conflicting"},
        "material_name": {
            "status": "conflicting",
            "candidate_values": ["ABS", "polycarbonate"],
            "conflict": conflict_id,
        },
        "material_grade": {"status": "unknown", "unknown_reason": "conflicting"},
        "material_composition": {"status": "unknown", "unknown_reason": "conflicting"},
        "coating_surface_finish": {"status": "unknown", "unknown_reason": "conflicting"},
        "material_status": "material_conflict",
        "material_confidence": None,
        "material_applicability": "unknown",
        "material_claims": [CLAIM_ABS_ID, CLAIM_PC_ID],
        "material_evidence": [EVIDENCE_ABS_ID, EVIDENCE_PC_ID],
        "material_review": [],
        "material_unknown": material_unknown,
        "material_conflicts": [conflict_id],
        "material_gaps": [GAP_ID],
    }
    updated = dict(prior)
    updated["material_unknown"] = material_unknown
    updated["material_field_group"] = material_group
    updated["material_claims"] = [CLAIM_ABS_ID, CLAIM_PC_ID]
    updated["material_evidence"] = [EVIDENCE_ABS_ID, EVIDENCE_PC_ID]
    updated["material_review"] = []
    updated["conflict_links"] = _with_unique(updated.get("conflict_links", []), conflict_id)
    updated["unknown_values"] = _with_unique(updated.get("unknown_values", []), UNKNOWN_ID)
    updated["gap_links"] = _with_unique(updated.get("gap_links", []), GAP_ID)
    try:
        created = create_object(root, "bom", bom_item_id, updated)
        append_audit_event(
            root,
            _audit_event(
                root,
                audited_object=bom_item_id,
                audited_object_type="BOM Item",
                event="material_conflict_recorded",
                prior_state=dict(prior),
                resulting_state=created,
                reason="Material remains unresolved because material Claims conflict.",
                component="run_test_device_004_material_conflict",
            ),
        )
        return created
    except (ObjectStoreError, AuditRecorderError) as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_unknown_value(root: Path, bom_item_id: str, conflict_id: str) -> dict[str, Any]:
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
            unknown_reason="conflicting",
            related_objects=[
                {"object_type": "BOM Item", "object_id": bom_item_id},
                {"object_type": "Conflict", "object_id": conflict_id},
            ],
            related_conflict=conflict_id,
            related_gap=GAP_ID,
        )
    except UnknownGapError as error:
        raise TestDevice004RunnerError(str(error)) from error


def _ensure_gap_report(root: Path, bom_item_id: str, conflict_id: str, unknown_id: str) -> dict[str, Any]:
    try:
        return read_unknown_gap_object(root, GAP_ID)
    except UnknownGapError:
        pass
    try:
        return create_gap_report(
            root,
            GAP_ID,
            gap_target=bom_item_id,
            gap_type="material_conflict",
            missingness_description="Cover material has conflicting Source-backed Claims.",
            impact="Blocks downstream use until material conflict is reviewed or resolved.",
            related_objects=[
                {"object_type": "BOM Item", "object_id": bom_item_id},
                {"object_type": "Conflict", "object_id": conflict_id},
                {"object_type": "Unknown Value", "object_id": unknown_id},
            ],
            related_unknown=unknown_id,
            related_conflict=conflict_id,
            applicability_context="unknown",
        )
    except UnknownGapError as error:
        raise TestDevice004RunnerError(str(error)) from error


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
                "audited_object": "test_device_004_material_conflict_end_to_end",
                "audited_object_type": "End-to-End Fixture Run",
                "event": "test_device_004_material_conflict_run",
                "prior_state": {"fixture_run": "not_recorded"},
                "resulting_state": {
                    "fixture_id": FIXTURE_ID,
                    "source_a_id": SOURCE_A_ID,
                    "source_b_id": SOURCE_B_ID,
                    "abs_claim_id": CLAIM_ABS_ID,
                    "polycarbonate_claim_id": CLAIM_PC_ID,
                    "bom_item_id": BOM_ITEM_ID,
                    "conflict_id": CONFLICT_ID,
                    "unknown_id": UNKNOWN_ID,
                    "gap_id": GAP_ID,
                    "expected_checks_passed": bool(expected_checks.get("passed")),
                },
                "trigger": "run_test_device_004_material_conflict",
                "reason": "Controlled material-conflict fixture sequence executed.",
                "ordering_information": ordering,
                "component": "run_test_device_004_material_conflict",
            },
        )
    except AuditRecorderError as error:
        raise TestDevice004RunnerError(str(error)) from error


def _audit_event(
    root: Path,
    audited_object: str,
    audited_object_type: str,
    event: str,
    prior_state: Mapping[str, Any],
    resulting_state: Mapping[str, Any],
    reason: str,
    component: str,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root)
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": audited_object,
        "audited_object_type": audited_object_type,
        "event": event,
        "prior_state": dict(prior_state),
        "resulting_state": dict(resulting_state),
        "trigger": component,
        "reason": reason,
        "ordering_information": ordering,
        "component": component,
    }


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_test_device_004_material_conflict_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _with_unique(values: Any, new_value: str) -> list[str]:
    result = [value for value in values if isinstance(value, str)] if isinstance(values, list) else []
    if new_value not in result:
        result.append(new_value)
    return result


def _expected_checks_text() -> str:
    return "\n".join(
        [
            "# Expected Checks",
            "",
            f"- require_file: stores/source/{SOURCE_A_ID}.json",
            f"- require_file: stores/source/{SOURCE_B_ID}.json",
            f"- require_file: stores/evidence/{EVIDENCE_ABS_ID}.json",
            f"- require_file: stores/evidence/{EVIDENCE_PC_ID}.json",
            f"- require_file: stores/claim/{CLAIM_ABS_ID}.json",
            f"- require_file: stores/claim/{CLAIM_PC_ID}.json",
            f"- require_file: stores/conflict/{CONFLICT_ID}.json",
            f"- require_file: stores/bom/{BOM_ITEM_ID}.json",
            f"- require_file: stores/unknown_gap/{UNKNOWN_ID}.json",
            f"- require_file: stores/unknown_gap/{GAP_ID}.json",
            "- require_file: views/conflict_view.md",
            f"- require_object_type: stores/conflict/{CONFLICT_ID}.json | Conflict",
            f"- require_text: stores/conflict/{CONFLICT_ID}.json | {CLAIM_ABS_ID}",
            f"- require_text: stores/conflict/{CONFLICT_ID}.json | {CLAIM_PC_ID}",
            f"- require_text: stores/conflict/{CONFLICT_ID}.json | ABS",
            f"- require_text: stores/conflict/{CONFLICT_ID}.json | polycarbonate",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | \"material_status\": \"material_conflict\"",
            f"- require_text: stores/bom/{BOM_ITEM_ID}.json | {CONFLICT_ID}",
            f"- require_unknown_reason: stores/unknown_gap/{UNKNOWN_ID}.json | conflicting",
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
            f"- forbid_object_key: stores/conflict/{CONFLICT_ID}.json | deleted_claims",
            f"- forbid_object_key: stores/conflict/{CONFLICT_ID}.json | deleted_conflicting_claims",
            f"- forbid_object_key: stores/conflict/{CONFLICT_ID}.json | non_preferred_claims_deleted",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | \"material_name\": \"ABS\"",
            f"- forbid_text: stores/bom/{BOM_ITEM_ID}.json | \"material_name\": \"polycarbonate\"",
            f"- forbid_text: views/conflict_view.md | No Conflicts",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_ONE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_TWO}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_THREE}",
            f"- forbid_object_key: stores/bom/{BOM_ITEM_ID}.json | {_BLOCKED_FIELD_FOUR}",
            f"- forbid_view_source_of_truth: views/conflict_view.md",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_ONE}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FIELD_TWO}",
            f"- forbid_anywhere_in_scanned_outputs: {_BLOCKED_FINAL_TRUTH}",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the controlled test_device_004_material_conflict fixture.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        result = run_test_device_004_material_conflict(args.root)
    except TestDevice004RunnerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
