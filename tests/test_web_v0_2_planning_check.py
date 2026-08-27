from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_release_check import REQUIRED_DOCUMENTS, run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_v0_2_planning_check import (
    REQUIRED_WEB_DOCS,
    check_no_web_runtime_enabled,
    run_web_v0_2_planning_check,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
VALID_BOUNDARY_TEXT = """# Web Planning

Web search results are not Evidence.
Web Source Candidate is not Source.
no direct web-to-BOM.
no direct Evidence-to-BOM.
no manufacturing process selection.
AI remains candidate-only.
generated views are not source of truth.
Future disabled-by-default adapter notes are planning-only.
"""


def prepare_minimal_root(root):
    copy_policy(root)
    write_valid_planning_docs(root)
    write_baseline_reports(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (Path(root) / "stores" / store).mkdir(parents=True, exist_ok=True)
    (Path(root) / "scripts").mkdir(parents=True, exist_ok=True)


def copy_policy(root):
    target = Path(root) / "policies"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies" / "forbidden_terms.md", target / "forbidden_terms.md")


def copy_release_docs(root):
    for relative_path in REQUIRED_DOCUMENTS:
        source = REPO_ROOT / relative_path
        target = Path(root) / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def copy_web_docs(root):
    for relative_path in REQUIRED_WEB_DOCS:
        source = REPO_ROOT / relative_path
        target = Path(root) / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def write_valid_planning_docs(root):
    for relative_path in REQUIRED_WEB_DOCS:
        path = Path(root) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(VALID_BOUNDARY_TEXT, encoding="utf-8")


def write_planning_docs(root, text):
    for relative_path in REQUIRED_WEB_DOCS:
        path = Path(root) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def write_baseline_reports(root):
    views = Path(root) / "views"
    views.mkdir(parents=True, exist_ok=True)
    for file_name in ("mvp_release_report.json", "multi_fixture_e2e_report.json", "mvp_status_report.json"):
        (views / file_name).write_text(
            json.dumps({"status": "passed", "passed": True}) + "\n",
            encoding="utf-8",
        )


def snapshot_core_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = sorted(path.name for path in store_dir.glob("*.json")) if store_dir.exists() else []
    return snapshot


class WebV02PlanningCheckTests(unittest.TestCase):
    def test_required_web_planning_docs_exist(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)

            for relative_path in REQUIRED_WEB_DOCS:
                self.assertTrue((Path(temp_dir) / relative_path).is_file())

    def test_planning_checker_creates_json_report(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            run_web_v0_2_planning_check(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "web_v0_2_planning_report.json").is_file())

    def test_planning_checker_creates_markdown_report(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            run_web_v0_2_planning_check(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "web_v0_2_planning_report.md").is_file())

    def test_report_status_passes_for_valid_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(report["status"], "passed")

    def test_checker_fails_if_docs_omit_web_search_results_are_not_evidence(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            write_planning_docs(
                temp_dir,
                VALID_BOUNDARY_TEXT.replace("Web search results are not Evidence.", "Search output requires review."),
            )
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_direct_web_to_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / REQUIRED_WEB_DOCS[0]).write_text(
                VALID_BOUNDARY_TEXT + "\ndirect web-to-BOM is allowed.\n",
                encoding="utf-8",
            )
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_generated_views_are_source_of_truth(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / REQUIRED_WEB_DOCS[0]).write_text(
                VALID_BOUNDARY_TEXT + "\ngenerated views are source of truth.\n",
                encoding="utf-8",
            )
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_manufacturing_process_selection(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / REQUIRED_WEB_DOCS[0]).write_text(
                VALID_BOUNDARY_TEXT + "\nmanufacturing process selection is allowed.\n",
                encoding="utf-8",
            )
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_requests_get_is_introduced_in_scripts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / "scripts" / "bad_runtime.py").write_text("requests.get('https://example.test')\n", encoding="utf-8")
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_urllib_urlopen_is_introduced_in_scripts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / "scripts" / "bad_runtime.py").write_text("urllib.request.urlopen('https://example.test')\n", encoding="utf-8")
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_curl_or_wget_subprocess_usage_is_introduced_in_scripts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / "scripts" / "bad_runtime.py").write_text("subprocess.run(['curl', 'https://example.test'])\n", encoding="utf-8")
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_openai_api_key_is_introduced_as_required_runtime(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / "scripts" / "bad_runtime.py").write_text("OPENAI_API_KEY = 'required'\n", encoding="utf-8")
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_web_source_evidence_claim_bom_objects_are_created_during_planning(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            path = Path(temp_dir) / "stores" / "source" / "web_source_001.json"
            path.write_text(json.dumps({"object_type": "Source", "object_id": "web_source_001", "status": "candidate"}), encoding="utf-8")
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_allows_planning_only_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertTrue(report["passed"])

    def test_checker_allows_future_disabled_by_default_adapter_notes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / REQUIRED_WEB_DOCS[0]).write_text(
                VALID_BOUNDARY_TEXT + "\nA future adapter may be disabled-by-default.\n",
                encoding="utf-8",
            )
            report = run_web_v0_2_planning_check(temp_dir)

            self.assertTrue(report["passed"])

    def test_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            run_web_v0_2_planning_check(temp_dir)
            events = list_audit_events(temp_dir)

            self.assertEqual(events[-1]["event"], "web_v0_2_planning_check_run")

    def test_checker_does_not_create_source_evidence_claim_bom_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            before = snapshot_core_stores(temp_dir)
            run_web_v0_2_planning_check(temp_dir)
            after = snapshot_core_stores(temp_dir)

            self.assertEqual(before, after)

    def test_runtime_checker_detects_wget_marker(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            (Path(temp_dir) / "scripts" / "bad_runtime.py").write_text("subprocess.run(['wget', 'https://example.test'])\n", encoding="utf-8")
            report = check_no_web_runtime_enabled(temp_dir)

            self.assertFalse(report["passed"])


class WebV02PlanningBaselineIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = TemporaryDirectory()
        cls.root = Path(cls.temp_dir.name)
        copy_policy(cls.root)
        copy_release_docs(cls.root)
        copy_web_docs(cls.root)
        run_multi_fixture_e2e_suite(cls.root)
        cls.mvp_toolkit_report = run_core_checks(cls.root)
        cls.mvp_release_report = run_mvp_release_check(cls.root)
        cls.web_report = run_web_v0_2_planning_check(cls.root)
        cls.policy_report = scan_forbidden_patterns(
            cls.root,
            policy_path=REPO_ROOT / "policies" / "forbidden_terms.md",
        )
        cls.validation_report = run_validators(cls.root)
        cls.audit_replay_report = replay_audit(cls.root)
        cls.fixture_suite_report = run_fixture_suite(cls.root)
        cls.multi_fixture_report = run_multi_fixture_e2e_suite(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_policy_validator_still_passes(self):
        self.assertTrue(self.policy_report["passed"])

    def test_validation_runner_still_passes(self):
        self.assertTrue(self.validation_report["passed"])

    def test_audit_replay_still_passes(self):
        self.assertTrue(self.audit_replay_report["passed"])

    def test_fixture_suite_still_passes(self):
        self.assertTrue(self.fixture_suite_report["passed"])

    def test_multi_fixture_e2e_suite_still_passes(self):
        self.assertTrue(self.multi_fixture_report["passed"])

    def test_mvp_toolkit_run_checks_still_passes(self):
        self.assertTrue(self.mvp_toolkit_report["passed"])

    def test_mvp_release_check_still_passes(self):
        self.assertTrue(self.mvp_release_report["passed"])

    def test_web_v0_2_planning_check_still_passes(self):
        self.assertTrue(self.web_report["passed"])


if __name__ == "__main__":
    unittest.main()
