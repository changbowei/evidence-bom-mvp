import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter_planning_check import (
    PLANNING_STAGE,
    REQUIRED_LIVE_SEARCH_DOCS,
    run_live_search_adapter_planning_check,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_live_search_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def replace_in_live_docs(root, old, new):
    for relative_path in REQUIRED_LIVE_SEARCH_DOCS:
        path = Path(root) / relative_path
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def snapshot_store(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class LiveSearchAdapterPlanningCheckTests(unittest.TestCase):
    def test_required_live_search_planning_docs_exist(self):
        for relative_path in REQUIRED_LIVE_SEARCH_DOCS:
            self.assertTrue((REPO_ROOT / relative_path).is_file(), relative_path)

    def test_planning_checker_creates_reports_and_passes_for_valid_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            self.assertEqual(PLANNING_STAGE, report["planning_stage"])
            self.assertTrue((Path(temp_dir) / "views/live_search_adapter_planning_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/live_search_adapter_planning_report.md").is_file())
            written = read_json(temp_dir, "views/live_search_adapter_planning_report.json")
            self.assertEqual("passed", written["status"])

    def test_checker_fails_if_docs_omit_disabled_by_default(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            replace_in_live_docs(temp_dir, "disabled by default", "operator gated")

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_background_search_allowed(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            (Path(temp_dir) / "docs/live_search_adapter_plan.md").write_text(
                (Path(temp_dir) / "docs/live_search_adapter_plan.md").read_text(encoding="utf-8")
                + "\nBackground search may run automatically.\n",
                encoding="utf-8",
            )

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_release_checks_run_live_search(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            (Path(temp_dir) / "docs/live_search_disabled_by_default_policy.md").write_text(
                (Path(temp_dir) / "docs/live_search_disabled_by_default_policy.md").read_text(encoding="utf-8")
                + "\nRelease checks run live search automatically.\n",
                encoding="utf-8",
            )

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_snippets_urls_or_rank_are_evidence_or_authority(self):
        cases = (
            ("snippets are not Evidence", "snippets are Evidence"),
            ("URLs are not Evidence", "URLs are Evidence"),
            ("Rank is not authority", "Rank is authority"),
        )
        for old, new in cases:
            with self.subTest(new=new), TemporaryDirectory() as temp_dir:
                prepare_live_search_root(temp_dir)
                replace_in_live_docs(temp_dir, old, new)

                report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

                self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_direct_object_creation(self):
        cases = (
            ("No direct Source creation", "Direct Source creation is allowed"),
            ("No direct Evidence creation", "Direct Evidence creation is allowed"),
            ("No Claim creation", "Claim creation is allowed"),
            ("No BOM creation", "BOM creation is allowed"),
        )
        for old, new in cases:
            with self.subTest(new=new), TemporaryDirectory() as temp_dir:
                prepare_live_search_root(temp_dir)
                replace_in_live_docs(temp_dir, old, new)

                report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

                self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_omit_provenance_metadata(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            replace_in_live_docs(temp_dir, "Provenance metadata is required", "Traceability metadata is recorded")

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_api_keys_required_in_baseline(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            (Path(temp_dir) / "docs/live_search_disabled_by_default_policy.md").write_text(
                (Path(temp_dir) / "docs/live_search_disabled_by_default_policy.md").read_text(encoding="utf-8")
                + "\nBaseline requires API keys.\n",
                encoding="utf-8",
            )

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_network_or_search_client_patterns_are_introduced(self):
        cases = (
            "requests.get('https://example.invalid')\n",
            "urllib.request.urlopen('https://example.invalid')\n",
            "httpx = object()\n",
            "aiohttp = object()\n",
            "BING_API_KEY = 'required'\n",
        )
        for content in cases:
            with self.subTest(content=content), TemporaryDirectory() as temp_dir:
                prepare_live_search_root(temp_dir)
                (Path(temp_dir) / "scripts/bad_live_search_runtime.py").write_text(content, encoding="utf-8")

                report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

                self.assertFalse(report["passed"])

    def test_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)
            after_events = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(before.issubset({event["object_id"] for event in after_events}))
            self.assertTrue(any(event.get("event") == "live_search_adapter_planning_check_run" for event in after_events))

    def test_checker_does_not_create_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom", "review")
            before = {store: snapshot_store(temp_dir, store) for store in stores}

            report = run_live_search_adapter_planning_check(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            self.assertEqual(before, {store: snapshot_store(temp_dir, store) for store in stores})

    def test_existing_baselines_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_live_search_root(temp_dir)

            self.assertTrue(run_web_search_mock_release_check(temp_dir, include_baseline=False)["passed"])
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
