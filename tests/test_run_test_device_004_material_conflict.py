import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_004_material_conflict import (
    BOM_ITEM_ID,
    CLAIM_ABS_ID,
    CLAIM_PC_ID,
    CONFLICT_ID,
    EVIDENCE_ABS_ID,
    EVIDENCE_PC_ID,
    GAP_ID,
    SOURCE_A_ID,
    SOURCE_B_ID,
    UNKNOWN_ID,
    run_test_device_004_material_conflict,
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


def contains_key(value, target_key):
    if isinstance(value, dict):
        return any(key == target_key or contains_key(child, target_key) for key, child in value.items())
    if isinstance(value, list):
        return any(contains_key(child, target_key) for child in value)
    return False


class RunTestDevice004MaterialConflictTests(unittest.TestCase):
    def test_end_to_end_runner_creates_sources_and_material_evidence(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_004_material_conflict(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_A_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_B_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_ABS_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_PC_ID}.json").is_file())

    def test_material_claims_are_created_and_qualified(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            abs_claim = read_json(temp_dir, f"stores/claim/{CLAIM_ABS_ID}.json")
            pc_claim = read_json(temp_dir, f"stores/claim/{CLAIM_PC_ID}.json")

            self.assertEqual("qualified", abs_claim["status"])
            self.assertEqual("qualified", pc_claim["status"])
            self.assertEqual([EVIDENCE_ABS_ID], abs_claim["supporting_evidence"])
            self.assertEqual([EVIDENCE_PC_ID], pc_claim["supporting_evidence"])

    def test_bom_item_and_conflict_object_are_created(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            conflict = read_json(temp_dir, f"stores/conflict/{CONFLICT_ID}.json")

            self.assertEqual("BOM Item", item["object_type"])
            self.assertIn("supporting_claims", item)
            self.assertEqual("Conflict", conflict["object_type"])

    def test_conflict_preserves_both_material_claims_and_values(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            conflict = read_json(temp_dir, f"stores/conflict/{CONFLICT_ID}.json")

            self.assertIn(CLAIM_ABS_ID, conflict["conflicting_claims"])
            self.assertIn(CLAIM_PC_ID, conflict["conflicting_claims"])
            self.assertIn("ABS", conflict["conflicting_values"])
            self.assertIn("polycarbonate", conflict["conflicting_values"])
            self.assertIsNone(conflict["preferred_claim"])
            self.assertEqual("unresolved", conflict["resolution_rationale"])
            self.assertNotIn("deleted_claims", conflict)
            self.assertNotIn("deleted_conflicting_claims", conflict)
            self.assertNotIn("non_preferred_claims_deleted", conflict)

    def test_bom_material_state_is_conflict_or_unresolved(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            group = item["material_field_group"]

            self.assertEqual("material_conflict", group["material_status"])
            self.assertIn(CONFLICT_ID, group["material_conflicts"])
            self.assertEqual("conflicting", item["material_unknown"]["unknown_reason"])
            self.assertNotEqual("ABS", group["material_name"])
            self.assertNotEqual("polycarbonate", group["material_name"])

    def test_unknown_value_and_gap_report_are_created_for_conflict(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            unknown = read_json(temp_dir, f"stores/unknown_gap/{UNKNOWN_ID}.json")
            gap = read_json(temp_dir, f"stores/unknown_gap/{GAP_ID}.json")

            self.assertEqual("Unknown Value", unknown["object_type"])
            self.assertEqual("conflicting", unknown["unknown_reason"])
            self.assertEqual(CONFLICT_ID, unknown["related_conflict"])
            self.assertEqual("Gap Report", gap["object_type"])
            self.assertEqual(CONFLICT_ID, gap["related_conflict"])

    def test_runner_does_not_silently_choose_final_material(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")

            self.assertNotEqual("ABS", item["material_field_group"]["material_name"])
            self.assertNotEqual("polycarbonate", item["material_field_group"]["material_name"])

    def test_runner_preserves_process_and_score_boundaries(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            output_text = scanned_output_text(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")

            self.assertFalse(contains_key(item, "selected_process"))
            self.assertFalse(contains_key(item, "manufacturing_feasibility"))
            self.assertFalse(contains_key(item, "reliability_score"))
            self.assertNotIn("selected_process", output_text)
            self.assertNotIn("manufacturing_feasibility", output_text)
            self.assertNotIn("reliability_score", output_text)

    def test_expected_checks_audit_replay_readiness_suite_and_closure_pass(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_004_material_conflict(temp_dir)

            expected = read_json(temp_dir, "views/expected_checks_report.json")
            replay = read_json(temp_dir, "views/audit_replay_report.json")
            readiness = read_json(temp_dir, "views/readiness_report.json")

            self.assertTrue(expected["passed"])
            self.assertTrue(replay["passed"])
            self.assertEqual("ready_with_limitations", readiness["status"])
            self.assertTrue(report["fixture_suite"]["passed"])
            self.assertTrue(report["test_device_001_closure"]["passed"])

    def test_expected_checks_can_be_rerun_for_fixture_004(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            report = run_expected_checks(temp_dir, "test_device_004_material_conflict")

            self.assertTrue(report["passed"])
            self.assertEqual(0, report["failure_count"])

    def test_fixture_suite_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertTrue(report["passed"])

    def test_test_device_001_mvp_closure_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            report = run_mvp_closure_check(temp_dir, "test_device_001")

            self.assertTrue(report["passed"])

    def test_policy_validator_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_004_material_conflict(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
