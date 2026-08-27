import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_candidate_conversion_cli import (
    SearchCandidateConversionCLIError,
    build_conversion_plan,
    collect_conversion_status,
    execute_confirmed_conversion,
    verify_conversion_outputs,
)
from scripts.search_review_decision_cli import write_confirmed_review_decision
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check
from tests.test_search_review_decision_cli import (
    CLAIM_IDS, DECISION_ID, EVIDENCE_IDS, build_accepted_decision, prepare_review_root,
)
from tests.test_search_source_qualification_cli import snapshot


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_decision_root(root):
    prepare_review_root(root)
    result = write_confirmed_review_decision(root, build_accepted_decision(root), True)
    if not result["passed"]: raise AssertionError(result)


class SearchCandidateConversionCLITests(unittest.TestCase):
    def test_status_and_plan_are_structured_and_read_only(self):
        with TemporaryDirectory() as root:
            prepare_decision_root(root); before = snapshot(root, "stores")
            status = collect_conversion_status(root, DECISION_ID); plan = build_conversion_plan(root, DECISION_ID)
            self.assertTrue(status["passed"]); self.assertEqual(3, plan["evidence_conversion_count"]); self.assertEqual(3, plan["claim_conversion_count"])
            self.assertFalse(plan["formal_evidence_created"]); self.assertFalse(plan["formal_claim_created"]); self.assertEqual(before, snapshot(root, "stores"))

    def test_plan_requires_valid_decision_and_accepted_dependencies(self):
        with TemporaryDirectory() as root:
            with self.assertRaises(SearchCandidateConversionCLIError): build_conversion_plan(root, "")
        with TemporaryDirectory() as root:
            prepare_decision_root(root); path = Path(root) / f"stores/review/{DECISION_ID}.json"; decision = json.loads(path.read_text(encoding="utf-8"))
            decision["evidence_candidate_decisions"][0].update({"decision": "reject", "conversion_allowed": False, "target_evidence_object_id": ""}); path.write_text(json.dumps(decision, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(SearchCandidateConversionCLIError): build_conversion_plan(root, DECISION_ID)

    def test_unconfirmed_conversion_is_blocked_without_objects_or_audit(self):
        with TemporaryDirectory() as root:
            prepare_decision_root(root); before = snapshot(root, "stores/audit")
            result = execute_confirmed_conversion(root, DECISION_ID)
            self.assertEqual("blocked", result["status"]); self.assertEqual(before, snapshot(root, "stores/audit"))
            self.assertFalse(any((Path(root) / "stores/evidence").glob("*.json"))); self.assertFalse(any((Path(root) / "stores/claim").glob("*.json")))

    def test_confirmed_conversion_preserves_evidence_claim_and_process_boundaries(self):
        with TemporaryDirectory() as root:
            prepare_decision_root(root); result = execute_confirmed_conversion(root, DECISION_ID, True)
            self.assertTrue(result["passed"]); self.assertEqual(3, result["converted_evidence_count"]); self.assertEqual(3, result["converted_claim_count"]); self.assertTrue(result["process_boundary_preserved"])
            app = json.loads((Path(root) / f"stores/review/{result['application_id']}.json").read_text(encoding="utf-8"))
            self.assertFalse(app["claim_qualification_performed"]); self.assertFalse(app["bom_integration_performed"])
            for index, evidence_id in enumerate(EVIDENCE_IDS):
                evidence = json.loads((Path(root) / f"stores/evidence/{evidence_id}.json").read_text(encoding="utf-8"))
                self.assertEqual("Evidence", evidence["object_type"]); self.assertEqual("candidate", evidence["status"]); self.assertTrue(evidence["content"]); self.assertTrue(evidence["source_location"]); self.assertTrue(evidence["source_location_detail"]["content_sha256"]); self.assertEqual(DECISION_ID, evidence["review_decision_id"])
            for index, claim_id in enumerate(CLAIM_IDS):
                claim = json.loads((Path(root) / f"stores/claim/{claim_id}.json").read_text(encoding="utf-8"))
                self.assertEqual("Claim", claim["object_type"]); self.assertEqual("candidate", claim["status"]); self.assertEqual([EVIDENCE_IDS[index]], claim["supporting_evidence"]); self.assertTrue(all("candidate" not in value for value in claim["supporting_evidence"]))
            process_claim = json.loads((Path(root) / f"stores/claim/{CLAIM_IDS[2]}.json").read_text(encoding="utf-8"))
            self.assertEqual("source-explicit process-related", process_claim["claim_type"]); self.assertIn("process_boundary", process_claim["risk_flags"]); self.assertEqual("Claim", process_claim["object_type"])
            for store in ("bom", "conflict", "unknown_gap"): self.assertFalse(any((Path(root) / "stores" / store).glob("*.json")))
            self.assertTrue(verify_conversion_outputs(root, result["application_id"])["passed"])
            self.assertTrue((Path(root) / "views/search_candidate_conversion_report.json").is_file()); self.assertTrue((Path(root) / "views/search_candidate_conversion_report.md").is_file())

    def test_rejected_and_deferred_candidates_create_no_objects(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); decision = build_accepted_decision(root)
            decision["evidence_candidate_decisions"][1].update({"decision": "reject", "conversion_allowed": False, "target_evidence_object_id": ""}); decision["claim_candidate_decisions"][1].update({"decision": "reject", "conversion_allowed": False, "target_claim_object_id": ""})
            decision["evidence_candidate_decisions"][2].update({"decision": "defer", "conversion_allowed": False, "target_evidence_object_id": ""}); decision["claim_candidate_decisions"][2].update({"decision": "defer", "conversion_allowed": False, "target_claim_object_id": ""})
            self.assertTrue(write_confirmed_review_decision(root, decision, True)["passed"])
            result = execute_confirmed_conversion(root, DECISION_ID, True)
            self.assertTrue(result["passed"]); self.assertEqual(1, result["converted_evidence_count"]); self.assertEqual(1, result["converted_claim_count"]); self.assertEqual(2, result["rejected_candidate_count"]); self.assertEqual(2, result["deferred_candidate_count"])
            for object_id, store in ((EVIDENCE_IDS[1], "evidence"), (EVIDENCE_IDS[2], "evidence"), (CLAIM_IDS[1], "claim"), (CLAIM_IDS[2], "claim")): self.assertFalse((Path(root) / f"stores/{store}/{object_id}.json").exists())

    def test_existing_profiles_and_release_baselines_still_pass(self):
        self.assertTrue(run_live_search_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_web_fetch_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_web_search_mock_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_search_demo_closure(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_v0_2_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_fast_checks(REPO_ROOT)["passed"]); self.assertTrue(run_web_checks(REPO_ROOT)["passed"]); self.assertTrue(run_acceptance_checks(REPO_ROOT)["passed"])
        self.assertTrue(scan_forbidden_patterns(REPO_ROOT)["passed"]); self.assertTrue(run_validators(REPO_ROOT)["passed"]); self.assertTrue(replay_audit(REPO_ROOT)["passed"])


if __name__ == "__main__": unittest.main()
