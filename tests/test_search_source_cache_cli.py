import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import get_live_search_adapter_config, run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_source_cache_cli import (
    SearchSourceCacheCLIError,
    build_mock_cache_plan,
    check_no_downstream_objects,
    collect_cache_status,
    execute_confirmed_mock_cache,
    validate_mock_cache_plan,
    verify_cached_source_boundary,
)
from scripts.search_source_registration_cli import build_source_registration_plan, register_selected_candidate
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import get_fetch_adapter_config, run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_source_candidate_packet_mock_search_001"
CANDIDATE_ID = f"{PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_search_registration_cache_test_001"
ARTIFACT_ID = "web_cache_artifact_source_web_search_registration_cache_test_001_000001"
INPUT_FILE = "fixtures/web_device_001_candidate_conversion/saved_webpage.txt"


def prepare_root(root):
    root_path = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root_path / "stores" / store).mkdir(parents=True, exist_ok=True)
    for directory in ("sources/web_cache", "extracted", "views", "policies", "fixtures/web_device_001_candidate_conversion"):
        (root_path / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies/forbidden_terms.md", root_path / "policies/forbidden_terms.md")
    shutil.copy2(REPO_ROOT / f"stores/lifecycle/{PACKET_ID}.json", root_path / f"stores/lifecycle/{PACKET_ID}.json")
    shutil.copy2(REPO_ROOT / INPUT_FILE, root_path / INPUT_FILE)
    registration = build_source_registration_plan(root_path, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
    result = register_selected_candidate(root_path, registration, confirm_registration=True)
    if not result["passed"]:
        raise AssertionError(result)


def snapshot(root, relative):
    path = Path(root) / relative
    if not path.exists():
        return {}
    return {item.relative_to(path).as_posix(): item.read_text(encoding="utf-8") for item in sorted(path.rglob("*")) if item.is_file()}


class SearchSourceCacheCLITests(unittest.TestCase):
    def test_status_is_structured_and_reports_pending_disabled_state(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            before = snapshot(temp_dir, "stores")
            status = collect_cache_status(temp_dir, SOURCE_ID)

            self.assertTrue(status["passed"])
            self.assertTrue(status["source_found"])
            self.assertEqual("not_cached", status["source_cache_status"])
            self.assertEqual("pending", status["qualification_status"])
            self.assertFalse(status["evidence_eligible"])
            self.assertFalse(status["live_fetch_enabled"])
            self.assertFalse(status["network_access_allowed"])
            self.assertFalse(status["live_search_enabled"])
            self.assertEqual(before, snapshot(temp_dir, "stores"))

    def test_plan_requires_explicit_inputs_and_is_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            for args in (("", INPUT_FILE, ARTIFACT_ID), (SOURCE_ID, "", ARTIFACT_ID), (SOURCE_ID, INPUT_FILE, "")):
                with self.assertRaises(SearchSourceCacheCLIError):
                    build_mock_cache_plan(temp_dir, *args)
            before_source = snapshot(temp_dir, "stores/source")
            before_cache = snapshot(temp_dir, "sources/web_cache")
            before_audit = snapshot(temp_dir, "stores/audit")

            plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)

            self.assertFalse(plan["cache_confirmed"])
            self.assertFalse(plan["live_fetch_performed"])
            self.assertTrue(plan["cache_only"])
            self.assertEqual(before_source, snapshot(temp_dir, "stores/source"))
            self.assertEqual(before_cache, snapshot(temp_dir, "sources/web_cache"))
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_unconfirmed_cache_is_blocked_without_artifact_or_source_update(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
            before_source = snapshot(temp_dir, "stores/source")
            before_cache = snapshot(temp_dir, "sources/web_cache")
            before_audit = snapshot(temp_dir, "stores/audit")

            result = execute_confirmed_mock_cache(temp_dir, plan)

            self.assertEqual("blocked", result["status"])
            self.assertFalse(result["passed"])
            self.assertFalse(result["cache_artifact_created"])
            self.assertEqual(before_source, snapshot(temp_dir, "stores/source"))
            self.assertEqual(before_cache, snapshot(temp_dir, "sources/web_cache"))
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_confirmed_cache_creates_provenance_and_keeps_source_unqualified(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
            result = execute_confirmed_mock_cache(temp_dir, plan, confirm_cache=True)
            metadata = json.loads((Path(temp_dir) / f"sources/web_cache/{ARTIFACT_ID}.json").read_text(encoding="utf-8"))
            source = json.loads((Path(temp_dir) / f"stores/source/{SOURCE_ID}.json").read_text(encoding="utf-8"))

            self.assertTrue(result["passed"])
            self.assertTrue((Path(temp_dir) / f"sources/web_cache/{ARTIFACT_ID}.txt").is_file())
            self.assertTrue(metadata["content_sha256"])
            self.assertEqual("cached", metadata["cache_status"])
            self.assertEqual("captured", metadata["provenance_status"])
            self.assertEqual("not_evidence", metadata["evidence_status"])
            self.assertEqual("not_extracted", metadata["extraction_status"])
            self.assertEqual("cached", source["cache_status"])
            self.assertEqual("captured", source["provenance_status"])
            self.assertEqual("pending", source["qualification_status"])
            self.assertEqual("not_extracted", source["extraction_status"])
            self.assertFalse(source["evidence_eligible"])
            self.assertIsNot(source.get("source_of_truth"), True)
            self.assertTrue(verify_cached_source_boundary(temp_dir, SOURCE_ID, ARTIFACT_ID)["passed"])

    def test_cache_creates_no_downstream_artifacts_or_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
            execute_confirmed_mock_cache(temp_dir, plan, confirm_cache=True)
            downstream = check_no_downstream_objects(temp_dir, SOURCE_ID)

            self.assertTrue(downstream["passed"])
            self.assertTrue(all(count == 0 for count in downstream["counts"].values()))
            self.assertFalse(any((Path(temp_dir) / "extracted").glob("*")))
            for store in ("evidence", "claim", "bom", "conflict", "unknown_gap", "review"):
                self.assertFalse(any((Path(temp_dir) / "stores" / store).glob("*.json")))

    def test_plan_validation_rejects_policy_boundary_fields(self):
        cases = (("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1))
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_root(temp_dir)
                plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
                plan[field] = value
                self.assertFalse(validate_mock_cache_plan(temp_dir, plan)["passed"])

    def test_success_writes_reports_and_existing_cache_audits(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            before = len(list_audit_events(temp_dir))
            plan = build_mock_cache_plan(temp_dir, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
            result = execute_confirmed_mock_cache(temp_dir, plan, confirm_cache=True)
            events = list_audit_events(temp_dir)

            self.assertTrue(result["passed"])
            self.assertTrue((Path(temp_dir) / "views/search_source_cache_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_source_cache_report.md").is_file())
            self.assertGreaterEqual(len(events), before + 3)
            self.assertTrue(any(item.get("event") == "web_cache_artifact_created" for item in events))
            self.assertTrue(any(item.get("event") == "web_source_cache_status_updated" for item in events))
            self.assertTrue(any(item.get("event") == "search_source_cache_demo_run" for item in events))

    def test_disabled_adapters_and_existing_baselines_still_pass(self):
        self.assertFalse(get_fetch_adapter_config(REPO_ROOT)["live_fetch_enabled"])
        self.assertFalse(get_live_search_adapter_config(REPO_ROOT)["live_search_enabled"])
        self.assertTrue(run_web_fetch_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_live_search_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_web_search_mock_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_search_demo_closure(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_v0_2_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_fast_checks(REPO_ROOT)["passed"])
        self.assertTrue(run_web_checks(REPO_ROOT)["passed"])
        self.assertTrue(run_acceptance_checks(REPO_ROOT)["passed"])
        self.assertTrue(scan_forbidden_patterns(REPO_ROOT)["passed"])
        self.assertTrue(run_validators(REPO_ROOT)["passed"])
        self.assertTrue(replay_audit(REPO_ROOT)["passed"])


if __name__ == "__main__":
    unittest.main()
