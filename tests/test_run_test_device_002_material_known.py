import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_002_material_known import (
    BOM_ITEM_ID,
    CLAIM_MATERIAL_ID,
    EVIDENCE_MATERIAL_ID,
    SOURCE_ID,
    run_test_device_002_material_known,
)
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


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


class RunTestDevice002MaterialKnownTests(unittest.TestCase):
    def test_end_to_end_runner_creates_core_objects(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_002_material_known(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "extracted" / f"{report['artifact_id']}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_MATERIAL_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "claim" / f"{CLAIM_MATERIAL_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "bom" / f"{BOM_ITEM_ID}.json").is_file())

    def test_material_claim_is_qualified_and_supported(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")

            self.assertEqual("qualified", claim["status"])
            self.assertEqual([EVIDENCE_MATERIAL_ID], claim["supporting_evidence"])
            self.assertEqual("material_name", claim["claim_type"])
            self.assertEqual("ABS", claim["claim_value"])

    def test_bom_item_has_known_material_with_claim_and_evidence_support(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            group = item["material_field_group"]

            self.assertIn("supporting_claims", item)
            self.assertEqual("material_known", group["material_status"])
            self.assertEqual("ABS", group["material_name"])
            self.assertIn(CLAIM_MATERIAL_ID, group["material_claims"])
            self.assertIn(EVIDENCE_MATERIAL_ID, group["material_evidence"])

    def test_material_grade_and_composition_are_not_inferred(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            group = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")["material_field_group"]

            self.assertNotEqual("ABS", group["material_grade"])
            self.assertNotEqual("ABS", group["material_composition"])
            self.assertIsInstance(group["material_grade"], dict)
            self.assertIsInstance(group["material_composition"], dict)
            self.assertEqual("unknown", group["material_grade"]["status"])
            self.assertEqual("unknown", group["material_composition"]["status"])

    def test_runner_preserves_process_boundary(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            output_text = scanned_output_text(temp_dir)

            self.assertNotIn("selected_process", output_text)
            self.assertNotIn("manufacturing_feasibility", output_text)
            self.assertNotIn("ProcessClaim", output_text)
            self.assertNotIn("ManufacturingProcessEntity", output_text)

    def test_expected_checks_audit_replay_readiness_suite_and_closure_pass(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_002_material_known(temp_dir)

            expected = read_json(temp_dir, "views/expected_checks_report.json")
            replay = read_json(temp_dir, "views/audit_replay_report.json")
            readiness = read_json(temp_dir, "views/readiness_report.json")

            self.assertTrue(expected["passed"])
            self.assertTrue(replay["passed"])
            self.assertEqual("ready_with_limitations", readiness["status"])
            self.assertTrue(report["fixture_suite"]["passed"])
            self.assertTrue(report["test_device_001_closure"]["passed"])

    def test_expected_checks_can_be_rerun_for_fixture_002(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            report = run_expected_checks(temp_dir, "test_device_002_material_known")

            self.assertTrue(report["passed"])
            self.assertEqual(0, report["failure_count"])

    def test_fixture_suite_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertTrue(report["passed"])

    def test_test_device_001_mvp_closure_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            report = run_mvp_closure_check(temp_dir, "test_device_001")

            self.assertTrue(report["passed"])

    def test_policy_validator_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_002_material_known(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
