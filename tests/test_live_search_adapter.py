import copy
import io
import json
import shutil
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.audit_recorder import list_audit_events
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import (
    build_live_search_request,
    execute_live_search,
    execute_mock_search_via_live_adapter,
    get_live_search_adapter_config,
    main,
    run_live_search_adapter_check,
    validate_live_search_request,
)
from scripts.live_search_adapter_planning_check import run_live_search_adapter_planning_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = "fixtures/web_search_mock_001/search_results.json"


def prepare_adapter_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def store_snapshot(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class LiveSearchAdapterTests(unittest.TestCase):
    def test_adapter_config_defaults_are_fully_disabled(self):
        with TemporaryDirectory() as temp_dir:
            config = get_live_search_adapter_config(temp_dir)

            self.assertFalse(config["live_search_enabled"])
            self.assertFalse(config["network_access_allowed"])
            self.assertFalse(config["provider_clients_enabled"])
            self.assertFalse(config["live_mode_allowed"])
            self.assertTrue(config["mock_mode_allowed"])
            self.assertEqual("disabled", config["default_mode"])

    def test_builds_a_blocked_live_search_request(self):
        with TemporaryDirectory() as temp_dir:
            request = build_live_search_request(temp_dir, "housing material", "demo device")

            self.assertFalse(request["live_search"])
            self.assertFalse(request["network_access"])
            self.assertEqual("disabled", request["provider"])
            self.assertEqual("live_search_blocked", request["mode"])
            self.assertFalse(request["evidence_creation_allowed"])
            self.assertFalse(request["claim_creation_allowed"])
            self.assertFalse(request["bom_creation_allowed"])

    def test_execute_live_search_returns_blocked_and_mutates_no_knowledge_store(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom")
            before = {store: store_snapshot(temp_dir, store) for store in stores}
            request = build_live_search_request(temp_dir, "housing material", "demo device")

            result = execute_live_search(temp_dir, request)

            self.assertEqual("blocked", result["status"])
            self.assertFalse(result["allowed"])
            self.assertFalse(result["live_search_enabled"])
            self.assertFalse(result["network_access_allowed"])
            self.assertEqual(0, result["source_object_created_count"])
            self.assertEqual(0, result["evidence_created_count"])
            self.assertEqual(0, result["claim_created_count"])
            self.assertEqual(0, result["bom_created_count"])
            self.assertEqual(before, {store: store_snapshot(temp_dir, store) for store in stores})

    def test_request_validation_rejects_enablement_and_downstream_creation(self):
        with TemporaryDirectory() as temp_dir:
            base = build_live_search_request(temp_dir, "housing material", "demo device")
            cases = (
                ("live_search", True),
                ("network_access", True),
                ("provider", "example_provider"),
                ("evidence_creation_allowed", True),
                ("claim_creation_allowed", True),
                ("bom_creation_allowed", True),
                ("selected_process", "blocked"),
                ("manufacturing_feasibility", "blocked"),
                ("reliability_score", 1),
            )
            for field, value in cases:
                with self.subTest(field=field):
                    request = copy.deepcopy(base)
                    request[field] = value
                    self.assertFalse(validate_live_search_request(temp_dir, request)["passed"])

    def test_request_validation_rejects_missing_query_or_context(self):
        with TemporaryDirectory() as temp_dir:
            base = build_live_search_request(temp_dir, "housing material", "demo device")
            for field in ("search_query", "target_device_context"):
                with self.subTest(field=field):
                    request = copy.deepcopy(base)
                    request[field] = ""
                    self.assertFalse(validate_live_search_request(temp_dir, request)["passed"])

    def test_try_live_search_cli_is_blocked(self):
        with TemporaryDirectory() as temp_dir:
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = main(
                    [
                        "try-live-search",
                        "--root",
                        temp_dir,
                        "--search-query",
                        "housing material",
                        "--target-device-context",
                        "demo device",
                    ]
                )
            result = json.loads(output.getvalue())

            self.assertEqual(2, exit_code)
            self.assertEqual("blocked", result["status"])
            self.assertFalse(result["allowed"])

    def test_mock_search_delegates_to_candidate_packet_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom")
            before = {store: store_snapshot(temp_dir, store) for store in stores}
            packet_id = "web_source_candidate_packet_mock_search_via_live_adapter_test_001"

            result = execute_mock_search_via_live_adapter(temp_dir, FIXTURE_PATH, packet_id=packet_id)

            self.assertTrue(result["passed"])
            self.assertEqual(packet_id, result["candidate_packet_id"])
            packet = result["candidate_packet"]
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])
            self.assertEqual("mock_search_result_adapter", packet["provider"])
            self.assertTrue((Path(temp_dir) / f"stores/lifecycle/{packet_id}.json").is_file())
            self.assertEqual(before, {store: store_snapshot(temp_dir, store) for store in stores})

    def test_adapter_check_writes_reports_and_zero_creation_counts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)

            report = run_live_search_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertFalse(report["live_search_enabled"])
            self.assertFalse(report["network_access_allowed"])
            self.assertFalse(report["provider_clients_enabled"])
            self.assertFalse(report["live_mode_allowed"])
            self.assertTrue(report["mock_mode_allowed"])
            self.assertEqual("blocked", report["blocked_live_search_check"]["status"])
            for field in ("source_object_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"):
                self.assertEqual(0, report[field])
            self.assertTrue((Path(temp_dir) / "views/live_search_adapter_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/live_search_adapter_report.md").is_file())

    def test_adapter_check_appends_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            report = run_live_search_adapter_check(temp_dir)
            after = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(before.issubset({event["object_id"] for event in after}))
            self.assertTrue(any(event.get("event") == "live_search_adapter_check_run" for event in after))

    def test_no_network_provider_or_unsafe_cli_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)

            report = run_live_search_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(all(check["passed"] for check in report["runtime_checks"]))

    def test_existing_planning_release_profiles_and_core_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)

            self.assertTrue(run_live_search_adapter_planning_check(temp_dir, include_baseline=False)["passed"])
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
