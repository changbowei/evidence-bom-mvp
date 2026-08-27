import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.search_candidate_review_cli import build_review_packet_plan, execute_confirmed_review_packet_creation
from scripts.search_review_decision_cli import (
    SearchReviewDecisionCLIError,
    apply_candidate_decision_updates,
    build_decision_template,
    build_review_decision_plan,
    collect_review_decision_status,
    validate_review_decision_plan,
    verify_review_decision_boundary,
    write_confirmed_review_decision,
)
from tests.test_search_candidate_review_cli import (
    CLAIM_PACKET_ID, EVIDENCE_PACKET_ID, REVIEW_PACKET_ID, prepare_claim_root,
)
from tests.test_search_source_qualification_cli import snapshot


DECISION_ID = "web_candidate_review_decision_search_test_001"
EVIDENCE_IDS = [f"evidence_web_search_review_test_{index:03d}" for index in range(1, 4)]
CLAIM_IDS = [f"claim_web_search_review_test_{index:03d}" for index in range(1, 4)]


def prepare_review_root(root):
    prepare_claim_root(root)
    plan = build_review_packet_plan(root, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
    result = execute_confirmed_review_packet_creation(root, plan, confirm_review_packet=True)
    if not result["passed"]: raise AssertionError(result)


def build_accepted_decision(root, decision_id=DECISION_ID):
    plan = build_review_decision_plan(root, REVIEW_PACKET_ID, decision_id, "operator", "Candidate excerpts and proposed Claims match the cached qualified Source.")
    template = build_decision_template(root, plan)
    evidence = []
    for index, item in enumerate(template["evidence_candidate_decisions"]):
        entry = dict(item); entry.update({"decision": "accept_for_conversion", "rationale": "Verbatim excerpt and provenance were reviewed.", "target_evidence_object_id": EVIDENCE_IDS[index], "conversion_allowed": True}); evidence.append(entry)
    claims = []
    for index, item in enumerate(template["claim_candidate_decisions"]):
        entry = dict(item); entry.update({"decision": "accept_for_conversion", "rationale": "Proposed Claim matches its accepted Evidence Candidate.", "target_claim_object_id": CLAIM_IDS[index], "conversion_allowed": True}); claims.append(entry)
    return apply_candidate_decision_updates(template, evidence, claims)


class SearchReviewDecisionCLITests(unittest.TestCase):
    def test_status_plan_and_template_are_structured_and_read_only(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); before = snapshot(root, "stores")
            status = collect_review_decision_status(root, REVIEW_PACKET_ID)
            plan = build_review_decision_plan(root, REVIEW_PACKET_ID, DECISION_ID, "operator", "Reviewed source-aligned candidates.")
            template = build_decision_template(root, plan)
            self.assertTrue(status["passed"]); self.assertEqual(3, plan["candidate_pairing_count"])
            self.assertEqual(3, len(template["evidence_candidate_decisions"])); self.assertEqual(3, len(template["claim_candidate_decisions"]))
            self.assertTrue(all(item["decision"] == "defer" for item in template["evidence_candidate_decisions"] + template["claim_candidate_decisions"]))
            self.assertEqual(before, snapshot(root, "stores"))

    def test_plan_requires_packet_decision_reviewer_and_rationale(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root)
            for values in (("", DECISION_ID, "operator", "reason"), (REVIEW_PACKET_ID, "", "operator", "reason"), (REVIEW_PACKET_ID, DECISION_ID, "", "reason"), (REVIEW_PACKET_ID, DECISION_ID, "operator", "")):
                with self.subTest(values=values), self.assertRaises(SearchReviewDecisionCLIError): build_review_decision_plan(root, *values)

    def test_unconfirmed_record_is_blocked_without_writes_or_audit(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); decision = build_accepted_decision(root); before = snapshot(root, "stores/audit")
            result = write_confirmed_review_decision(root, decision)
            self.assertEqual("blocked", result["status"]); self.assertFalse((Path(root) / f"stores/review/{DECISION_ID}.json").exists()); self.assertEqual(before, snapshot(root, "stores/audit"))

    def test_invalid_candidate_and_unaccepted_required_evidence_fail(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); decision = build_accepted_decision(root)
            decision["evidence_candidate_decisions"][0]["evidence_candidate_id"] = "missing_candidate"
            self.assertEqual("failed", write_confirmed_review_decision(root, decision, True)["status"])
        with TemporaryDirectory() as root:
            prepare_review_root(root); decision = build_accepted_decision(root)
            decision["evidence_candidate_decisions"][0].update({"decision": "reject", "conversion_allowed": False, "target_evidence_object_id": ""})
            self.assertEqual("failed", write_confirmed_review_decision(root, decision, True)["status"])

    def test_confirmed_decision_records_only_decision_and_process_boundary(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); result = write_confirmed_review_decision(root, build_accepted_decision(root), True)
            saved = json.loads((Path(root) / f"stores/review/{DECISION_ID}.json").read_text(encoding="utf-8"))
            self.assertTrue(result["passed"]); self.assertEqual("Review Decision", saved["object_type"]); self.assertEqual("web_candidate_conversion_decision", saved["decision_type"])
            self.assertFalse(saved["bom_integration_authorized"]); self.assertTrue(saved["boundary_checks"]["process_boundary_preserved"])
            self.assertTrue(verify_review_decision_boundary(root, DECISION_ID)["passed"])
            self.assertFalse(any((Path(root) / "stores/evidence").glob("*.json"))); self.assertFalse(any((Path(root) / "stores/claim").glob("*.json"))); self.assertFalse(any((Path(root) / "stores/bom").glob("*.json")))
            self.assertTrue((Path(root) / "views/search_review_decision_report.json").is_file()); self.assertTrue((Path(root) / "views/search_review_decision_report.md").is_file())

    def test_decision_validation_rejects_policy_fields(self):
        for field, value in (("source_of_truth", True), ("selected_process", "x"), ("manufacturing_feasibility", "x"), ("reliability_score", 1)):
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_review_root(root); decision = build_accepted_decision(root); decision[field] = value
                self.assertEqual("failed", write_confirmed_review_decision(root, decision, True)["status"])

    def test_plan_validation_rejects_mutating_flags(self):
        with TemporaryDirectory() as root:
            prepare_review_root(root); plan = build_review_decision_plan(root, REVIEW_PACKET_ID, DECISION_ID, "operator", "reason")
            plan["conversion_performed"] = True
            self.assertFalse(validate_review_decision_plan(root, plan)["passed"])


if __name__ == "__main__": unittest.main()
