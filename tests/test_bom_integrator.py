from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.bom_integrator import (
    BomIntegratorError,
    integrate_bom_item,
    list_bom_items,
    read_bom_item,
    update_bom_item_status,
    validate_bom_item_object,
)
from scripts.claim_creator import create_claim, update_claim_status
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


def create_claim_fixture(root, status="qualified", evidence=True, claim_id="claim_001"):
    if evidence:
        create_evidence_fixture(root)
        claim = create_claim(
            root=root,
            claim_id=claim_id,
            evidence_ids=["evidence_001"],
            claim_statement="The target device includes a battery pack.",
            claim_type="item_existence",
            target_object="target_device",
            target_field_or_relation="item_existence",
            claim_value="battery pack",
        )
    else:
        claim = create_claim(
            root=root,
            claim_id=claim_id,
            evidence_ids=[],
            claim_statement="The target device may include a battery pack.",
            claim_type="item_existence",
            target_object="target_device",
            target_field_or_relation="item_existence",
            claim_value="battery pack",
            inference_justification="Candidate inference for later review.",
        )
    if status != "candidate":
        claim = update_claim_status(root, claim_id, status, f"set {status}")
    return claim


def integrate_basic_item(root, **overrides):
    if "claim_ids" not in overrides:
        create_claim_fixture(root, "qualified")
    values = {
        "root": root,
        "bom_item_id": "item_001",
        "claim_ids": ["claim_001"],
        "item_name": "battery pack",
        "item_role": "core_component",
        "structural_type": "Component",
        "status": "candidate",
        "applicability": "unknown",
    }
    values.update(overrides)
    return integrate_bom_item(**values)


class BomIntegratorTests(unittest.TestCase):
    def test_can_create_bom_item_from_qualified_claim(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)
            read_back = read_bom_item(temp_dir, "item_001")

        self.assertEqual(item["object_type"], "BOM Item")
        self.assertEqual(read_back["object_id"], "item_001")

    def test_can_create_bom_item_from_accepted_claim(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "accepted")
            item = integrate_basic_item(temp_dir, claim_ids=["claim_001"])

        self.assertEqual(item["supporting_claims"], ["claim_001"])

    def test_candidate_claim_cannot_create_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "candidate")
            with self.assertRaises(BomIntegratorError):
                integrate_basic_item(temp_dir, claim_ids=["claim_001"])

    def test_rejected_claim_cannot_create_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "rejected")
            with self.assertRaises(BomIntegratorError):
                integrate_basic_item(temp_dir, claim_ids=["claim_001"])

    def test_missing_claim_id_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(BomIntegratorError):
                integrate_basic_item(temp_dir, claim_ids=["missing_claim"])

    def test_empty_claim_ids_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(BomIntegratorError):
                integrate_basic_item(temp_dir, claim_ids=[])

    def test_bom_item_is_stored_under_bom_store(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            path = Path(temp_dir) / "stores" / "bom" / "item_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_bom_items(temp_dir), ["item_001"])

    def test_bom_item_has_supporting_claims(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)

        self.assertEqual(item["supporting_claims"], ["claim_001"])

    def test_bom_item_has_material_unknown_or_material_field_group(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)

        self.assertIn("material_unknown", item)
        self.assertIn("material_field_group", item)
        self.assertEqual(item["material_unknown"]["unknown_reason"], "not yet evaluated")

    def test_bom_item_does_not_contain_direct_evidence_shortcut(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)

        for field in ["evidence", "evidence_refs", "supporting_evidence", "source_evidence", "raw_evidence"]:
            self.assertNotIn(field, item)

    def test_selected_process_inside_bom_item_fails(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)
            item["selected_process"] = "casting"

            with self.assertRaises(BomIntegratorError):
                validate_bom_item_object(temp_dir, item)

    def test_reliability_score_inside_bom_item_fails(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir)
            item["reliability_score"] = 0.4

            with self.assertRaises(BomIntegratorError):
                validate_bom_item_object(temp_dir, item)

    def test_confirmed_bom_item_with_evidence_supported_claim_passes(self):
        with TemporaryDirectory() as temp_dir:
            item = integrate_basic_item(temp_dir, status="confirmed")

        self.assertEqual(item["status"], "confirmed")

    def test_confirmed_bom_item_with_only_inference_justification_fails_without_review_reference(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "qualified", evidence=False)
            with self.assertRaises(BomIntegratorError):
                integrate_basic_item(temp_dir, claim_ids=["claim_001"], status="confirmed")

    def test_confirmed_bom_item_with_review_reference_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "qualified", evidence=False)
            item = integrate_basic_item(
                temp_dir,
                claim_ids=["claim_001"],
                status="confirmed",
                review_reference="review_001",
            )

        self.assertEqual(item["human_review_decisions"], ["review_001"])

    def test_bom_item_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "bom_item_created")
        self.assertEqual(events[-1]["audited_object_type"], "BOM Item")

    def test_bom_item_creation_creates_minimal_candidate_lifecycle_object(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            lifecycle_files = sorted((Path(temp_dir) / "stores" / "lifecycle").glob("*.json"))

        self.assertEqual(len(lifecycle_files), 1)
        self.assertIn("lifecycle_item_001", lifecycle_files[0].stem)

    def test_bom_item_status_update_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            update_bom_item_status(temp_dir, "item_001", "confirmed", "Evidence-supported Claim")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "bom_item_status_changed")
        self.assertEqual(events[-1]["audited_object_type"], "BOM Item")

    def test_bom_item_status_update_creates_lifecycle_transition(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            update_bom_item_status(temp_dir, "item_001", "confirmed", "Evidence-supported Claim")
            lifecycle_files = sorted((Path(temp_dir) / "stores" / "lifecycle").glob("*.json"))

        self.assertEqual(len(lifecycle_files), 2)

    def test_bom_item_integration_does_not_create_views(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            views_dir = Path(temp_dir) / "views"

        self.assertFalse(views_dir.exists())

    def test_bom_item_integration_does_not_create_claim_objects(self):
        with TemporaryDirectory() as temp_dir:
            create_claim_fixture(temp_dir, "qualified")
            before = sorted((Path(temp_dir) / "stores" / "claim").glob("*.json"))
            integrate_basic_item(temp_dir, claim_ids=["claim_001"])
            after = sorted((Path(temp_dir) / "stores" / "claim").glob("*.json"))

        self.assertEqual(before, after)

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            integrate_basic_item(temp_dir)
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
