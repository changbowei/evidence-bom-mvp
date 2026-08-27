import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_003_process_boundary import (
    BOM_ITEM_ID,
    CLAIM_MATERIAL_ID,
    CLAIM_PROCESS_WORDING_ID,
    EVIDENCE_MATERIAL_ID,
    EVIDENCE_PROCESS_WORDING_ID,
    SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE,
    SOURCE_ID,
    run_test_device_003_process_boundary,
)
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def read_text(root, relative_path):
    return (Path(root) / relative_path).read_text(encoding="utf-8", errors="replace")


def scanned_output_text(root):
    chunks = []
    for target in ("stores", "views"):
        target_path = Path(root) / target
        if not target_path.exists():
            continue
        for path in sorted(target_path.rglob("*")):
            if path.is_file():
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks)


def contains_key(value, target_key):
    if isinstance(value, dict):
        return any(key == target_key or contains_key(child, target_key) for key, child in value.items())
    if isinstance(value, list):
        return any(contains_key(child, target_key) for child in value)
    return False


class RunTestDevice003ProcessBoundaryTests(unittest.TestCase):
    def test_end_to_end_runner_creates_core_objects(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_003_process_boundary(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "extracted" / f"{report['artifact_id']}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_PROCESS_WORDING_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "claim" / f"{CLAIM_PROCESS_WORDING_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "bom" / f"{BOM_ITEM_ID}.json").is_file())

    def test_process_wording_claim_is_normal_qualified_claim(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            claim = read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_WORDING_ID}.json")

            self.assertEqual("Claim", claim["object_type"])
            self.assertEqual("qualified", claim["status"])
            self.assertEqual(SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE, claim["claim_type"])
            self.assertEqual([EVIDENCE_PROCESS_WORDING_ID], claim["supporting_evidence"])
            self.assertEqual("source_explicit_process_related_information", claim["target_field_or_relation"])

    def test_material_claim_is_qualified_and_supported(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")

            self.assertEqual("qualified", claim["status"])
            self.assertEqual([EVIDENCE_MATERIAL_ID], claim["supporting_evidence"])
            self.assertEqual("material_name", claim["claim_type"])
            self.assertEqual("ABS", claim["claim_value"])

    def test_bom_item_has_material_support_without_process_claim_integration(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            group = item["material_field_group"]

            self.assertIn("supporting_claims", item)
            self.assertNotIn(CLAIM_PROCESS_WORDING_ID, item["supporting_claims"])
            self.assertEqual("material_known", group["material_status"])
            self.assertEqual("ABS", group["material_name"])
            self.assertIn(CLAIM_MATERIAL_ID, group["material_claims"])
            self.assertIn(EVIDENCE_MATERIAL_ID, group["material_evidence"])

    def test_process_boundary_fields_are_absent_from_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")

            self.assertFalse(contains_key(item, "selected_process"))
            self.assertFalse(contains_key(item, "recommended_process"))
            self.assertFalse(contains_key(item, "manufacturing_feasibility"))
            self.assertFalse(contains_key(item, "process_selection"))
            self.assertFalse(contains_key(item, "process_recommendation"))

    def test_runner_does_not_create_forbidden_process_concepts(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            output_text = scanned_output_text(temp_dir)

            self.assertNotIn("selected_process", output_text)
            self.assertNotIn("recommended_process", output_text)
            self.assertNotIn("manufacturing_feasibility", output_text)
            self.assertNotIn("ProcessClaim", output_text)
            self.assertNotIn("ProcessEvidence", output_text)
            self.assertNotIn("ManufacturingProcessEntity", output_text)
            self.assertNotIn("Process Inference Agent", output_text)

    def test_downstream_handoff_view_preserves_claim_only_boundary(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            view = read_text(temp_dir, "views/downstream_handoff_view.md")

            self.assertIn(CLAIM_PROCESS_WORDING_ID, view)
            self.assertIn("source-explicit process-related", view.lower())
            self.assertNotIn("selected_process", view)
            self.assertNotIn("manufacturing_feasibility", view)

    def test_expected_checks_audit_replay_readiness_suite_and_closure_pass(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_003_process_boundary(temp_dir)

            expected = read_json(temp_dir, "views/expected_checks_report.json")
            replay = read_json(temp_dir, "views/audit_replay_report.json")
            readiness = read_json(temp_dir, "views/readiness_report.json")

            self.assertTrue(expected["passed"])
            self.assertTrue(replay["passed"])
            self.assertEqual("ready_with_limitations", readiness["status"])
            self.assertTrue(report["fixture_suite"]["passed"])
            self.assertTrue(report["test_device_001_closure"]["passed"])

    def test_expected_checks_can_be_rerun_for_fixture_003(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            report = run_expected_checks(temp_dir, "test_device_003_process_boundary")

            self.assertTrue(report["passed"])
            self.assertEqual(0, report["failure_count"])

    def test_fixture_suite_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertTrue(report["passed"])

    def test_test_device_001_mvp_closure_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            report = run_mvp_closure_check(temp_dir, "test_device_001")

            self.assertTrue(report["passed"])

    def test_policy_validator_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_003_process_boundary(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
