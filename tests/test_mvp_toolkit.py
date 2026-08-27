import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.mvp_toolkit import (
    collect_mvp_status,
    collect_report_index,
    list_fixture_summary,
    run_core_checks,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import run_test_device_001
from scripts.run_test_device_002_material_known import run_test_device_002_material_known
from scripts.run_test_device_003_process_boundary import run_test_device_003_process_boundary
from scripts.run_test_device_004_material_conflict import run_test_device_004_material_conflict
from scripts.run_test_device_005_bad_source_exclusion import run_test_device_005_bad_source_exclusion
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def prepare_all_fixtures(root):
    run_test_device_001(root)
    run_test_device_002_material_known(root)
    run_test_device_003_process_boundary(root)
    run_test_device_004_material_conflict(root)
    run_test_device_005_bad_source_exclusion(root)
    run_fixture_suite(root)
    run_multi_fixture_e2e_suite(root)
    replay_audit(root)
    run_mvp_closure_check(root, "test_device_001")


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def snapshot_non_audit_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


class MvpToolkitTests(unittest.TestCase):
    def test_status_command_can_collect_mvp_status(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            status = collect_mvp_status(temp_dir)

            self.assertIn("current_phase", status)
            self.assertEqual(5, status["fixture_count"])
            self.assertEqual("passed", status["latest_multi_fixture_suite_status"]["status"])

    def test_list_fixture_summary_includes_all_five_fixtures(self):
        summary = list_fixture_summary(REPO_ROOT)

        self.assertGreaterEqual(summary["fixture_count"], 5)
        self.assertIn("test_device_001", summary["fixtures"])
        self.assertIn("test_device_002_material_known", summary["fixtures"])
        self.assertIn("test_device_003_process_boundary", summary["fixtures"])
        self.assertIn("test_device_004_material_conflict", summary["fixtures"])
        self.assertIn("test_device_005_bad_source_exclusion", summary["fixtures"])

    def test_report_index_includes_expected_paths_and_handles_missing_reports(self):
        with TemporaryDirectory() as temp_dir:
            index = collect_report_index(temp_dir)

            paths = {item["path"] for item in index["reports"]}
            self.assertIn("views/readiness_report.md", paths)
            self.assertIn("views/audit_replay_report.md", paths)
            self.assertIn("views/multi_fixture_e2e_report.md", paths)
            self.assertEqual(index["report_count"], index["missing_count"])

    def test_run_core_checks_returns_passed_when_existing_checks_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            report = run_core_checks(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("passed", report["status"])
            self.assertEqual(0, len(report["blocking_issues"]))

    def test_mvp_status_reports_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            run_core_checks(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "mvp_status_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "mvp_status_report.md").is_file())
            report = read_json(temp_dir, "views/mvp_status_report.json")
            self.assertEqual("passed", report["status"])

    def test_run_checks_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)

            run_core_checks(temp_dir)

            events = list_audit_events(temp_dir)
            self.assertTrue(any(event["event"] == "mvp_toolkit_run_checks" for event in events))

    def test_mvp_toolkit_does_not_directly_create_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            before = snapshot_non_audit_stores(temp_dir)

            run_core_checks(temp_dir)

            self.assertEqual(before, snapshot_non_audit_stores(temp_dir))

    def test_documentation_files_exist_and_state_required_boundaries(self):
        self.assertTrue((REPO_ROOT / "README.md").is_file())
        self.assertTrue((REPO_ROOT / "docs" / "usage_guide.md").is_file())
        self.assertTrue((REPO_ROOT / "docs" / "command_reference.md").is_file())
        self.assertTrue((REPO_ROOT / "docs" / "mvp_limitations.md").is_file())

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        usage = (REPO_ROOT / "docs" / "usage_guide.md").read_text(encoding="utf-8")
        commands = (REPO_ROOT / "docs" / "command_reference.md").read_text(encoding="utf-8")
        limitations = (REPO_ROOT / "docs" / "mvp_limitations.md").read_text(encoding="utf-8")

        self.assertIn("not an official complete BOM generator", readme)
        self.assertIn("Source -> Evidence -> Claim -> BOM Item", readme)
        self.assertIn("may be explicitly Unknown", readme)
        self.assertIn("Generated BOM-like views under `views/` are summaries only", readme)
        self.assertIn("ready_with_limitations", usage)
        self.assertIn("python -m scripts.multi_fixture_e2e_suite --root .", commands)
        self.assertIn("mock-only", limitations)
        self.assertIn("No manufacturing process selection", limitations)

    def test_existing_core_system_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_all_fixtures(temp_dir)
            run_core_checks(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_mvp_closure_check(temp_dir, "test_device_001")["passed"])


if __name__ == "__main__":
    unittest.main()
