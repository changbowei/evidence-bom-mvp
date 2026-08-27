from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.bom_integrator import integrate_bom_item, read_bom_item
from scripts.claim_creator import create_claim, read_claim, update_claim_status
from scripts.evidence_creator import create_evidence
from scripts.object_store import create_object, read_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.review_manager import (
    ReviewManagerError,
    apply_review_decision,
    create_review_candidate,
    generate_review_packet,
    list_applied_reviews,
    list_review_objects,
    list_review_packets,
    read_target_object,
    read_review_object,
    validate_review_candidate,
    validate_review_decision_template,
)
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.unknown_gap_generator import (
    create_gap_report,
    create_unknown_value,
    read_unknown_gap_object,
)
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


def create_claim_fixture(root):
    create_evidence_fixture(root)
    create_claim(
        root=root,
        claim_id="claim_001",
        evidence_ids=["evidence_001"],
        claim_statement="The target device includes a battery pack.",
        claim_type="item_existence",
        target_object="target_device",
        target_field_or_relation="item_existence",
        claim_value="battery pack",
    )
    return update_claim_status(root, "claim_001", "qualified", "Evidence is direct")


def create_bom_fixture(root):
    create_claim_fixture(root)
    return integrate_bom_item(
        root=root,
        bom_item_id="item_001",
        claim_ids=["claim_001"],
        item_name="battery pack",
        item_role="core_component",
        structural_type="Component",
    )


def create_unknown_gap_fixture(root):
    unknown = create_unknown_value(
        root,
        "unknown_001",
        "item_001",
        "material_name",
        "not found",
        related_objects=[{"object_type": "BOM Item", "object_id": "item_001"}],
    )
    gap = create_gap_report(
        root,
        "gap_001",
        "item_001",
        "missing_material",
        "Material not found in Sources",
        "Blocks downstream analysis",
        related_objects=[{"object_type": "Unknown Value", "object_id": "unknown_001"}],
        related_unknown="unknown_001",
    )
    return unknown, gap


def create_invalid_claim_without_support(root):
    claim = {
        "object_type": "Claim",
        "object_id": "claim_no_support",
        "status": "candidate",
        "claim_identity": "claim_no_support",
        "claim_statement": "The target device includes a display.",
        "claim_type": "item_existence",
        "target_object": "target_device",
        "target_field_or_relation": "item_existence",
        "claim_value": "display",
        "applicability": "unknown",
        "supporting_evidence": [],
        "inference_justification": None,
        "atomicity_status": "atomic_candidate",
        "target_alignment": "target_aligned",
        "confidence": None,
        "conflict_participation": [],
        "related_bom_items": [],
    }
    return create_object(root, "claim", "claim_no_support", claim)


def create_conflict_fixture(root, resolution=True):
    conflict = {
        "object_type": "Conflict",
        "object_id": "conflict_001",
        "status": "open",
        "conflicting_claims": ["claim_a", "claim_b"],
        "preferred_claim": "claim_a",
    }
    if resolution:
        conflict["resolution_rationale"] = "Claim A has clearer support."
    return create_object(root, "conflict", "conflict_001", conflict)


def create_lifecycle_fixture(root):
    lifecycle = {
        "object_type": "Candidate Lifecycle",
        "object_id": "lifecycle_001",
        "status": "recorded",
        "lifecycle_target": "item_001",
        "current_state": "candidate",
        "previous_state": "not_created",
        "resulting_state": "candidate",
        "transition_reason": "BOM Item created from supporting Claims.",
        "triggering_claims": ["claim_001"],
        "audit_event": "audit_original",
    }
    return create_object(root, "lifecycle", "lifecycle_001", lifecycle)


def valid_review_data(**overrides):
    data = {
        "object_type": "Human Review Decision",
        "object_id": "review_001",
        "status": "review_candidate",
        "review_target": "claim_001",
        "object_type_reviewed": "Claim",
        "decision": "pending",
        "reason": "Claim requires review",
        "evidence_considered": ["evidence_001"],
        "state_effect": "pending_review_no_state_change",
        "audit_requirement": "audit_required_on_apply",
        "routing_reason": "Claim requires review",
        "required_decision_type": "accept",
        "related_objects": [],
    }
    data.update(overrides)
    return data


