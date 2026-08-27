from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.bom_integrator import integrate_bom_item
from scripts.claim_creator import create_claim, update_claim_status
from scripts.evidence_creator import create_evidence
from scripts.material_evaluator import (
    MaterialEvaluatorError,
    initialize_material_unknown,
    list_material_states,
    read_bom_item,
    set_material_from_claim,
    set_material_unknown,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.validation_runner import run_validators


def create_evidence_fixture(root):
    raw = Path(root) / "raw_source.txt"
    raw.write_text("battery pack and ABS housing listed in source", encoding="utf-8")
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
        content="battery pack and ABS housing listed in source",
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


def create_material_claim(root, claim_id="claim_material", claim_type="material_name", status="qualified", evidence=True):
    if evidence:
        evidence_ids = ["evidence_001"]
        inference = None
    else:
        evidence_ids = []
        inference = "Candidate material inference awaiting review."
    create_claim(
        root=root,
        claim_id=claim_id,
        evidence_ids=evidence_ids,
        claim_statement="The source states the component material.",
        claim_type=claim_type,
        target_object="item_001",
        target_field_or_relation=claim_type,
        claim_value="ABS",
        inference_justification=inference,
    )
    if status != "candidate":
        return update_claim_status(root, claim_id, status, f"set {status}")
    return read_bom_item(root, "item_001")


class MaterialEvaluatorTests(unittest.TestCase):
    def test_can_initialize_material_unknown_for_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            item = initialize_material_unknown(temp_dir, "item_001", "not found")

        self.assertEqual(item["material_field_group"]["material_status"], "material_unknown")

    def test_material_unknown_has_unknown_reason_and_unknown_target(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            item = initialize_material_unknown(temp_dir, "item_001", "not found")
            unknown = item["material_unknown"]

        self.assertEqual(unknown["unknown_reason"], "not found")
        self.assertEqual(unknown["unknown_target"], "material field group")

    def test_material_field_group_is_present_after_initialization(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            item = initialize_material_unknown(temp_dir, "item_001", "not found")

        self.assertIn("material_field_group", item)
        self.assertIn("material_unknown", item["material_field_group"])

    def test_known_material_with_material_claim_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir)
            item = set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS"},
                "Material explicitly stated by Claim",
            )

        self.assertEqual(item["material_field_group"]["material_name"], "ABS")
        self.assertEqual(item["material_field_group"]["material_status"], "material_known")

    def test_known_material_without_support_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            with self.assertRaises(MaterialEvaluatorError):
                set_material_from_claim(
                    temp_dir,
                    "item_001",
                    [],
                    {"material_name": "ABS"},
                    "Unsupported material update",
                )

    def test_material_name_from_qualified_material_claim_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, status="qualified")
            item = set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS"},
                "Material explicitly stated by Claim",
            )

        self.assertEqual(item["material_field_group"]["material_claims"], ["claim_material"])

    def test_material_name_from_accepted_material_claim_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, status="accepted")
            item = set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS"},
                "Material explicitly stated by Claim",
            )

        self.assertEqual(item["material_field_group"]["material_name"], "ABS")

    def test_material_claim_with_missing_evidence_fails_unless_review_reference_is_provided(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, evidence=False)
            with self.assertRaises(MaterialEvaluatorError):
                set_material_from_claim(
                    temp_dir,
                    "item_001",
                    ["claim_material"],
                    {"material_name": "ABS"},
                    "Claim lacks Evidence",
                )

        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, evidence=False)
            item = set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS", "material_review": "review_001"},
                "Review supports material Claim",
            )

        self.assertEqual(item["material_field_group"]["material_review"], ["review_001"])

    def test_material_grade_without_grade_specific_support_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, claim_type="material_name")
            with self.assertRaises(MaterialEvaluatorError):
                set_material_from_claim(
                    temp_dir,
                    "item_001",
                    ["claim_material"],
                    {"material_name": "aluminum", "material_grade": "6061"},
                    "Grade not specifically supported",
                )

    def test_material_composition_without_support_fails(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, claim_type="material_name")
            with self.assertRaises(MaterialEvaluatorError):
                set_material_from_claim(
                    temp_dir,
                    "item_001",
                    ["claim_material"],
                    {"material_name": "stainless steel", "material_composition": "316"},
                    "Composition not specifically supported",
                )

    def test_coating_surface_finish_remains_separate_from_material_name(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir, claim_id="claim_material", claim_type="material_name")
            create_material_claim(temp_dir, claim_id="claim_coating", claim_type="coating_surface_finish")
            item = set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material", "claim_coating"],
                {"material_name": "ABS", "coating_surface_finish": "matte finish"},
                "Material and finish separately stated",
            )

        self.assertEqual(item["material_field_group"]["material_name"], "ABS")
        self.assertEqual(item["material_field_group"]["coating_surface_finish"], "matte finish")

    def test_material_update_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            set_material_unknown(temp_dir, "item_001", "not found", reason="No source states material")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "material_unknown_set")
        self.assertEqual(events[-1]["audited_object_type"], "BOM Item")

    def test_selected_process_inside_material_update_fails(self):
        self.assert_forbidden_update_key_fails("selected_process")

    def test_recommended_process_inside_material_update_fails(self):
        self.assert_forbidden_update_key_fails("recommended_process")

    def test_manufacturing_feasibility_inside_material_update_fails(self):
        self.assert_forbidden_update_key_fails("manufacturing_feasibility")

    def test_reliability_score_inside_material_update_fails(self):
        self.assert_forbidden_update_key_fails("reliability_score")

    def test_material_evaluator_does_not_create_views(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            set_material_unknown(temp_dir, "item_001", "not found", reason="No source states material")

        self.assertFalse((Path(temp_dir) / "views").exists())

    def test_material_evaluator_does_not_create_process_entities(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            set_material_unknown(temp_dir, "item_001", "not found", reason="No source states material")
            stores = sorted(path.name for path in (Path(temp_dir) / "stores").iterdir() if path.is_dir())

        self.assertNotIn("process", stores)
        self.assertNotIn("manufacturing_process", stores)

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir)
            set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS"},
                "Material explicitly stated by Claim",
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
            create_material_claim(temp_dir)
            set_material_from_claim(
                temp_dir,
                "item_001",
                ["claim_material"],
                {"material_name": "ABS"},
                "Material explicitly stated by Claim",
            )
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])

    def test_list_material_states(self):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            initialize_material_unknown(temp_dir, "item_001", "not found")
            states = list_material_states(temp_dir)

        self.assertEqual(states[0]["bom_item_id"], "item_001")
        self.assertEqual(states[0]["material_status"], "material_unknown")

    def assert_forbidden_update_key_fails(self, key):
        with TemporaryDirectory() as temp_dir:
            create_bom_fixture(temp_dir)
            create_material_claim(temp_dir)
            with self.assertRaises(MaterialEvaluatorError):
                set_material_from_claim(
                    temp_dir,
                    "item_001",
                    ["claim_material"],
                    {"material_name": "ABS", key: "forbidden"},
                    "Unsupported material update field",
                )


if __name__ == "__main__":
    unittest.main()
