import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.multi_fixture_e2e_suite import (
    FIXTURE_IDS,
    collect_audit_replay_status,
    collect_fixture_suite_status,
    collect_test_device_001_closure_status,
    run_multi_fixture_e2e_suite,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import BOM_ITEM_ID as BOM_001, run_test_device_001
from scripts.run_test_device_002_material_known import (
    BOM_ITEM_ID as BOM_002,
    CLAIM_MATERIAL_ID as CLAIM_MATERIAL_002,
    EVIDENCE_MATERIAL_ID as EVIDENCE_MATERIAL_002,
    run_test_device_002_material_known,
)
from scripts.run_test_device_003_process_boundary import (
    BOM_ITEM_ID as BOM_003,
    CLAIM_PROCESS_WORDING_ID as CLAIM_PROCESS_003,
    run_test_device_003_process_boundary,
)
from scripts.run_test_device_004_material_conflict import (
    CLAIM_ABS_ID as CLAIM_ABS_004,
    CLAIM_PC_ID as CLAIM_PC_004,
    CONFLICT_ID as CONFLICT_004,
    run_test_device_004_material_conflict,
)
from scripts.run_test_device_005_bad_source_exclusion import (
    EVIDENCE_PREFIX as EVIDENCE_PREFIX_005,
    SOURCE_ID as SOURCE_005,
    run_test_device_005_bad_source_exclusion,
)
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def prepare_all_fixtures(root):
    run_test_device_001(root)
    run_test_device_002_material_known(root)
    run_test_device_003_process_boundary(root)
    run_test_device_004_material_conflict(root)
    run_test_device_005_bad_source_exclusion(root)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_non_audit_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


class MultiFixtureE2ESuiteTests(unittest.TestCase):
    def test_multi_fixture_suite_creates_reports_and_includes_all_fixtures(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views" / "multi_fixture_e2e_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "multi_fixture_e2e_report.md").is_file())
            self.assertEqual(len(FIXTURE_IDS), report["fixture_count"])
            self.assertEqual(set(FIXTURE_IDS), set(report["fixtures"]))

    def test_suite_passes_and_all_fixture_readiness_is_limited(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertEqual("passed", report["status"])
            for fixture in report["per_fixture_results"]:
                self.assertEqual("ready_with_limitations", fixture["readiness_status"]["status"])
                self.assertEqual(0, fixture["readiness_status"]["blocking_reason_count"])
                self.assertTrue(fixture["expected_checks_status"]["passed"])

    def test_fixture_specific_checks_cover_all_current_e2e_fixtures(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            report = run_multi_fixture_e2e_suite(temp_dir)
            by_id = {item["fixture_id"]: item for item in report["per_fixture_results"]}

            self.assertTrue(_check_passed(by_id["test_device_001"], "fixture_001_material_unknown"))
            self.assertTrue(_check_passed(by_id["test_device_002_material_known"], "fixture_002_material_claim_support"))
            self.assertTrue(_check_passed(by_id["test_device_002_material_known"], "fixture_002_no_grade_inference"))
            self.assertTrue(_check_passed(by_id["test_device_003_process_boundary"], "fixture_003_boundary_outputs_absent"))
            self.assertTrue(_check_passed(by_id["test_device_004_material_conflict"], "fixture_004_abs_claim_preserved"))
            self.assertTrue(_check_passed(by_id["test_device_005_bad_source_exclusion"], "fixture_005_no_evidence"))

    def test_missing_fixture_003_process_claim_fails_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            (Path(temp_dir) / "stores" / "claim" / f"{CLAIM_PROCESS_003}.json").unlink()

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(_fixture_passed(report, "test_device_003_process_boundary"))

    def test_fixture_003_process_boundary_violation_fails_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            item_path = f"stores/bom/{BOM_003}.json"
            item = read_json(temp_dir, item_path)
            item["selected_process"] = "not allowed"
            write_json(temp_dir, item_path, item)

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(report["policy_status"]["passed"])

    def test_fixture_004_missing_conflict_fails_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            (Path(temp_dir) / "stores" / "conflict" / f"{CONFLICT_004}.json").unlink()

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(_fixture_passed(report, "test_device_004_material_conflict"))

    def test_fixture_004_missing_conflicting_claim_fails_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            (Path(temp_dir) / "stores" / "claim" / f"{CLAIM_PC_004}.json").unlink()

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(_fixture_passed(report, "test_device_004_material_conflict"))
            conflict = read_json(temp_dir, f"stores/conflict/{CONFLICT_004}.json")
            self.assertIn(CLAIM_ABS_004, conflict["conflicting_claims"])

    def test_fixture_005_unexpected_evidence_fails_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            evidence_id = f"{EVIDENCE_PREFIX_005}unexpected"
            write_json(
                temp_dir,
                f"stores/evidence/{evidence_id}.json",
                {
                    "object_type": "Evidence",
                    "object_id": evidence_id,
                    "status": "candidate",
                },
            )

            report = run_multi_fixture_e2e_suite(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(_fixture_passed(report, "test_device_005_bad_source_exclusion"))

    def test_suite_runner_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            before_count = len(list_audit_events(temp_dir))

            run_multi_fixture_e2e_suite(temp_dir)

            self.assertEqual(before_count + 1, len(list_audit_events(temp_dir)))

    def test_suite_runner_does_not_directly_mutate_non_audit_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            before = snapshot_non_audit_stores(temp_dir)

            run_multi_fixture_e2e_suite(temp_dir)

            self.assertEqual(before, snapshot_non_audit_stores(temp_dir))

    def test_policy_validation_audit_fixture_suite_and_closure_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            run_multi_fixture_e2e_suite(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(collect_audit_replay_status(temp_dir)["passed"])
            self.assertTrue(collect_fixture_suite_status(temp_dir)["passed"])
            self.assertTrue(collect_test_device_001_closure_status(temp_dir)["passed"])

    def test_report_contains_fixture_005_exclusion_summary(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            run_multi_fixture_e2e_suite(temp_dir)
            report = read_json(temp_dir, "views/multi_fixture_e2e_report.json")
            source = read_json(temp_dir, f"stores/source/{SOURCE_005}.json")

            self.assertEqual("excluded", source["status"])
            self.assertIn("test_device_005_bad_source_exclusion", report["fixtures"])

    def test_fixture_001_and_002_expected_objects_are_checked(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            run_multi_fixture_e2e_suite(temp_dir)

            self.assertTrue((Path(temp_dir) / "stores" / "bom" / f"{BOM_001}.json").is_file())
            item = read_json(temp_dir, f"stores/bom/{BOM_002}.json")
            group = item["material_field_group"]
            self.assertEqual("ABS", group["material_name"])
            self.assertIn(CLAIM_MATERIAL_002, group["material_claims"])
            self.assertIn(EVIDENCE_MATERIAL_002, group["material_evidence"])


def _check_passed(fixture_result, check_name):
    for check in fixture_result["fixture_specific_checks"]:
        if check["check_name"] == check_name:
            return check["passed"]
    return False


def _fixture_passed(report, fixture_id):
    for fixture in report["per_fixture_results"]:
        if fixture["fixture_id"] == fixture_id:
            return fixture["passed"]
    return False


if __name__ == "__main__":
    unittest.main()