class ReviewManagerTests(unittest.TestCase):
    def test_can_create_review_candidate_for_claim(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            review = create_review_candidate(
                temp_dir,
                "review_001",
                "claim_001",
                "Claim",
                "Claim requires review",
                "accept",
                evidence_context=["evidence_001"],
            )

        self.assertEqual(review["object_type"], "Human Review Decision")
        self.assertEqual(review["review_target"], "claim_001")

    def test_can_create_review_candidate_for_evidence(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            review = create_review_candidate(
                temp_dir,
                "review_001",
                "evidence_001",
                "Evidence",
                "Evidence requires review",
                "accept",
            )

        self.assertEqual(review["object_type_reviewed"], "Evidence")

    def test_can_create_review_candidate_for_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            review = create_review_candidate(
                temp_dir,
                "review_001",
                "item_001",
                "BOM Item",
                "BOM Item requires review",
                "defer",
            )

        self.assertEqual(review["review_target"], "item_001")

    def test_can_create_review_candidate_for_unknown_value(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            review = create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Unknown requires review",
                "preserve_unknown",
            )

        self.assertEqual(review["object_type_reviewed"], "Unknown Value")

    def test_review_candidate_is_stored_under_review_store(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            path = Path(temp_dir) / "stores" / "review" / "review_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_review_objects(temp_dir), ["review_001"])
            self.assertEqual(read_review_object(temp_dir, "review_001")["object_id"], "review_001")

    def test_review_candidate_requires_existing_target_object(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ReviewManagerError):
                create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")

    def test_review_candidate_rejects_missing_target(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            with self.assertRaises(ReviewManagerError):
                create_review_candidate(temp_dir, "review_001", "", "Claim", "Review", "accept")

    def test_review_candidate_rejects_missing_routing_reason(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            with self.assertRaises(ReviewManagerError):
                create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "", "accept")

    def test_review_candidate_rejects_missing_reason(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data()
            del data["reason"]

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_review_candidate_rejects_missing_evidence_considered(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data()
            del data["evidence_considered"]

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_review_candidate_rejects_missing_state_effect(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data()
            del data["state_effect"]

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_review_candidate_rejects_missing_audit_requirement(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data()
            del data["audit_requirement"]

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_free_text_only_review_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ReviewManagerError):
                validate_review_decision_template(temp_dir, {"reviewer_note": "Looks acceptable."})

    def test_selected_process_inside_review_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data(related_objects=[{"selected_process": "casting"}])

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_reliability_score_inside_review_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            data = valid_review_data(reliability_score=0.8)

            with self.assertRaises(ReviewManagerError):
                validate_review_candidate(temp_dir, data)

    def test_review_candidate_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "review_candidate_created")
        self.assertEqual(events[-1]["audited_object_type"], "Human Review Decision")

    def test_can_generate_markdown_review_packet(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            packet_path = generate_review_packet(temp_dir, "review_packet_001", ["review_001"])

            self.assertTrue(packet_path.is_file())
            self.assertEqual(list_review_packets(temp_dir), ["review_packet_001"])

    def test_review_packet_contains_required_sections(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "claim_001",
                "Claim",
                "Review",
                "accept",
                evidence_context=["evidence_001"],
            )
            packet_path = generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            text = packet_path.read_text(encoding="utf-8")

        for label in [
            "Review target:",
            "Object type:",
            "Decision:",
            "Reason:",
            "Evidence considered:",
            "State effect:",
            "Audit requirement:",
        ]:
            self.assertIn(label, text)

    def test_review_packet_warns_reviewer_not_to_edit_bom_table(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            packet_path = generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            text = packet_path.read_text(encoding="utf-8")

        self.assertIn("Reviewer must not directly edit BOM table.", text)

    def test_review_packet_generation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "review_packet_generated")
        self.assertEqual(events[-1]["audited_object_type"], "Review Packet")

    def test_step_13a_does_not_update_claim_status(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            before = read_claim(temp_dir, "claim_001")["status"]
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            after = read_claim(temp_dir, "claim_001")["status"]

        self.assertEqual(before, after)

    def test_step_13a_does_not_update_bom_item_status(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            before = read_bom_item(temp_dir, "item_001")["status"]
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "defer")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            after = read_bom_item(temp_dir, "item_001")["status"]

        self.assertEqual(before, after)

    def test_step_13a_does_not_resolve_unknown_or_gap(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            unknown_before = read_unknown_gap_object(temp_dir, "unknown_001")["status"]
            gap_before = read_unknown_gap_object(temp_dir, "gap_001")["status"]
            create_review_candidate(
                temp_dir,
                "review_unknown",
                "unknown_001",
                "Unknown Value",
                "Review unknown",
                "preserve_unknown",
            )
            create_review_candidate(
                temp_dir,
                "review_gap",
                "gap_001",
                "Gap Report",
                "Review gap",
                "defer",
            )
            generate_review_packet(temp_dir, "review_packet_001", ["review_unknown", "review_gap"])
            unknown_after = read_unknown_gap_object(temp_dir, "unknown_001")["status"]
            gap_after = read_unknown_gap_object(temp_dir, "gap_001")["status"]

        self.assertEqual(unknown_before, unknown_after)
        self.assertEqual(gap_before, gap_after)

    def test_step_13a_does_not_create_views(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])

            self.assertFalse((Path(temp_dir) / "views").exists())

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "defer")
            generate_review_packet(temp_dir, "review_packet_001", ["review_001"])
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])

    def test_can_apply_accept_review_to_claim(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence supports Claim",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )
            claim = read_claim(temp_dir, "claim_001")

        self.assertEqual(claim["status"], "accepted")

    def test_can_apply_reject_review_to_claim(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "reject")
            apply_review_decision(
                temp_dir,
                "review_001",
                "reject",
                "Claim is not supported enough",
                ["evidence_001"],
                {"resulting_status": "rejected"},
            )
            claim = read_claim(temp_dir, "claim_001")

        self.assertEqual(claim["status"], "rejected")

    def test_claim_acceptance_fails_without_evidence_or_inference_justification(self):
        with TemporaryDirectory() as temp_dir:
            create_invalid_claim_without_support(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_no_support", "Claim", "Review", "accept")

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "accept",
                    "Review accepts Claim",
                    ["review_packet"],
                    {"resulting_status": "accepted"},
                )

    def test_non_atomic_claim_cannot_be_accepted(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            create_claim(
                root=temp_dir,
                claim_id="claim_001",
                evidence_ids=["evidence_001"],
                claim_statement="The target device includes several subassemblies.",
                claim_type="item_existence",
                target_object="target_device",
                target_field_or_relation="item_existence",
                claim_value="several subassemblies",
                atomicity_status="needs_decomposition",
            )
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "accept",
                    "Review accepts Claim",
                    ["evidence_001"],
                    {"resulting_status": "accepted"},
                )

    def test_off_target_claim_cannot_be_accepted(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            create_claim(
                root=temp_dir,
                claim_id="claim_001",
                evidence_ids=["evidence_001"],
                claim_statement="The source discusses a different device.",
                claim_type="item_existence",
                target_object="different_device",
                target_field_or_relation="item_existence",
                claim_value="battery pack",
                target_alignment="off_target",
            )
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "accept",
                    "Review accepts Claim",
                    ["evidence_001"],
                    {"resulting_status": "accepted"},
                )

    def test_can_apply_accept_review_to_evidence(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "evidence_001", "Evidence", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence is usable",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )
            evidence = read_target_object(temp_dir, "evidence_001", "Evidence")

        self.assertEqual(evidence["status"], "accepted")

    def test_can_apply_reject_review_to_evidence(self):
        with TemporaryDirectory() as temp_dir:
            create_evidence_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "evidence_001", "Evidence", "Review", "reject")
            apply_review_decision(
                temp_dir,
                "review_001",
                "reject",
                "Evidence is not applicable",
                ["evidence_001"],
                {"resulting_status": "rejected"},
            )
            evidence = read_target_object(temp_dir, "evidence_001", "Evidence")

        self.assertEqual(evidence["status"], "rejected")

    def test_can_apply_confirmed_review_to_bom_item_with_supporting_claims(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )
            item = read_bom_item(temp_dir, "item_001")

        self.assertEqual(item["status"], "confirmed")

    def test_confirmed_bom_item_review_adds_human_review_decision_reference(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )
            item = read_bom_item(temp_dir, "item_001")

        self.assertIn("review_001", item["human_review_decisions"])
        self.assertEqual(item["human_review_decision"], "review_001")

    def test_review_application_does_not_add_direct_evidence_shortcut_to_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )
            item = read_bom_item(temp_dir, "item_001")

        for field in ["evidence", "evidence_refs", "supporting_evidence", "source_evidence", "raw_evidence"]:
            self.assertNotIn(field, item)

    def test_preserve_unknown_keeps_unknown_explicit(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Review",
                "preserve_unknown",
            )
            apply_review_decision(
                temp_dir,
                "review_001",
                "preserve_unknown",
                "Unknown remains unresolved",
                ["review_packet"],
                {"resulting_status": "preserved unknown"},
            )
            unknown = read_unknown_gap_object(temp_dir, "unknown_001")

        self.assertEqual(unknown["status"], "preserved unknown")
        self.assertEqual(unknown["unknown_reason"], "not found")

    def test_resolve_unknown_requires_resolution_reason(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Review",
                "resolve_unknown",
            )

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "resolve_unknown",
                    "Unknown can be resolved",
                    ["review_packet"],
                    {"resolution_basis": "reviewed source"},
                )

    def test_resolve_unknown_requires_resolution_basis(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Review",
                "resolve_unknown",
            )

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "resolve_unknown",
                    "Unknown can be resolved",
                    ["review_packet"],
                    {"resolution_reason": "reviewed"},
                )

    def test_gap_resolution_does_not_fill_missing_value(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "gap_001", "Gap Report", "Review", "resolve_unknown")

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "resolve_unknown",
                    "Gap reviewed",
                    ["review_packet"],
                    {"resulting_status": "resolved gap", "filled_value": "ABS"},
                )

    def test_accept_preferred_claim_requires_resolution_rationale(self):
        with TemporaryDirectory() as temp_dir:
            create_conflict_fixture(temp_dir, resolution=False)
            create_review_candidate(
                temp_dir,
                "review_001",
                "conflict_001",
                "Conflict",
                "Review",
                "accept_preferred_claim",
            )

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "accept_preferred_claim",
                    "Accept preferred Claim",
                    ["review_packet"],
                    {"resulting_status": "resolved"},
                )

    def test_conflict_review_does_not_delete_non_preferred_claims(self):
        with TemporaryDirectory() as temp_dir:
            create_conflict_fixture(temp_dir, resolution=True)
            create_review_candidate(
                temp_dir,
                "review_001",
                "conflict_001",
                "Conflict",
                "Review",
                "accept_preferred_claim",
            )
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept_preferred_claim",
                "Accept preferred Claim",
                ["review_packet"],
                {"resulting_status": "resolved"},
            )
            conflict = read_object(temp_dir, "conflict", "conflict_001")

        self.assertEqual(conflict["conflicting_claims"], ["claim_a", "claim_b"])
        self.assertNotIn("deleted_claims", conflict)

    def test_lifecycle_review_preserves_previous_state_and_resulting_state(self):
        with TemporaryDirectory() as temp_dir:
            create_lifecycle_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "lifecycle_001",
                "Candidate Lifecycle",
                "Review",
                "accept",
            )
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Lifecycle transition accepted",
                ["review_packet"],
                {"resulting_status": "reviewed"},
            )
            lifecycle = read_object(temp_dir, "lifecycle", "lifecycle_001")

        self.assertEqual(lifecycle["previous_state"], "not_created")
        self.assertEqual(lifecycle["resulting_state"], "candidate")
        self.assertEqual(lifecycle["triggering_review_decision"], "review_001")
        self.assertTrue(lifecycle["audit_event"].startswith("audit_lifecycle_001"))

    def test_applying_review_decision_updates_review_object_status_to_applied(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            review = apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence supports Claim",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )
            applied_reviews = list_applied_reviews(temp_dir)

        self.assertEqual(review["status"], "applied")
        self.assertTrue(review["applied_to_target"])
        self.assertEqual(applied_reviews, ["review_001"])

    def test_applying_review_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence supports Claim",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "review_decision_applied")
        self.assertEqual(events[-1]["related_review"], "review_001")

    def test_target_state_change_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence supports Claim",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )
            events = list_audit_events(temp_dir)

        self.assertIn("review_target_state_changed", [event["event"] for event in events])

    def test_free_text_only_application_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "accept",
                    "",
                    [],
                    {},
                    reviewer_note="Looks good",
                )

    def test_selected_process_inside_review_application_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Review",
                "preserve_unknown",
            )

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "preserve_unknown",
                    "Unknown remains",
                    ["review_packet"],
                    {"selected_process": "casting"},
                )

    def test_reliability_score_inside_review_application_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_gap_fixture(temp_dir)
            create_review_candidate(
                temp_dir,
                "review_001",
                "unknown_001",
                "Unknown Value",
                "Review",
                "preserve_unknown",
            )

            with self.assertRaises(ReviewManagerError):
                apply_review_decision(
                    temp_dir,
                    "review_001",
                    "preserve_unknown",
                    "Unknown remains",
                    ["review_packet"],
                    {"reliability_score": 1.0},
                )

    def test_step_13b_does_not_create_views(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "claim_001", "Claim", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Evidence supports Claim",
                ["evidence_001"],
                {"resulting_status": "accepted"},
            )

            self.assertFalse((Path(temp_dir) / "views").exists())

    def test_step_13b_does_not_create_bom_table(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )

            self.assertFalse((Path(temp_dir) / "stores" / "bom" / "bom_table.json").exists())

    def test_policy_validator_still_passes_after_apply(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes_after_apply(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_review_candidate(temp_dir, "review_001", "item_001", "BOM Item", "Review", "accept")
            apply_review_decision(
                temp_dir,
                "review_001",
                "accept",
                "Review confirms item",
                ["evidence_001"],
                {"resulting_status": "confirmed"},
            )
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
