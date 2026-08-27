import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.search_claim_candidate_cli import (
    SearchClaimCandidateCLIError,
    build_claim_candidate_generation_plan,
    collect_claim_candidate_status,
    execute_confirmed_claim_candidate_generation,
    validate_claim_candidate_generation_plan,
    verify_claim_candidate_packet_boundary,
)
from scripts.search_evidence_candidate_cli import build_evidence_candidate_extraction_plan, execute_confirmed_evidence_candidate_extraction
from tests.test_search_evidence_candidate_cli import prepare_qualified_root
from tests.test_search_source_qualification_cli import SOURCE_ID, snapshot


EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_search_claim_test_001"
CLAIM_PACKET_ID = "web_claim_candidate_packet_search_claim_test_001"


def prepare_evidence_root(root):
    prepare_qualified_root(root)
    plan = build_evidence_candidate_extraction_plan(root, SOURCE_ID, EVIDENCE_PACKET_ID, ["housing", "material"])
    result = execute_confirmed_evidence_candidate_extraction(root, plan, confirm_extraction=True)
    if not result["passed"]:
        raise AssertionError(result)


class SearchClaimCandidateCLITests(unittest.TestCase):
    def test_status_and_plan_are_structured_and_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            before = snapshot(temp_dir, "stores")
            status = collect_claim_candidate_status(temp_dir, EVIDENCE_PACKET_ID)
            plan = build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
            self.assertTrue(status["passed"])
            self.assertEqual(3, status["evidence_candidate_count"])
            self.assertFalse(plan["generation_confirmed"])
            self.assertTrue(plan["evidence_candidate_refs_required"])
            self.assertEqual(before, snapshot(temp_dir, "stores"))

    def test_plan_requires_evidence_and_claim_packet_ids(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            for evidence_id, claim_id in (("", CLAIM_PACKET_ID), (EVIDENCE_PACKET_ID, "")):
                with self.assertRaises(SearchClaimCandidateCLIError):
                    build_claim_candidate_generation_plan(temp_dir, evidence_id, claim_id)

    def test_unconfirmed_generation_is_blocked_without_packet_or_audit(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            plan = build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
            before_audit = snapshot(temp_dir, "stores/audit")
            result = execute_confirmed_claim_candidate_generation(temp_dir, plan)
            self.assertEqual("blocked", result["status"])
            self.assertFalse((Path(temp_dir) / f"stores/lifecycle/{CLAIM_PACKET_ID}.json").exists())
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_generation_rejects_invalid_evidence_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            path = Path(temp_dir) / f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json"
            packet = json.loads(path.read_text(encoding="utf-8"))
            packet["candidates"][0]["candidate_status"] = "invalid"
            path.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(SearchClaimCandidateCLIError):
                build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)

    def test_confirmed_generation_creates_candidate_only_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            plan = build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
            result = execute_confirmed_claim_candidate_generation(temp_dir, plan, confirm_generation=True)
            packet = json.loads((Path(temp_dir) / f"stores/lifecycle/{CLAIM_PACKET_ID}.json").read_text(encoding="utf-8"))
            self.assertTrue(result["passed"])
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_claim_candidate", packet["candidate_type"])
            self.assertEqual("deterministic_local_claim_candidate_mapper", packet["provider"])
            self.assertEqual(3, len(packet["candidates"]))
            for candidate in packet["candidates"]:
                self.assertEqual("Claim Candidate", candidate["candidate_object_type"])
                self.assertEqual("candidate", candidate["candidate_status"])
                self.assertTrue(candidate["evidence_candidate_refs"])
                self.assertNotIn("supporting_evidence", candidate)
                self.assertTrue(candidate["evidence_object_required"])
                self.assertTrue(candidate["claim_required_validation"])
                self.assertTrue(candidate["review_required"])
                self.assertTrue(candidate["conversion_required"])
            material = next(item for item in packet["candidates"] if item["proposed_claim_type"] == "material")
            process = next(item for item in packet["candidates"] if item["proposed_claim_type"] == "source-explicit process-related")
            self.assertEqual("ABS", material["proposed_claim_value"])
            self.assertIn("injection molded", process["excerpt_text"])
            self.assertIn("process_boundary", process["risk_flags"])
            self.assertEqual("source_explicit_process_related_information", process["proposed_target_field_or_relation"])
            self.assertTrue(verify_claim_candidate_packet_boundary(temp_dir, CLAIM_PACKET_ID)["passed"])
            self.assertTrue((Path(temp_dir) / "views/search_claim_candidate_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_claim_candidate_report.md").is_file())

    def test_generation_creates_no_review_or_formal_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_evidence_root(temp_dir)
            plan = build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
            result = execute_confirmed_claim_candidate_generation(temp_dir, plan, confirm_generation=True)
            self.assertEqual(0, result["formal_evidence_created_count"])
            self.assertEqual(0, result["formal_claim_created_count"])
            self.assertEqual(0, result["review_packet_created_count"])
            self.assertEqual(0, result["bom_created_count"])
            for store in ("evidence", "claim", "bom", "conflict", "unknown_gap", "review"):
                self.assertFalse(any((Path(temp_dir) / "stores" / store).glob("*.json")))

    def test_plan_validation_rejects_policy_boundary_fields(self):
        cases = (("source_of_truth", True), ("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1))
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_evidence_root(temp_dir)
                plan = build_claim_candidate_generation_plan(temp_dir, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
                plan[field] = value
                self.assertFalse(validate_claim_candidate_generation_plan(temp_dir, plan)["passed"])


if __name__ == "__main__":
    unittest.main()
