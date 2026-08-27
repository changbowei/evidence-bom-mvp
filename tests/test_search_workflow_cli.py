import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.audit_recorder import list_audit_events
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_workflow_cli import (
    build_next_step_commands,
    collect_candidate_packet_summary,
    collect_search_workflow_status,
    run_search_workflow_demo,
    validate_mock_search_fixture,
)
from scripts.validation_runner import run_validators
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = "fixtures/web_search_mock_001/search_results.json"
DEFAULT_PACKET_ID = "web_source_candidate_packet_mock_search_001"


def prepare_workflow_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def snapshot_store(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class SearchWorkflowCLITests(unittest.TestCase):
    def test_status_is_structured_disabled_and_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom", "review", "lifecycle")
            before = {store: snapshot_store(temp_dir, store) for store in stores}

            status = collect_search_workflow_status(temp_dir)

            self.assertTrue(status["passed"])
            self.assertEqual("status", status["mode"])
            self.assertFalse(status["live_search_enabled"])
            self.assertFalse(status["network_access_allowed"])
            self.assertFalse(status["live_fetch_enabled"])
            self.assertTrue(status["packet_exists"])
            self.assertGreater(status["candidate_count"], 0)
            self.assertEqual(before, {store: snapshot_store(temp_dir, store) for store in stores})

    def test_demo_validates_fixture_and_existing_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)

            fixture = validate_mock_search_fixture(temp_dir, FIXTURE_PATH)
            packet = collect_candidate_packet_summary(temp_dir, DEFAULT_PACKET_ID)
            report = run_search_workflow_demo(temp_dir, FIXTURE_PATH, DEFAULT_PACKET_ID)

            self.assertTrue(fixture["passed"])
            self.assertGreater(fixture["candidate_count"], 0)
            self.assertTrue(packet["passed"])
            self.assertEqual("Candidate Lifecycle", packet["packet"]["object_type"])
            self.assertEqual("web_source_candidate", packet["packet"]["candidate_type"])
            self.assertTrue(report["passed"])
            self.assertEqual("demo", report["mode"])
            self.assertFalse(report["packet_created"])
            self.assertTrue(report["candidate_only_boundary_passed"])

    def test_create_packet_mode_creates_candidate_lifecycle_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)
            packet_id = "web_source_candidate_packet_mock_search_cli_test_001"
            stores = ("source", "evidence", "claim", "bom")
            before = {store: snapshot_store(temp_dir, store) for store in stores}

            report = run_search_workflow_demo(temp_dir, FIXTURE_PATH, packet_id, create_packet=True)

            self.assertTrue(report["passed"])
            self.assertEqual("create_packet", report["mode"])
            self.assertTrue(report["packet_created"])
            self.assertTrue((Path(temp_dir) / f"stores/lifecycle/{packet_id}.json").is_file())
            packet = json.loads((Path(temp_dir) / f"stores/lifecycle/{packet_id}.json").read_text(encoding="utf-8"))
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])
            self.assertEqual("mock_search_result_adapter", packet["provider"])
            self.assertTrue(packet["candidates"])
            self.assertTrue(all(candidate["candidate_status"] == "candidate" for candidate in packet["candidates"]))
            self.assertTrue(all(candidate["evidence_status"] == "not_evidence" for candidate in packet["candidates"]))
            self.assertEqual(before, {store: snapshot_store(temp_dir, store) for store in stores})
            for field in ("source_object_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"):
                self.assertEqual(0, report[field])

    def test_next_commands_are_informational_and_execute_nothing(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom", "review", "lifecycle")
            before = {store: snapshot_store(temp_dir, store) for store in stores}

            commands = build_next_step_commands(temp_dir, DEFAULT_PACKET_ID)

            self.assertTrue(commands)
            self.assertTrue(all(command["executed"] is False for command in commands))
            command_text = "\n".join(command["command"] for command in commands)
            self.assertIn("validate-candidates", command_text)
            self.assertIn("register-source", command_text)
            self.assertIn("mock-fetch", command_text)
            self.assertIn("qualify-source", command_text)
            self.assertNotIn("create-evidence", command_text)
            self.assertNotIn("create-claims", command_text)
            self.assertNotIn("integrate-bom", command_text)
            self.assertEqual(before, {store: snapshot_store(temp_dir, store) for store in stores})

    def test_demo_writes_reports_and_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            report = run_search_workflow_demo(temp_dir, FIXTURE_PATH, DEFAULT_PACKET_ID)
            after = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(report["candidate_only_boundary_passed"])
            self.assertTrue((Path(temp_dir) / "views/search_workflow_demo_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_workflow_demo_report.md").is_file())
            self.assertTrue(before.issubset({event["object_id"] for event in after}))
            self.assertTrue(any(event.get("event") == "search_workflow_demo_run" for event in after))

    def test_fixture_validation_rejects_policy_boundary_fields(self):
        cases = (
            ("selected_process", "blocked"),
            ("manufacturing_feasibility", "blocked"),
            ("reliability_score", 1),
        )
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_workflow_root(temp_dir)
                path = Path(temp_dir) / FIXTURE_PATH
                payload = json.loads(path.read_text(encoding="utf-8"))
                payload["results"][0][field] = value
                path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

                result = validate_mock_search_fixture(temp_dir, FIXTURE_PATH)

                self.assertFalse(result["passed"])

    def test_no_live_or_network_runtime_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)

            result = run_live_search_adapter_check(temp_dir)

            self.assertTrue(result["passed"])
            self.assertTrue(all(check["passed"] for check in result["runtime_checks"]))

    def test_existing_release_profiles_and_core_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_workflow_root(temp_dir)

            self.assertTrue(run_live_search_adapter_check(temp_dir)["passed"])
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
