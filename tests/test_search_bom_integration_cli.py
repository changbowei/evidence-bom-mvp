import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_bom_integration_cli import (
    SearchBomIntegrationCLIError,
    build_bom_integration_decision,
    build_bom_integration_plan,
    collect_bom_integration_status,
    execute_confirmed_bom_integration,
    validate_bom_integration_plan,
    verify_bom_integration_boundary,
    write_confirmed_bom_integration_decision,
)
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check
from tests.test_search_claim_qualification_cli import prepare_converted_root, prepare_qualified_root
from tests.test_search_review_decision_cli import CLAIM_IDS
from tests.test_search_source_qualification_cli import snapshot


REPO_ROOT = Path(__file__).resolve().parents[1]
BOM_DECISION_ID = "web_bom_integration_decision_search_test_001"
BOM_APPLICATION_ID = f"web_bom_integration_application_{BOM_DECISION_ID}"
BOM_ITEM_ID = "item_web_search_housing_test_001"


def integration_plan(root): return build_bom_integration_plan(root, BOM_ITEM_ID, CLAIM_IDS[0], CLAIM_IDS[1], BOM_DECISION_ID, "operator", "Qualified item and material Claims support a controlled housing BOM Item.")


class SearchBomIntegrationCLITests(unittest.TestCase):
    def test_status_plan_and_decision_are_structured_and_read_only(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root); before = snapshot(root, "stores")
            status = collect_bom_integration_status(root, CLAIM_IDS[0], CLAIM_IDS[1]); plan = integration_plan(root); decision = build_bom_integration_decision(root, plan)
            self.assertTrue(status["passed"]); self.assertTrue(plan["item_claim_bom_eligible"]); self.assertTrue(plan["material_claim_bom_eligible"]); self.assertEqual([CLAIM_IDS[2]], plan["excluded_process_claim_ids"]); self.assertTrue(decision["bom_integration_authorized"]); self.assertEqual(before, snapshot(root, "stores"))

    def test_plan_requires_ids_reviewer_rationale_and_qualified_claims(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root)
            cases = (("", CLAIM_IDS[0], CLAIM_IDS[1], BOM_DECISION_ID, "operator", "reason"), (BOM_ITEM_ID, CLAIM_IDS[0], CLAIM_IDS[1], "", "operator", "reason"), (BOM_ITEM_ID, CLAIM_IDS[0], CLAIM_IDS[1], BOM_DECISION_ID, "", "reason"), (BOM_ITEM_ID, CLAIM_IDS[0], CLAIM_IDS[1], BOM_DECISION_ID, "operator", ""))
            for case in cases:
                with self.subTest(case=case), self.assertRaises(SearchBomIntegrationCLIError): build_bom_integration_plan(root, *case)
        with TemporaryDirectory() as root:
            prepare_converted_root(root)
            with self.assertRaises(SearchBomIntegrationCLIError): integration_plan(root)

    def test_process_claim_cannot_integrate_as_item(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root)
            with self.assertRaises(SearchBomIntegrationCLIError): build_bom_integration_plan(root, BOM_ITEM_ID, CLAIM_IDS[2], None, BOM_DECISION_ID, "operator", "reason")

    def test_unconfirmed_decision_and_application_are_blocked(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root); decision = build_bom_integration_decision(root, integration_plan(root)); before = snapshot(root, "stores")
            self.assertEqual("blocked", write_confirmed_bom_integration_decision(root, decision)["status"]); self.assertEqual(before, snapshot(root, "stores"))
            self.assertTrue(write_confirmed_bom_integration_decision(root, decision, True)["passed"]); before_claims = snapshot(root, "stores/claim")
            self.assertEqual("blocked", execute_confirmed_bom_integration(root, BOM_DECISION_ID)["status"]); self.assertEqual(before_claims, snapshot(root, "stores/claim")); self.assertFalse((Path(root) / f"stores/bom/{BOM_ITEM_ID}.json").exists())

    def test_decision_rejects_candidate_and_direct_evidence_support(self):
        for support in (["web_evidence_candidate_packet_search_bad_candidate_001"], ["evidence_web_search_review_test_001"]):
            with self.subTest(support=support), TemporaryDirectory() as root:
                prepare_qualified_root(root); decision = build_bom_integration_decision(root, integration_plan(root)); decision["supporting_claims"] = support
                self.assertEqual("failed", write_confirmed_bom_integration_decision(root, decision, True)["status"])

    def test_confirmed_integration_creates_one_supported_material_known_item(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root); decision = build_bom_integration_decision(root, integration_plan(root)); self.assertTrue(write_confirmed_bom_integration_decision(root, decision, True)["passed"]); result = execute_confirmed_bom_integration(root, BOM_DECISION_ID, True)
            self.assertTrue(result["passed"]); self.assertEqual(2, result["integrated_claim_count"]); self.assertEqual(1, result["material_claim_applied_count"]); self.assertEqual(1, result["process_claim_excluded_count"]); self.assertEqual(0, result["direct_evidence_to_bom_violation_count"])
            items = list((Path(root) / "stores/bom").glob("*.json")); self.assertEqual(1, len(items)); item = json.loads(items[0].read_text(encoding="utf-8")); self.assertEqual("BOM Item", item["object_type"]); self.assertEqual([CLAIM_IDS[0]], item["supporting_claims"]); self.assertTrue(all(not value.startswith("evidence_") and "candidate" not in value for value in item["supporting_claims"]))
            group = item["material_field_group"]; self.assertEqual("material_known", group["material_status"]); self.assertEqual("ABS", group["material_name"]); self.assertEqual([CLAIM_IDS[1]], group["material_claims"]); self.assertEqual(["evidence_web_search_review_test_002"], group["material_evidence"]); self.assertEqual("unknown", group["material_grade"]["status"]); self.assertEqual("unknown", group["material_composition"]["status"]); self.assertEqual([], group["material_conflicts"])
            for claim_id in CLAIM_IDS[:2]:
                claim = json.loads((Path(root) / f"stores/claim/{claim_id}.json").read_text(encoding="utf-8")); self.assertTrue(claim["bom_integration_performed"]); self.assertEqual(BOM_DECISION_ID, claim["bom_integration_decision_id"]); self.assertEqual(BOM_APPLICATION_ID, claim["bom_integration_application_id"]); self.assertIn(BOM_ITEM_ID, claim["integrated_bom_items"])
            process = json.loads((Path(root) / f"stores/claim/{CLAIM_IDS[2]}.json").read_text(encoding="utf-8")); self.assertFalse(process["bom_integration_eligible"]); self.assertFalse(process["bom_integration_performed"]); self.assertTrue(verify_bom_integration_boundary(root, BOM_ITEM_ID, BOM_APPLICATION_ID)["passed"])
            for store in ("conflict", "unknown_gap"): self.assertFalse(any((Path(root) / "stores" / store).glob("*.json")))
            view = (Path(root) / "views/evidence_bom_view.md").read_text(encoding="utf-8"); self.assertIn(BOM_ITEM_ID, view); self.assertIn("ABS", view)
            self.assertTrue((Path(root) / "views/search_bom_integration_report.json").is_file()); self.assertTrue((Path(root) / "views/search_bom_integration_report.md").is_file())

    def test_plan_and_decision_reject_policy_fields(self):
        with TemporaryDirectory() as root:
            prepare_qualified_root(root); plan = integration_plan(root); plan["process_claim_integrated"] = True; self.assertFalse(validate_bom_integration_plan(root, plan)["passed"])
        for field, value in (("source_of_truth", True), ("selected_process", "x"), ("manufacturing_feasibility", "x"), ("reliability_score", 1)):
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_qualified_root(root); decision = build_bom_integration_decision(root, integration_plan(root)); decision[field] = value; self.assertEqual("failed", write_confirmed_bom_integration_decision(root, decision, True)["status"])

    def test_existing_profiles_and_release_baselines_still_pass(self):
        self.assertTrue(run_live_search_adapter_check(REPO_ROOT)["passed"]); self.assertTrue(run_web_fetch_adapter_check(REPO_ROOT)["passed"]); self.assertTrue(run_web_search_mock_release_check(REPO_ROOT, include_baseline=False)["passed"]); self.assertTrue(run_web_search_demo_closure(REPO_ROOT, include_baseline=False)["passed"]); self.assertTrue(run_web_v0_2_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_fast_checks(REPO_ROOT)["passed"]); self.assertTrue(run_web_checks(REPO_ROOT)["passed"]); self.assertTrue(run_acceptance_checks(REPO_ROOT)["passed"]); self.assertTrue(scan_forbidden_patterns(REPO_ROOT)["passed"]); self.assertTrue(run_validators(REPO_ROOT)["passed"]); self.assertTrue(replay_audit(REPO_ROOT)["passed"])


if __name__ == "__main__": unittest.main()
