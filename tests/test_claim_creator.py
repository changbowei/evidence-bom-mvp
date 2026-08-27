from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.claim_creator import (
    ClaimCreatorError,
    create_claim,
    list_claims,
    read_claim,
    update_claim_status,
    validate_claim_object,
)
from scripts.evidence_creator import create_evidence
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.validation_runner import run_validators


def create_evidence_fixture(root):
    raw = Path(root) / "raw_source.txt"
    raw.write_text("battery pack listed in source", encoding="utf-8")
    add_source(
        root=root,
        source_id="source_001",
        file_path=raw,
        source_type="manual",
        target_device_context="test device",
    )
    qualify_source(root, "source_001", "qualified", "Matches target device")
    artifact = extract_text(root, "source_001")
    return create_evidence(
        root=root,
        evidence_id="evidence_001",
        artifact_id=artifact["artifact_id"],
        source_location="line 1",
        content="battery pack listed in source",
        directness="direct",
        quality="clear",
    )


def create_basic_claim(root, **overrides):
    if "evidence_ids" not in overrides:
        create_evidence_fixture(root)
    values = {
        "root": root,
        "claim_id": "claim_001",
        "evidence_ids": ["evidence_001"],
        "claim_statement": "The target device includes a battery pack.",
        "claim_type": "item_existence",
        "target_object": "target_device",
        "target_field_or_relation": "item_existence",
        "claim_value": "battery pack",
        "applicability": "unknown",
    }
    values.update(overrides)
    return create_claim(**values)


class ClaimCreatorTests(unittest.TestCase):
    def test_can_create_claim_from_evidence(self):
        with TemporaryDirectory() as temp_dir:
            claim = create_basic_claim(temp_dir)
            read_back = read_claim(temp_dir, "claim_001")

        self.assertEqual(claim["object_type"], "Claim")
        self.assertEqual(read_back["object_id"], "claim_001")

    def test_claim_object_is_stored_under_claim_store(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            path = Path(temp_dir) / "stores" / "claim" / "claim_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_claims(temp_dir), ["claim_001"])

    def test_claim_object_has_required_fields(self):
        with TemporaryDirectory() as temp_dir:
            claim = create_basic_claim(temp_dir)

        for field in [
            "object_type",
            "object_id",
            "status",
            "claim_identity",
            "claim_statement",
            "claim_type",
            "target_object",
            "target_field_or_relation",
            "claim_value",
            "applicability",
            "supporting_evidence",
            "inference_justification",
            "atomicity_status",
            "target_alignment",
            "confidence",
            "conflict_participation",
            "related_bom_items",
        ]:
            self.assertIn(field, claim)

    def test_claim_links_to_evidence(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            claim = create_basic_claim(temp_dir, evidence_ids=["evidence_001"])

        self.assertEqual(claim["supporting_evidence"], ["evidence_001"])

    def test_claim_without_evidence_or_inference_justification_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, evidence_ids=[], inference_justification=None)

    def test_claim_with_missing_evidence_id_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, evidence_ids=["missing_evidence"])

    def test_claim_with_inference_justification_but_no_evidence_can_be_candidate(self):
        with TemporaryDirectory() as temp_dir:
            claim = create_basic_claim(
                temp_dir,
                evidence_ids=[],
                inference_justification="Candidate inference awaiting supporting Evidence.",
            )

        self.assertEqual(claim["status"], "candidate")
        self.assertEqual(claim["supporting_evidence"], [])

    def test_missing_claim_statement_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_statement=None)

    def test_blank_claim_statement_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_statement=" ")

    def test_missing_claim_type_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_type="")

    def test_missing_target_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, target_object="")

    def test_missing_target_field_or_relation_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, target_field_or_relation="")

    def test_missing_claim_value_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_value=None)

    def test_blank_claim_value_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_value=" ")

    def test_unsafe_claim_id_path_traversal_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_id="../claim_001")

    def test_selected_process_inside_claim_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ClaimCreatorError):
                create_basic_claim(temp_dir, claim_statement="selected_process appears here")

    def test_reliability_score_inside_claim_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            claim = {
                "object_type": "Claim",
                "object_id": "claim_001",
                "status": "candidate",
                "claim_identity": "claim_001",
                "claim_statement": "The target device includes a battery pack.",
                "claim_type": "item_existence",
                "target_object": "target_device",
                "target_field_or_relation": "item_existence",
                "claim_value": "battery pack",
                "applicability": "unknown",
                "supporting_evidence": ["evidence_001"],
                "inference_justification": None,
                "atomicity_status": "atomic_candidate",
                "target_alignment": "target_aligned",
                "confidence": None,
                "conflict_participation": [],
                "related_bom_items": [],
                "reliability_score": 0.4,
            }

            with self.assertRaises(ClaimCreatorError):
                validate_claim_object(temp_dir, claim)

    def test_source_explicit_process_related_claim_is_allowed_when_supported_by_evidence(self):
        with TemporaryDirectory() as temp_dir:
            claim = create_basic_claim(
                temp_dir,
                claim_type="source-explicit process-related",
                claim_statement="The source explicitly says the housing is injection molded.",
                target_field_or_relation="source_explicit_process_observation",
                claim_value="housing is injection molded",
            )

        self.assertEqual(claim["claim_type"], "source-explicit process-related")

    def test_source_explicit_process_related_claim_with_selected_process_field_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            claim = {
                "object_type": "Claim",
                "object_id": "claim_001",
                "status": "candidate",
                "claim_identity": "claim_001",
                "claim_statement": "The source explicitly says the housing is injection molded.",
                "claim_type": "source-explicit process-related",
                "target_object": "target_device",
                "target_field_or_relation": "source_explicit_process_observation",
                "claim_value": "housing is injection molded",
                "applicability": "unknown",
                "supporting_evidence": ["evidence_001"],
                "inference_justification": None,
                "atomicity_status": "atomic_candidate",
                "target_alignment": "target_aligned",
                "confidence": None,
                "conflict_participation": [],
                "related_bom_items": [],
                "selected_process": "injection molding",
            }

            with self.assertRaises(ClaimCreatorError):
                validate_claim_object(temp_dir, claim)

    def test_non_atomic_claim_cannot_be_promoted_to_qualified(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir, atomicity_status="needs_decomposition")
            with self.assertRaises(ClaimCreatorError):
                update_claim_status(temp_dir, "claim_001", "qualified", "Ready")

    def test_off_target_claim_cannot_be_promoted_to_qualified(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir, target_alignment="off_target")
            with self.assertRaises(ClaimCreatorError):
                update_claim_status(temp_dir, "claim_001", "qualified", "Ready")

    def test_update_claim_status_requires_reason(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            with self.assertRaises(ClaimCreatorError):
                update_claim_status(temp_dir, "claim_001", "qualified", "")

    def test_update_claim_status_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            update_claim_status(temp_dir, "claim_001", "qualified", "Evidence is direct")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "claim_status_changed")
        self.assertEqual(events[-1]["audited_object_type"], "Claim")

    def test_claim_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "claim_created")
        self.assertEqual(events[-1]["audited_object_type"], "Claim")

    def test_claim_creation_does_not_create_bom_objects(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            bom_dir = Path(temp_dir) / "stores" / "bom"

            self.assertFalse(list(bom_dir.glob("*.json")) if bom_dir.exists() else [])

    def test_related_bom_items_is_present_and_empty_by_default(self):
        with TemporaryDirectory() as temp_dir:
            claim = create_basic_claim(temp_dir)

        self.assertEqual(claim["related_bom_items"], [])

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_claim(temp_dir)
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
