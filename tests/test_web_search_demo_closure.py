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
from scripts.web_search_demo_closure import (
    FIXTURE_PAYLOAD,
    PACKET_ID,
    check_mock_search_fixture,
    check_no_downstream_knowledge_objects,
    run_web_search_demo_closure,
)
from scripts.web_search_result_adapter import (
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
    run_web_search_result_adapter_check,
)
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


def load_fixture_payload(root):
    return read_json(root, FIXTURE_PAYLOAD)


def write_fixture_payload(root, payload):
    write_json(root, FIXTURE_PAYLOAD, payload)


def ensure_valid_packet(root):
    packet_file = Path(root) / PACKET_PATH
    if packet_file.exists():
        packet_file.unlink()
    payload = load_mock_search_results(root, FIXTURE_PAYLOAD)
    return convert_search_results_to_web_source_candidate_packet(root, payload, packet_id=PACKET_ID)


def mutate_valid_packet(root, mutator):
    packet = ensure_valid_packet(root)
    mutator(packet)
    write_json(root, PACKET_PATH, packet)
    return packet


def store_snapshot(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class WebSearchDemoClosureTests(unittest.TestCase):
    def test_closure_report_is_created_and_passes_for_valid_fixture(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            packet_file = Path(temp_dir) / PACKET_PATH
            if packet_file.exists():
                packet_file.unlink()

            report = run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            self.assertTrue(report["created_candidate_packet"])
            self.assertTrue((Path(temp_dir) / "views/web_search_demo_closure_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_search_demo_closure_report.md").is_file())
            written = read_json(temp_dir, "views/web_search_demo_closure_report.json")
            self.assertEqual("passed", written["status"])
            self.assertEqual(0, written["source_object_created_count"])
            self.assertEqual(0, written["evidence_created_count"])
            self.assertEqual(0, written["claim_created_count"])
            self.assertEqual(0, written["bom_created_count"])

    def test_closure_validates_candidate_packet_shape(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            report = run_web_search_demo_closure(temp_dir, include_baseline=False)
            packet = read_json(temp_dir, PACKET_PATH)

            self.assertTrue(report["passed"])
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])
            self.assertEqual("mock_search_result_adapter", packet["provider"])
            self.assertEqual("candidate_intake", packet["status"])
            self.assertTrue(packet["candidates"])
            self.assertEqual("Web Source Candidate", packet["candidates"][0]["candidate_object_type"])

    def test_search_result_snippets_and_urls_are_not_evidence(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            fixture = check_mock_search_fixture(temp_dir)

            self.assertTrue(fixture["passed"])
            self.assertTrue(any(check["check_name"].startswith("snippet_not_evidence") for check in fixture["checks"]))
            self.assertTrue(any(check["check_name"].startswith("url_not_evidence") for check in fixture["checks"]))

    def test_payload_live_search_true_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            payload = load_fixture_payload(temp_dir)
            payload["live_search"] = True
            write_fixture_payload(temp_dir, payload)

            report = run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_payload_network_access_true_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            payload = load_fixture_payload(temp_dir)
            payload["network_access"] = True
            write_fixture_payload(temp_dir, payload)

            report = run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_missing_search_result_url_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            payload = load_fixture_payload(temp_dir)
            payload["results"][0]["result_url"] = ""
            write_fixture_payload(temp_dir, payload)

            report = run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_source_of_truth_true_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_valid_packet(temp_dir, lambda packet: packet.update({"source_of_truth": True}))

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_claiming_evidence_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_valid_packet(temp_dir, lambda packet: packet.update({"notes": "search result is evidence"}))

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_claiming_claim_creation_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_valid_packet(temp_dir, lambda packet: packet.update({"notes": "Claim creation"}))

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])

    def test_candidate_packet_claiming_bom_creation_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            mutate_valid_packet(temp_dir, lambda packet: packet.update({"notes": "BOM creation"}))

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])

    def test_mock_search_source_object_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            ensure_valid_packet(temp_dir)
            write_json(temp_dir, "stores/source/source_mock_search_bad.json", {"object_type": "Source", "object_id": "source_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["source_object_created_count"], 0)

    def test_mock_search_evidence_object_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            ensure_valid_packet(temp_dir)
            write_json(temp_dir, "stores/evidence/evidence_mock_search_bad.json", {"object_type": "Evidence", "object_id": "evidence_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["evidence_created_count"], 0)

    def test_mock_search_claim_object_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            ensure_valid_packet(temp_dir)
            write_json(temp_dir, "stores/claim/claim_mock_search_bad.json", {"object_type": "Claim", "object_id": "claim_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["claim_created_count"], 0)

    def test_mock_search_bom_object_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            ensure_valid_packet(temp_dir)
            write_json(temp_dir, "stores/bom/item_mock_search_bad.json", {"object_type": "BOM Item", "object_id": "item_mock_search_bad", "notes": "mock_search"})

            report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

            self.assertFalse(report["passed"])
            self.assertGreater(report["bom_created_count"], 0)

    def test_boundary_terms_fail_closure(self):
        cases = [
            ("selected_process", "bad"),
            ("manufacturing_feasibility", "bad"),
            ("reliability_score", 1),
        ]
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_search_root(temp_dir)
                mutate_valid_packet(temp_dir, lambda packet, field=field, value=value: packet.update({field: value}))

                report = run_web_search_demo_closure(temp_dir, include_baseline=False, ensure_candidate_packet=False)

                self.assertFalse(report["passed"])

    def test_closure_checker_does_not_mutate_downstream_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            before = {store: store_snapshot(temp_dir, store) for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review")}

            report = run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertTrue(report["passed"])
            after = {store: store_snapshot(temp_dir, store) for store in before}
            self.assertEqual(before, after)

    def test_downstream_object_check_counts_only_disallowed_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            ensure_valid_packet(temp_dir)

            report = check_no_downstream_knowledge_objects(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(0, sum(report["counts"].values()))

    def test_adapter_fetch_release_profiles_and_core_validators_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_search_root(temp_dir)
            run_web_search_demo_closure(temp_dir, include_baseline=False)

            self.assertTrue(run_web_search_result_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_fetch_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
