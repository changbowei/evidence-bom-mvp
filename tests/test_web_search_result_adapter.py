import copy
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_result_adapter import (
    build_search_result_candidates,
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
    run_web_search_result_adapter_check,
    validate_mock_search_results_payload,
)
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = "fixtures/web_search_mock_001/search_results.json"


def prepare_search_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def fixture_payload():
    return json.loads((REPO_ROOT / FIXTURE_PATH).read_text(encoding="utf-8"))


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def store_snapshot(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class WebSearchResultAdapterTests(unittest.TestCase):
    def test_mock_search_result_fixture_exists_and_validates(self):
        self.assertTrue((REPO_ROOT / FIXTURE_PATH).is_file())
        payload = load_mock_search_results(REPO_ROOT, FIXTURE_PATH)
        validation = validate_mock_search_results_payload(payload)
        candidates = build_search_result_candidates(REPO_ROOT, payload)

        self.assertTrue(validation["passed"])
        self.assertGreater(len(candidates), 0)
        self.assertEqual("Search Result Candidate", candidates[0]["candidate_object_type"])
        self.assertEqual("not_evidence", candidates[0]["evidence_status"])
        self.assertEqual("not_source", candidates[0]["source_status"])

    def test_mock_payload_rejects_live_search_network_and_missing_required_fields(self):
        cases = [
            ("live_search", True),
            ("network_access", True),
            ("search_query", ""),
            ("target_device_context", ""),
        ]
        for field, value in cases:
            payload = fixture_payload()
            payload[field] = value
            with self.subTest(field=field):
                self.assertFalse(validate_mock_search_results_payload(payload)["passed"])

    def test_mock_payload_rejects_invalid_result_boundaries(self):
        cases = [
            ("result_url", ""),
            ("snippet_is_evidence", True),
            ("url_is_evidence", True),
            ("notes", "direct Source creation"),
            ("notes", "Claim creation"),
            ("notes", "BOM creation"),
            ("selected_process", "forbidden"),
            ("manufacturing_feasibility", "forbidden"),
            ("reliability_score", 1),
        ]
        for field, value in cases:
            payload = fixture_payload()
            payload["results"][0][field] = value
            with self.subTest(field=field):
                self.assertFalse(validate_mock_search_results_payload(payload)["passed"])

    def test_converts_mock_results_to_candidate_only_web_source_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            payload = load_mock_search_results(temp_dir, FIXTURE_PATH)
            packet_id = "web_source_candidate_packet_mock_search_test_001"
            before_source = store_snapshot(temp_dir, "source")
            before_evidence = store_snapshot(temp_dir, "evidence")
            before_claim = store_snapshot(temp_dir, "claim")
            before_bom = store_snapshot(temp_dir, "bom")

            packet = convert_search_results_to_web_source_candidate_packet(temp_dir, payload, packet_id=packet_id)

            self.assertTrue((Path(temp_dir) / f"stores/lifecycle/{packet_id}.json").is_file())
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])
            self.assertEqual("mock_search_result_adapter", packet["provider"])
            self.assertEqual("candidate_intake", packet["status"])
            self.assertTrue(packet["candidates"])
            self.assertEqual("Web Source Candidate", packet["candidates"][0]["candidate_object_type"])
            self.assertEqual("candidate", packet["candidates"][0]["candidate_status"])
            self.assertEqual("not_evidence", packet["candidates"][0]["evidence_status"])
            self.assertEqual("not_source", packet["candidates"][0]["source_status"])
            self.assertEqual(before_source, store_snapshot(temp_dir, "source"))
            self.assertEqual(before_evidence, store_snapshot(temp_dir, "evidence"))
            self.assertEqual(before_claim, store_snapshot(temp_dir, "claim"))
            self.assertEqual(before_bom, store_snapshot(temp_dir, "bom"))

    def test_adapter_check_writes_reports_and_reports_disabled_runtime(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            report = run_web_search_result_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertFalse(report["live_search_enabled"])
            self.assertFalse(report["network_access_allowed"])
            self.assertEqual(0, report["source_object_created_count"])
            self.assertEqual(0, report["evidence_created_count"])
            self.assertEqual(0, report["claim_created_count"])
            self.assertEqual(0, report["bom_created_count"])
            self.assertTrue((Path(temp_dir) / "views/web_search_result_adapter_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_search_result_adapter_report.md").is_file())
            written = read_json(temp_dir, "views/web_search_result_adapter_report.json")
            self.assertEqual("passed", written["status"])

    def test_no_network_or_search_api_key_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            report = run_web_search_result_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(all(check["passed"] for check in report["runtime_checks"]))

    def test_existing_web_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_fetch_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])

    def test_profiles_and_core_validators_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])

    def test_candidate_packet_payload_is_independent_from_fixture_mutation(self):
        payload = fixture_payload()
        original = copy.deepcopy(payload)
        validate_mock_search_results_payload(payload)
        self.assertEqual(original, payload)


if __name__ == "__main__":
    unittest.main()
