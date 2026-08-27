import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.search_candidate_conversion_cli import execute_confirmed_conversion
from scripts.search_claim_qualification_cli import (
    SearchClaimQualificationCLIError,
    build_claim_qualification_decision,
    build_claim_qualification_plan,
    collect_claim_qualification_status,
    execute_confirmed_claim_qualification,
    validate_claim_qualification_plan,
    verify_claim_qualification_boundary,
    write_confirmed_claim_qualification_decision,
)
from tests.test_search_candidate_conversion_cli import prepare_decision_root
from tests.test_search_review_decision_cli import CLAIM_IDS, DECISION_ID
from tests.test_search_source_qualification_cli import snapshot


QUALIFICATION_DECISION_ID = "web_claim_qualification_decision_search_test_001"
QUALIFICATION_APPLICATION_ID = f"web_claim_qualification_application_{QUALIFICATION_DECISION_ID}"


def prepare_converted_root(root):
    prepare_decision_root(root)
    result = execute_confirmed_conversion(root, DECISION_ID, True)
    if not result["passed"]: raise AssertionError(result)


def prepare_qualified_root(root):
    prepare_converted_root(root)
    plan = build_claim_qualification_plan(root, CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", "Reviewed converted Claims have complete Evidence and Source traceability.")
    decision = build_claim_qualification_decision(root, plan)
    if not write_confirmed_claim_qualification_decision(root, decision, True)["passed"]: raise AssertionError("qualification decision failed")
    result = execute_confirmed_claim_qualification(root, QUALIFICATION_DECISION_ID, True)
    if not result["passed"]: raise AssertionError(result)


class SearchClaimQualificationCLITests(unittest.TestCase):
    def test_status_plan_and_decision_are_structured_and_read_only(self):
        with TemporaryDirectory() as root:
            prepare_converted_root(root); before = snapshot(root, "stores")
            status = collect_claim_qualification_status(root, CLAIM_IDS)
            plan = build_claim_qualification_plan(root, CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", "Reviewed traceability is complete.")
            decision = build_claim_qualification_decision(root, plan)
            self.assertTrue(status["passed"]); self.assertEqual(CLAIM_IDS, plan["eligible_claim_ids"]); self.assertEqual([CLAIM_IDS[2]], plan["process_related_claim_ids"])
            self.assertTrue(decision["qualification_authorized"]); self.assertFalse(decision["bom_integration_authorized"]); self.assertEqual(before, snapshot(root, "stores"))

    def test_plan_requires_claims_decision_reviewer_and_rationale(self):
        with TemporaryDirectory() as root:
            prepare_converted_root(root)
            cases = (([], QUALIFICATION_DECISION_ID, "operator", "reason"), (CLAIM_IDS, "", "operator", "reason"), (CLAIM_IDS, QUALIFICATION_DECISION_ID, "", "reason"), (CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", ""))
            for case in cases:
                with self.subTest(case=case), self.assertRaises(SearchClaimQualificationCLIError): build_claim_qualification_plan(root, *case)

    def test_unconfirmed_decision_and_application_are_blocked(self):
        with TemporaryDirectory() as root:
            prepare_converted_root(root); plan = build_claim_qualification_plan(root, CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", "Reviewed traceability."); decision = build_claim_qualification_decision(root, plan); before = snapshot(root, "stores")
            self.assertEqual("blocked", write_confirmed_claim_qualification_decision(root, decision)["status"]); self.assertEqual(before, snapshot(root, "stores"))
            self.assertTrue(write_confirmed_claim_qualification_decision(root, decision, True)["passed"]); before_claims = snapshot(root, "stores/claim")
            self.assertEqual("blocked", execute_confirmed_claim_qualification(root, QUALIFICATION_DECISION_ID)["status"]); self.assertEqual(before_claims, snapshot(root, "stores/claim")); self.assertFalse((Path(root) / f"stores/review/{QUALIFICATION_APPLICATION_ID}.json").exists())

    def test_ineligible_claim_traceability_cases_fail(self):
        cases = (("review_decision_id", ""), ("supporting_evidence", ["web_evidence_candidate_packet_search_bad_candidate_001"]), ("supporting_evidence", ["evidence_web_search_missing_001"]))
        for field, value in cases:
            with self.subTest(field=field, value=value), TemporaryDirectory() as root:
                prepare_converted_root(root); path = Path(root) / f"stores/claim/{CLAIM_IDS[0]}.json"; claim = json.loads(path.read_text(encoding="utf-8")); claim[field] = value; path.write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
                self.assertFalse(collect_claim_qualification_status(root, [CLAIM_IDS[0]])["passed"])
                with self.assertRaises(SearchClaimQualificationCLIError): build_claim_qualification_plan(root, [CLAIM_IDS[0]], QUALIFICATION_DECISION_ID, "operator", "reason")

    def test_confirmed_qualification_qualifies_all_and_preserves_process_boundary(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root)
            for claim_id in CLAIM_IDS:
                claim = json.loads((Path(root) / f"stores/claim/{claim_id}.json").read_text(encoding="utf-8")); self.assertEqual("qualified", claim["status"]); self.assertEqual("qualified", claim["qualification_status"]); self.assertEqual(QUALIFICATION_DECISION_ID, claim["qualification_decision_id"]); self.assertFalse(claim["bom_integration_performed"])
            process = json.loads((Path(root) / f"stores/claim/{CLAIM_IDS[2]}.json").read_text(encoding="utf-8")); self.assertEqual("Claim", process["object_type"]); self.assertFalse(process["bom_integration_eligible"]); self.assertTrue(process["process_boundary_restricted"])
            boundary = verify_claim_qualification_boundary(root, CLAIM_IDS, QUALIFICATION_APPLICATION_ID); self.assertTrue(boundary["passed"]); self.assertEqual(1, boundary["process_boundary_restricted_count"])
            self.assertFalse(any((Path(root) / "stores/bom").glob("*.json"))); self.assertTrue((Path(root) / "views/search_claim_qualification_report.json").is_file()); self.assertTrue((Path(root) / "views/search_claim_qualification_report.md").is_file())

    def test_qualification_validation_rejects_policy_fields(self):
        for field, value in (("source_of_truth", True), ("selected_process", "x"), ("manufacturing_feasibility", "x"), ("reliability_score", 1)):
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_converted_root(root); plan = build_claim_qualification_plan(root, CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", "reason"); decision = build_claim_qualification_decision(root, plan); decision[field] = value
                self.assertEqual("failed", write_confirmed_claim_qualification_decision(root, decision, True)["status"])

    def test_plan_validation_rejects_downstream_flags(self):
        with TemporaryDirectory() as root:
            prepare_converted_root(root); plan = build_claim_qualification_plan(root, CLAIM_IDS, QUALIFICATION_DECISION_ID, "operator", "reason"); plan["bom_created"] = True
            self.assertFalse(validate_claim_qualification_plan(root, plan)["passed"])


if __name__ == "__main__": unittest.main()
