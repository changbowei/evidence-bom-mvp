import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_operator_search_to_bom_demo import (
    BOM_ITEM_ID,
    REPORT_JSON,
    REPORT_MD,
    ROOT_KNOWLEDGE_STORES,
    run_demo_in_isolated_workspace,
    write_operator_search_to_bom_demo_report,
)
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def snapshot(path):
    path = Path(path)
    return {item.relative_to(path).as_posix(): item.read_bytes() for item in sorted(path.rglob("*")) if item.is_file()} if path.exists() else {}


class OperatorSearchToBomDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {store: snapshot(REPO_ROOT / "stores" / store) for store in ROOT_KNOWLEDGE_STORES}
        cls.before["web_cache"] = snapshot(REPO_ROOT / "sources" / "web_cache")
        cls.before["extracted"] = snapshot(REPO_ROOT / "extracted")
        cls.report = run_demo_in_isolated_workspace(REPO_ROOT)
        cls.after = {store: snapshot(REPO_ROOT / "stores" / store) for store in ROOT_KNOWLEDGE_STORES}
        cls.after["web_cache"] = snapshot(REPO_ROOT / "sources" / "web_cache")
        cls.after["extracted"] = snapshot(REPO_ROOT / "extracted")

    def test_runner_is_isolated_and_root_knowledge_is_unchanged(self):
        self.assertTrue(self.report["isolated_workspace_used"])
        self.assertEqual(self.before, self.after)

    def test_every_unconfirmed_mutating_stage_is_blocked(self):
        checks = self.report["blocked_action_checks"]
        expected = {
            "source_registration", "cache", "source_qualification", "evidence_candidate_extraction",
            "claim_candidate_generation", "review_packet", "review_decision", "candidate_conversion",
            "claim_qualification_decision", "claim_qualification_application",
            "bom_integration_decision", "bom_integration_application",
        }
        self.assertEqual(expected, set(checks))
        self.assertTrue(all(item["passed"] and item["status"] == "blocked" and item["mutation_count"] == 0 for item in checks.values()))
        self.assertEqual(12, self.report["operator_confirmation_checks"]["blocked_stage_count"])

    def test_complete_stage_counts_and_stage_separation(self):
        self.assertTrue(self.report["passed"])
        self.assertEqual([], self.report["blocking_issues"])
        self.assertEqual(2, self.report["search_result_candidate_count"])
        self.assertEqual(1, self.report["registered_source_count"])
        self.assertEqual(1, self.report["cache_artifact_count"])
        self.assertEqual(3, self.report["evidence_candidate_count"])
        self.assertEqual(3, self.report["claim_candidate_count"])
        self.assertEqual(1, self.report["review_packet_count"])
        self.assertEqual(1, self.report["review_decision_count"])
        self.assertEqual(3, self.report["converted_evidence_count"])
        self.assertEqual(3, self.report["converted_claim_count"])
        self.assertTrue(self.report["converted_claims_initially_unqualified"])
        self.assertEqual(3, self.report["qualified_claim_count"])
        self.assertEqual(1, self.report["created_bom_item_count"])
        self.assertTrue(all(stage["passed"] for stage in self.report["stage_results"].values()))

    def test_material_traceability_process_and_bom_boundaries(self):
        self.assertEqual("material_known", self.report["material_status"])
        self.assertEqual("ABS", self.report["material_name"])
        self.assertTrue(self.report["process_boundary_preserved"])
        self.assertEqual(0, self.report["direct_evidence_to_bom_violation_count"])
        self.assertTrue(self.report["traceability_checks"]["passed"])
        self.assertTrue(all(self.report["traceability_checks"]["checks"].values()))
        self.assertTrue(self.report["process_boundary_checks"]["passed"])

    def test_generated_view_and_network_boundaries(self):
        generated = self.report["generated_view_checks"]
        self.assertTrue(generated["passed"])
        self.assertIn(BOM_ITEM_ID, generated["required_values"])
        self.assertIn("ABS", generated["required_values"])
        self.assertFalse(self.report["live_search_performed"])
        self.assertFalse(self.report["live_fetch_performed"])
        self.assertFalse(self.report["network_access_performed"])

    def test_report_json_markdown_and_audit_are_created(self):
        with TemporaryDirectory() as root:
            for store in ("audit",):
                (Path(root) / "stores" / store).mkdir(parents=True)
            written = write_operator_search_to_bom_demo_report(root, self.report)
            json_path = Path(root) / "views" / REPORT_JSON
            self.assertTrue(json_path.is_file())
            self.assertTrue((Path(root) / "views" / REPORT_MD).is_file())
            self.assertTrue(json.loads(json_path.read_text(encoding="utf-8"))["passed"])
            events = list((Path(root) / "stores" / "audit").glob("*.json"))
            self.assertEqual(1, len(events))
            self.assertEqual("operator_search_to_bom_demo_closure_run", json.loads(events[0].read_text(encoding="utf-8"))["event"])
            self.assertTrue(written["passed"])

    def test_baseline_checks_still_pass(self):
        self.assertTrue(run_live_search_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_web_fetch_adapter_check(REPO_ROOT)["passed"])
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
