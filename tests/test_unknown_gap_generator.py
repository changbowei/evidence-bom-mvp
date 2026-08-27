from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.bom_integrator import integrate_bom_item
from scripts.claim_creator import create_claim, update_claim_status
from scripts.evidence_creator import create_evidence
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.unknown_gap_generator import (
    UnknownGapError,
    create_gap_report,
    create_unknown_value,
    generate_material_unknown_gap,
    list_gap_reports,
    list_unknown_values,
    read_unknown_gap_object,
    validate_gap_report,
    validate_unknown_value,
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


def create_bom_fixture(root):
    create_evidence_fixture(root)
    create_claim(
        root=root,
        claim_id="claim_item",
        evidence_ids=["evidence_001"],
        claim_statement="The target device includes a battery pack.",
        claim_type="item_existence",
        target_object="target_device",
        target_field_or_relation="item_existence",
        claim_value="battery pack",
    )
    update_claim_status(root, "claim_item", "qualified", "Evidence is direct")
    return integrate_bom_item(
        root=root,
        bom_item_id="item_001",
        claim_ids=["claim_item"],
        item_name="battery pack",
        item_role="core_component",
        structural_type="Component",
    )


class UnknownGapGeneratorTests(unittest.TestCase):
    def test_can_create_unknown_value(self):
        with TemporaryDirectory() as temp_dir:
            unknown = create_unknown_value(
                temp_dir,
                "unknown_001",
                "item_001",
                "material_name",
                "not found",
            )

        self.assertEqual(unknown["object_type"], "Unknown Value")

    def test_unknown_value_is_stored_under_unknown_gap_store(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")
            path = Path(temp_dir) / "stores" / "unknown_gap" / "unknown_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_unknown_values(temp_dir), ["unknown_001"])

    def test_unknown_value_has_unknown_target(self):
        with TemporaryDirectory() as temp_dir:
            unknown = create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")

        self.assertEqual(unknown["unknown_target"], "item_001")

    def test_unknown_value_has_affected_field_or_relation(self):
        with TemporaryDirectory() as temp_dir:
            unknown = create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")

        self.assertEqual(unknown["affected_field_or_relation"], "material_name")

    def test_unknown_value_has_unknown_reason(self):
        with TemporaryDirectory() as temp_dir:
            unknown = create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")

        self.assertEqual(unknown["unknown_reason"], "not found")

    def test_unknown_value_rejects_blank_unknown_reason(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", " ")

    def test_unknown_value_rejects_blank_unknown_target(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_unknown_value(temp_dir, "unknown_001", " ", "material_name", "not found")

    def test_unknown_value_rejects_blank_affected_field_or_relation(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_unknown_value(temp_dir, "unknown_001", "item_001", " ", "not found")

    def test_blank_unknown_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "blank_unknown")

    def test_selected_process_inside_unknown_value_fails(self):
        with TemporaryDirectory() as temp_dir:
            unknown = {
                "object_type": "Unknown Value",
                "object_id": "unknown_001",
                "status": "open unknown",
                "unknown_target": "item_001",
                "affected_field_or_relation": "material_name",
                "unknown_reason": "not found",
                "related_objects": [{"selected_process": "casting"}],
                "related_conflict": None,
                "related_gap": None,
                "confidence": None,
                "human_review_decision": None,
            }

            with self.assertRaises(UnknownGapError):
                validate_unknown_value(temp_dir, unknown)

    def test_reliability_score_inside_unknown_value_fails(self):
        with TemporaryDirectory() as temp_dir:
            unknown = {
                "object_type": "Unknown Value",
                "object_id": "unknown_001",
                "status": "open unknown",
                "unknown_target": "item_001",
                "affected_field_or_relation": "material_name",
                "unknown_reason": "not found",
                "related_objects": [],
                "related_conflict": None,
                "related_gap": None,
                "confidence": None,
                "human_review_decision": None,
                "reliability_score": 0.8,
            }

            with self.assertRaises(UnknownGapError):
                validate_unknown_value(temp_dir, unknown)

    def test_can_create_gap_report(self):
        with TemporaryDirectory() as temp_dir:
            gap = create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )

        self.assertEqual(gap["object_type"], "Gap Report")

    def test_gap_report_is_stored_under_unknown_gap_store(self):
        with TemporaryDirectory() as temp_dir:
            create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )
            path = Path(temp_dir) / "stores" / "unknown_gap" / "gap_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_gap_reports(temp_dir), ["gap_001"])

    def test_gap_report_has_gap_target(self):
        with TemporaryDirectory() as temp_dir:
            gap = create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )

        self.assertEqual(gap["gap_target"], "item_001")

    def test_gap_report_has_gap_type(self):
        with TemporaryDirectory() as temp_dir:
            gap = create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )

        self.assertEqual(gap["gap_type"], "missing_material")

    def test_gap_report_has_missingness_description(self):
        with TemporaryDirectory() as temp_dir:
            gap = create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )

        self.assertEqual(gap["missingness_description"], "Material not found in Sources")

    def test_gap_report_has_impact(self):
        with TemporaryDirectory() as temp_dir:
            gap = create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )

        self.assertEqual(gap["impact"], "Blocks downstream analysis")

    def test_gap_report_rejects_missing_related_objects(self):
        with TemporaryDirectory() as temp_dir:
            gap = {
                "object_type": "Gap Report",
                "object_id": "gap_001",
                "status": "open gap",
                "gap_target": "item_001",
                "gap_type": "missing_material",
                "missingness_description": "Material not found",
                "impact": "Blocks downstream analysis",
                "related_unknown": None,
                "related_conflict": None,
                "applicability_context": "unknown",
                "human_review_decision": None,
            }

            with self.assertRaises(UnknownGapError):
                validate_gap_report(temp_dir, gap)

    def test_gap_report_rejects_blank_missingness_description(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_gap_report(
                    temp_dir,
                    "gap_001",
                    "item_001",
                    "missing_material",
                    " ",
                    "Blocks downstream analysis",
                )

    def test_gap_report_rejects_gap_filled_by_hallucination(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(UnknownGapError):
                create_gap_report(
                    temp_dir,
                    "gap_001",
                    "item_001",
                    "missing_material",
                    "Material not found",
                    "gap_filled_by_hallucination",
                )

    def test_material_unknown_can_generate_unknown_value_and_gap_report(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            result = generate_material_unknown_gap(temp_dir, "item_001")

        self.assertEqual(result["unknown_value"]["object_type"], "Unknown Value")
        self.assertEqual(result["gap_report"]["object_type"], "Gap Report")

    def test_material_unknown_gap_does_not_infer_material(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            result = generate_material_unknown_gap(temp_dir, "item_001")
            serialized = str(result)

        self.assertNotIn("'material_name': 'ABS'", serialized)
        self.assertNotIn("'material_grade':", serialized)

    def test_material_unknown_gap_does_not_create_selected_process(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            generate_material_unknown_gap(temp_dir, "item_001")
            unknown_gap_text = "\n".join(
                path.read_text(encoding="utf-8")
                for path in (Path(temp_dir) / "stores" / "unknown_gap").glob("*.json")
            )

        self.assertNotIn("selected_process", unknown_gap_text)

    def test_unknown_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "unknown_value_created")
        self.assertEqual(events[-1]["audited_object_type"], "Unknown Value")

    def test_gap_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
            )
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "gap_report_created")
        self.assertEqual(events[-1]["audited_object_type"], "Gap Report")

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")
            create_gap_report(
                temp_dir,
                "gap_001",
                "item_001",
                "missing_material",
                "Material not found in Sources",
                "Blocks downstream analysis",
                related_unknown="unknown_001",
            )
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
            generate_material_unknown_gap(temp_dir, "item_001")
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])

    def test_read_unknown_gap_object(self):
        with TemporaryDirectory() as temp_dir:
            create_unknown_value(temp_dir, "unknown_001", "item_001", "material_name", "not found")
            read_back = read_unknown_gap_object(temp_dir, "unknown_001")

        self.assertEqual(read_back["object_id"], "unknown_001")


if __name__ == "__main__":
    unittest.main()
