import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_candidate_review_cli import (
    SearchCandidateReviewCLIError,
    build_review_packet_plan,
    collect_review_packet_status,
    execute_confirmed_review_packet_creation,
    validate_review_packet_plan,
    verify_review_packet_boundary,
)
from scripts.search_claim_candidate_cli import build_claim_candidate_generation_plan, execute_confirmed_claim_candidate_generation
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check
from tests.test_search_claim_candidate_cli import CLAIM_PACKET_ID, EVIDENCE_PACKET_ID, prepare_evidence_root
from tests.test_search_source_qualification_cli import snapshot


REPO_ROOT = Path(__file__).resolve().parents[1]
REVIEW_PACKET_ID = "web_candidate_review_packet_search_test_001"


def prepare_claim_root(root):
    prepare_evidence_root(root)
    plan = build_claim_candidate_generation_plan(root, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
    result = execute_confirmed_claim_candidate_generation(root, plan, confirm_generation=True)
    if not result["passed"]:
        raise AssertionError(result)


class SearchCandidateReviewCLITests(unittest.TestCase):
    def test_status_and_plan_are_structured_and_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            before = snapshot(temp_dir, "stores")
            status = collect_review_packet_status(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
            plan = build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
            self.assertTrue(status["passed"])
            self.assertTrue(status["packet_relationship_valid"])
            self.assertEqual(3, plan["pairing_count"])
            self.assertFalse(plan["conversion_allowed"])
            self.assertFalse(plan["bom_integration_allowed"])
            self.assertEqual(before, snapshot(temp_dir, "stores"))

    def test_plan_requires_all_packet_ids(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            cases = (("", CLAIM_PACKET_ID, REVIEW_PACKET_ID), (EVIDENCE_PACKET_ID, "", REVIEW_PACKET_ID), (EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, ""))
            for case in cases:
                with self.assertRaises(SearchCandidateReviewCLIError):
                    build_review_packet_plan(temp_dir, *case)

    def test_unconfirmed_review_is_blocked_without_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            plan = build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
            before_audit = snapshot(temp_dir, "stores/audit")
            result = execute_confirmed_review_packet_creation(temp_dir, plan)
            self.assertEqual("blocked", result["status"])
            self.assertFalse((Path(temp_dir) / f"stores/review/{REVIEW_PACKET_ID}.json").exists())
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_review_rejects_mismatched_candidate_packets(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            claim_path = Path(temp_dir) / f"stores/lifecycle/{CLAIM_PACKET_ID}.json"
            claim = json.loads(claim_path.read_text(encoding="utf-8"))
            claim["evidence_candidate_packet_id"] = "web_evidence_candidate_packet_search_missing_001"
            claim_path.write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(SearchCandidateReviewCLIError):
                build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)

    def test_confirmed_review_packet_preserves_pairings_and_boundaries(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            plan = build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
            result = execute_confirmed_review_packet_creation(temp_dir, plan, confirm_review_packet=True)
            packet = json.loads((Path(temp_dir) / f"stores/review/{REVIEW_PACKET_ID}.json").read_text(encoding="utf-8"))
            self.assertTrue(result["passed"])
            self.assertEqual("Review Packet", packet["object_type"])
            self.assertEqual("web_candidate_conversion_review", packet["review_type"])
            self.assertEqual("pending_review", packet["status"])
            self.assertTrue(packet["reviewer_decision_required"])
            self.assertFalse(packet["conversion_allowed"])
            self.assertTrue(packet["conversion_blocked_until_review"])
            self.assertFalse(packet["bom_integration_allowed"])
            self.assertEqual(3, len(packet["candidate_pairings"]))
            self.assertTrue(all(item["paired"] for item in packet["candidate_pairings"]))
            self.assertTrue(all(item["excerpt_text"] and item["source_location"] for item in packet["candidate_pairings"]))
            self.assertIn("process_boundary", packet["risk_flags"])
            self.assertIn("mark_process_boundary_risk", packet["proposed_review_actions"])
            self.assertTrue(packet["conversion_plan"]["no_conversion_performed"])
            self.assertTrue(packet["conversion_plan"]["no_bom_integration_performed"])
            self.assertTrue(verify_review_packet_boundary(temp_dir, REVIEW_PACKET_ID)["passed"])
            self.assertTrue((Path(temp_dir) / "views/search_candidate_review_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_candidate_review_report.md").is_file())

    def test_review_creates_no_decision_application_or_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_claim_root(temp_dir)
            plan = build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
            result = execute_confirmed_review_packet_creation(temp_dir, plan, confirm_review_packet=True)
            self.assertEqual(0, result["review_decision_created_count"])
            self.assertEqual(0, result["formal_evidence_created_count"])
            self.assertEqual(0, result["formal_claim_created_count"])
            self.assertEqual(0, result["bom_created_count"])
            review_objects = [json.loads(path.read_text(encoding="utf-8")) for path in (Path(temp_dir) / "stores/review").glob("*.json")]
            self.assertEqual(["Review Packet"], [item["object_type"] for item in review_objects])
            for store in ("evidence", "claim", "bom", "conflict", "unknown_gap"):
                self.assertFalse(any((Path(temp_dir) / "stores" / store).glob("*.json")))

    def test_review_plan_validation_rejects_authorization_and_policy_fields(self):
        cases = (("status", "accepted"), ("conversion_allowed", True), ("bom_integration_allowed", True), ("source_of_truth", True), ("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1))
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_claim_root(temp_dir)
                plan = build_review_packet_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
                plan[field] = value
                self.assertFalse(validate_review_packet_plan(temp_dir, plan)["passed"])

    def test_existing_profiles_and_release_baselines_still_pass(self):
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
