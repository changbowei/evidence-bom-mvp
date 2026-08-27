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
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import (
    PACKET_ID,
    RELEASE_CANDIDATE,
    RELEASE_RECOMMENDATION,
    run_web_search_mock_release_check,
)
from scripts.web_search_result_adapter import run_web_search_result_adapter_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_PATH = f"stores/lifecycle/{PACKET_ID}.json"


def prepare_search_root(root):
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


def write_json(root, relative_path, payload):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def mutate_packet(root, mutator):
    packet = read_json(root, PACKET_PATH)
    mutator(packet)
    write_json(root, PACKET_PATH, packet)
    return packet


def mutate_adapter_report(root, mutator):
    report = read_json(root, "views/web_search_result_adapter_report.json")
    mutator(report)
    write_json(root, "views/web_search_result_adapter_report.json", report)
    return report


def store_snapshot(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class WebSearchMockReleaseCheckTests(unittest.TestCase):
    def test_release_report_is_created_and_recommends_tag(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            self.assertEqual(RELEASE_CANDIDATE, report["release_candidate"])
            self.assertEqual(RELEASE_RECOMMENDATION, report["release_recommendation"])
            self.assertTrue((Path(temp_dir) / "views/web_search_mock_release_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_search_mock_release_report.md").is_file())

    def test_fixture_and_candidate_packet_are_present_and_candidate_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)
            packet = read_json(temp_dir, PACKET_PATH)

            self.assertTrue(report["passed"])
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])
            self.assertEqual("mock_search_result_adapter", packet["provider"])
            self.assertEqual("candidate_intake", packet["status"])
            self.assertTrue(packet["candidates"])
            self.assertEqual("Web Source Candidate", packet["candidates"][0]["candidate_object_type"])
            self.assertEqual(0, report["source_object_created_count"])
            self.assertEqual(0, report["evidence_created_count"])
            self.assertEqual(0, report["claim_created_count"])
            self.assertEqual(0, report["bom_created_count"])

    def test_candidate_packet_claiming_evidence_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_packet(temp_dir, lambda packet: packet.update({"notes": "search result is evidence"}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_claiming_claim_creation_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_packet(temp_dir, lambda packet: packet.update({"notes": "Claim creation"}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_claiming_bom_creation_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_packet(temp_dir, lambda packet: packet.update({"notes": "BOM creation"}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_source_of_truth_true_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_packet(temp_dir, lambda packet: packet.update({"source_of_truth": True}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_mock_search_source_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            write_json(temp_dir, "stores/source/source_mock_search_bad.json", {"object_type": "Source", "object_id": "source_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["source_object_created_count"], 0)

    def test_mock_search_evidence_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            write_json(temp_dir, "stores/evidence/evidence_mock_search_bad.json", {"object_type": "Evidence", "object_id": "evidence_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["evidence_created_count"], 0)

    def test_mock_search_claim_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            write_json(temp_dir, "stores/claim/claim_mock_search_bad.json", {"object_type": "Claim", "object_id": "claim_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["claim_created_count"], 0)

    def test_mock_search_bom_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_mock_search_bad.json", {"object_type": "BOM Item", "object_id": "item_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["bom_created_count"], 0)

    def test_live_search_enabled_true_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_adapter_report(temp_dir, lambda report: report.update({"live_search_enabled": True}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_network_access_allowed_true_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_adapter_report(temp_dir, lambda report: report.update({"network_access_allowed": True}))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_search_api_key_requirement_fails(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            bad_script = Path(temp_dir) / "scripts/bad_search_runtime.py"
            bad_script.write_text("BING_API_KEY = 'required'\\n", encoding="utf-8")

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_forbidden_boundary_terms_fail(self):
        cases = [
            ("selected_process", "bad"),
            ("manufacturing_feasibility", "bad"),
            ("reliability_score", 1),
        ]
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_search_root(temp_dir)
                mutate_packet(temp_dir, lambda packet, field=field, value=value: packet.update({field: value}))

                report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

                self.assertFalse(report["passed"])

    def test_release_check_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            before = len(list((Path(temp_dir) / "stores/audit").glob("*.json")))

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)
            after = len(list((Path(temp_dir) / "stores/audit").glob("*.json")))

            self.assertTrue(report["passed"])
            self.assertGreater(after, before)

    def test_release_checker_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom", "review")
            before = {store: store_snapshot(temp_dir, store) for store in stores}

            report = run_web_search_mock_release_check(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            self.assertEqual(before, {store: store_snapshot(temp_dir, store) for store in stores})

    def test_existing_web_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            self.assertTrue(run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)["passed"])
            self.assertTrue(run_web_search_result_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_fetch_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])

    def test_profiles_policy_validation_and_audit_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)

            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
