import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.fixture_suite_runner import (
    check_fixture_boundary_intent,
    run_fixture_suite,
)
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import run_test_device_001
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"
NEW_FIXTURES = (
    "test_device_002_material_known",
    "test_device_003_process_boundary",
    "test_device_004_material_conflict",
    "test_device_005_bad_source_exclusion",
)


def prepare_suite_state(root):
    root_path = Path(root)
    shutil.copytree(REPO_ROOT / "fixtures", root_path / "fixtures")
    run_test_device_001(root_path)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def snapshot_knowledge_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


class FixtureSuiteRunnerTests(unittest.TestCase):
    def test_fixture_suite_runner_creates_reports_and_includes_all_fixtures(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views" / "fixture_suite_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "fixture_suite_report.md").is_file())
            self.assertEqual(5, report["fixture_count"])
            for fixture_id in ("test_device_001",) + NEW_FIXTURES:
                self.assertIn(fixture_id, report["fixtures"])

    def test_fixture_suite_runner_passes_when_structures_are_valid(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertEqual("passed", report["status"])
            self.assertEqual([], report["blocking_issues"])

    def test_missing_fixture_target_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            (Path(temp_dir) / "fixtures" / "test_device_002_material_known" / "target.md").unlink()

            report = run_fixture_suite(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_expected_negative_checks_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            (Path(temp_dir) / "fixtures" / "test_device_003_process_boundary" / "expected_negative_checks.md").unlink()

            report = run_fixture_suite(temp_dir)

            self.assertFalse(report["passed"])

    def test_test_device_001_closure_failure_blocks_suite(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            bom_path = Path(temp_dir) / "stores" / "bom" / "item_test_device_001_battery_pack.json"
            bom_path.unlink()

            report = run_fixture_suite(temp_dir)

            self.assertFalse(report["passed"])

    def test_material_known_fixture_intent_is_checked(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_002_material_known")

            self.assertTrue(result["passed"])
            self.assertTrue(result["details"]["mentions_known_material_support"])
            self.assertTrue(result["details"]["protects_unsupported_material"])

    def test_process_boundary_fixture_intent_is_checked(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_003_process_boundary")

            self.assertTrue(result["passed"])
            self.assertTrue(result["details"]["source_has_explicit_process_wording"])
            self.assertTrue(result["details"]["negative_protects_process_boundary"])

    def test_process_boundary_fixture_does_not_require_selected_process(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_003_process_boundary")

            self.assertTrue(result["details"]["expected_does_not_require_selected_output"])

    def test_material_conflict_fixture_requires_multiple_sources(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_004_material_conflict")

            self.assertTrue(result["passed"])
            self.assertGreaterEqual(result["details"]["source_file_count"], 2)

    def test_material_conflict_fixture_mentions_preserving_conflict(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_004_material_conflict")

            self.assertTrue(result["details"]["mentions_preserving_conflict"])

    def test_bad_source_fixture_mentions_excluded_source_cannot_produce_evidence(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            result = check_fixture_boundary_intent(temp_dir, "test_device_005_bad_source_exclusion")

            self.assertTrue(result["passed"])
            self.assertTrue(result["details"]["negative_blocks_excluded_source_evidence"])

    def test_suite_runner_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            before_count = len(list_audit_events(temp_dir))

            run_fixture_suite(temp_dir)

            self.assertEqual(before_count + 1, len(list_audit_events(temp_dir)))

    def test_suite_runner_does_not_create_knowledge_objects_for_additional_fixtures(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            before = snapshot_knowledge_stores(temp_dir)

            run_fixture_suite(temp_dir)

            after = snapshot_knowledge_stores(temp_dir)
            self.assertEqual(before, after)
            all_store_text = "\n".join("\n".join(files.values()) for files in after.values())
            for fixture_id in NEW_FIXTURES:
                self.assertNotIn(fixture_id, all_store_text)

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            run_fixture_suite(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            run_fixture_suite(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_mvp_closure_check_for_test_device_001_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)
            run_fixture_suite(temp_dir)

            self.assertTrue(run_mvp_closure_check(temp_dir)["passed"])

    def test_fixture_suite_report_json_summary(self):
        with TemporaryDirectory() as temp_dir:
            prepare_suite_state(temp_dir)

            run_fixture_suite(temp_dir)
            report = read_json(temp_dir, "views/fixture_suite_report.json")

            self.assertEqual("passed", report["status"])
            self.assertIn("policy_status", report)
            self.assertIn("validation_status", report)
            self.assertIn("test_device_001_closure_status", report)


if __name__ == "__main__":
    unittest.main()
