import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.mvp_release_check import (
    RELEASE_CANDIDATE,
    RELEASE_RECOMMENDATION,
    check_ai_provider_not_enabled,
    check_core_reports,
    check_forbidden_release_boundaries,
    check_multi_fixture_status,
    check_release_documentation,
    run_mvp_release_check,
)
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def prepare_release_state(root):
    root_path = Path(root)
    for file_name in ("README.md",):
        shutil.copy2(REPO_ROOT / file_name, root_path / file_name)
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
    if not (root_path / "views" / "mvp_status_report.json").is_file():
        run_core_checks(root_path)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_text(root, relative_path, text):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_knowledge_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


class MvpReleaseCheckTests(unittest.TestCase):
    def test_release_checker_creates_reports_and_recommends_tag(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)

            report = run_mvp_release_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(RELEASE_CANDIDATE, report["release_candidate"])
            self.assertEqual(RELEASE_RECOMMENDATION, report["release_recommendation"])
            self.assertTrue((Path(temp_dir) / "views" / "mvp_release_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "mvp_release_report.md").is_file())

    def test_documentation_checks_include_required_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)

            checks = check_release_documentation(temp_dir)
            names = {check["check_name"] for check in checks["checks"]}

            self.assertTrue(checks["passed"])
            self.assertIn("document:README.md", names)
            self.assertIn("document:docs/usage_guide.md", names)
            self.assertIn("document:docs/mvp_limitations.md", names)

    def test_report_checks_include_required_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)

            checks = check_core_reports(temp_dir)
            names = {check["check_name"] for check in checks["checks"]}

            self.assertTrue(checks["passed"])
            self.assertIn("report:views/multi_fixture_e2e_report.json", names)
            self.assertIn("report:views/mvp_status_report.json", names)

    def test_multi_fixture_status_represents_all_fixtures_and_limited_readiness(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)

            status = check_multi_fixture_status(temp_dir)

            self.assertTrue(status["passed"])
            self.assertEqual(5, status["fixture_count"])
            self.assertEqual(5, len(status["readiness_summary"]))
            for item in status["readiness_summary"]:
                self.assertEqual("ready_with_limitations", item["status"])

    def test_release_checker_detects_missing_readme(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            (Path(temp_dir) / "README.md").unlink()

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])
            self.assertNotEqual(RELEASE_RECOMMENDATION, report["release_recommendation"])

    def test_release_checker_detects_view_truth_authority(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_text(temp_dir, "views/evidence_bom_view.md", "generated_view: true\nsource_of_truth: true\n")

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(check_forbidden_release_boundaries(temp_dir)["passed"])

    def test_release_checker_detects_selected_process_in_store(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            data = read_json(temp_dir, "stores/bom/item_test_device_001_battery_pack.json")
            data["selected_process"] = "not allowed"
            write_json(temp_dir, "stores/bom/item_test_device_001_battery_pack.json", data)

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_release_checker_detects_manufacturing_feasibility_in_view(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_text(temp_dir, "views/bad_view.md", "manufacturing_feasibility: not allowed\n")

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_release_checker_detects_reliability_score(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_json(temp_dir, "stores/lifecycle/bad_score.json", {"reliability_score": 1})

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_release_checker_detects_process_claim_marker(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_json(temp_dir, "stores/lifecycle/ProcessClaim_marker.json", {"object_type": "Candidate Lifecycle"})

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_release_checker_detects_real_provider_client_file(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_text(temp_dir, "scripts/openai_client.py", "# provider client\n")

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(check_ai_provider_not_enabled(temp_dir)["passed"])

    def test_release_checker_detects_required_api_key_variable(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            write_text(temp_dir, "scripts/provider_config.py", "OPENAI_API_KEY = 'required'\n")

            report = run_mvp_release_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_release_checker_allows_mock_provider_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)

            status = check_ai_provider_not_enabled(temp_dir)

            self.assertTrue(status["passed"])
            self.assertTrue(status["mock_provider_allowed"])
            self.assertTrue(status["candidate_only"])

    def test_release_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            before_count = len(list_audit_events(temp_dir))

            run_mvp_release_check(temp_dir)

            self.assertEqual(before_count + 1, len(list_audit_events(temp_dir)))
            self.assertTrue(any(event["event"] == "mvp_release_check_run" for event in list_audit_events(temp_dir)))

    def test_release_checker_does_not_create_core_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            before = snapshot_knowledge_stores(temp_dir)

            run_mvp_release_check(temp_dir)

            self.assertEqual(before, snapshot_knowledge_stores(temp_dir))

    def test_existing_core_checks_still_pass_after_release_check(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_state(temp_dir)
            run_mvp_release_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_closure_check(temp_dir, "test_device_001")["passed"])


if __name__ == "__main__":
    unittest.main()
