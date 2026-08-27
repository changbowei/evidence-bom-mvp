import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_fast_checks, run_web_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_web_device_001_candidate_conversion import (
    CLAIM_HOUSING_ID,
    CLAIM_MATERIAL_ID,
    CLAIM_PROCESS_ID,
    run_web_device_001_candidate_conversion,
)
from scripts.validation_runner import run_validators
from scripts.web_bom_integration_gate import (
    build_web_bom_integration_dry_run_plan,
    group_web_claims_for_bom_dry_run,
    load_qualified_web_claims,
    run_web_bom_integration_gate_check,
    validate_web_bom_integration_dry_run_plan,
    validate_web_claim_bom_eligibility,
)
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check
from scripts.web_claim_qualification_gate import (
    apply_web_claim_qualification_decision,
    build_web_claim_qualification_decision,
    run_web_claim_qualification_gate_check,
    write_web_claim_qualification_decision,
)
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled


REPO_ROOT = Path(__file__).resolve().parents[1]
DECISION_ID = "web_claim_qualification_decision_web_device_001_000001"
CLAIM_IDS = [CLAIM_HOUSING_ID, CLAIM_MATERIAL_ID, CLAIM_PROCESS_ID]
RATIONALE = "Converted web Claims are supported by reviewed converted Evidence and captured cached Source provenance."


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prepare_release_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def prepare_qualified_web_root(root):
    run_web_device_001_candidate_conversion(root)
    decision = build_web_claim_qualification_decision(root, CLAIM_IDS, decision_id=DECISION_ID, rationale=RATIONALE)
    write_web_claim_qualification_decision(root, decision)
    apply_web_claim_qualification_decision(root, DECISION_ID)
    run_web_claim_qualification_gate_check(root)


def snapshot_store(root, relative):
    path = Path(root) / relative
    if not path.exists():
        return {}
    return {
        item.name: item.read_text(encoding="utf-8", errors="replace")
        for item in sorted(path.glob("*.json"))
        if item.is_file()
    }


class WebBomIntegrationGateTests(unittest.TestCase):
    def test_qualified_item_and_material_claims_are_eligible_but_process_claim_is_excluded(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            item = validate_web_claim_bom_eligibility(temp_dir, CLAIM_HOUSING_ID)
            material = validate_web_claim_bom_eligibility(temp_dir, CLAIM_MATERIAL_ID)
            process = validate_web_claim_bom_eligibility(temp_dir, CLAIM_PROCESS_ID)

            self.assertTrue(item["passed"])
            self.assertTrue(item["eligible"])
            self.assertTrue(material["passed"])
            self.assertTrue(material["eligible"])
            self.assertTrue(process["passed"])
            self.assertFalse(process["eligible"])
            self.assertEqual("process boundary restricted", process["reason"])

    def test_dry_run_plan_proposes_future_bom_item_with_claim_and_material_support(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            plan = build_web_bom_integration_dry_run_plan(temp_dir)
            validation = validate_web_bom_integration_dry_run_plan(temp_dir, plan)
            item_plan = plan["dry_run_bom_item_plans"][0]
            material_group = item_plan["proposed_material_field_group"]

            self.assertTrue(validation["passed"])
            self.assertEqual("item_web_device_001_housing", item_plan["proposed_bom_item_id"])
            self.assertIn(CLAIM_HOUSING_ID, item_plan["proposed_supporting_claims"])
            self.assertIn(CLAIM_MATERIAL_ID, material_group["material_claims"])
            self.assertEqual("ABS", material_group["material_name"])
            self.assertIn("evidence_web_device_001_housing_material_abs", material_group["material_evidence"])
            self.assertEqual("unknown", material_group["material_grade"])
            self.assertEqual("unknown", material_group["material_composition"])
            self.assertNotIn(CLAIM_PROCESS_ID, item_plan["proposed_supporting_claims"])
            self.assertIn(CLAIM_PROCESS_ID, item_plan["excluded_claims"])

    def test_dry_run_grouping_reports_excluded_process_claim(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            grouped = group_web_claims_for_bom_dry_run(temp_dir)
            claims = load_qualified_web_claims(temp_dir)

            self.assertEqual(3, len(claims))
            self.assertEqual(2, len(grouped["eligible_claims"]))
            self.assertEqual(1, len(grouped["excluded_claims"]))
            self.assertEqual(CLAIM_PROCESS_ID, grouped["excluded_claims"][0]["claim_id"])
            self.assertTrue(grouped["excluded_claims"][0]["boundary_preserved"])

    def test_dry_run_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            before = {
                "bom": snapshot_store(temp_dir, "stores/bom"),
                "claim": snapshot_store(temp_dir, "stores/claim"),
                "evidence": snapshot_store(temp_dir, "stores/evidence"),
                "conflict": snapshot_store(temp_dir, "stores/conflict"),
                "unknown_gap": snapshot_store(temp_dir, "stores/unknown_gap"),
            }

            build_web_bom_integration_dry_run_plan(temp_dir)
            report = run_web_bom_integration_gate_check(temp_dir)

            after = {
                "bom": snapshot_store(temp_dir, "stores/bom"),
                "claim": snapshot_store(temp_dir, "stores/claim"),
                "evidence": snapshot_store(temp_dir, "stores/evidence"),
                "conflict": snapshot_store(temp_dir, "stores/conflict"),
                "unknown_gap": snapshot_store(temp_dir, "stores/unknown_gap"),
            }
            self.assertEqual(before, after)
            self.assertTrue(report["passed"])
            self.assertEqual(0, report["actual_web_bom_object_count"])
            self.assertEqual(0, report["bom_integration_performed_count"])
            self.assertEqual(0, report["claim_bom_integration_performed_count"])

    def test_validation_rejects_forbidden_or_shortcut_plan_shapes(self):
        cases = [
            ("selected_process", "bad"),
            ("recommended_process", "bad"),
            ("manufacturing_feasibility", "bad"),
            ("reliability_score", 1),
            ("source_of_truth", True),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_qualified_web_root(temp_dir)
                    plan = build_web_bom_integration_dry_run_plan(temp_dir)
                    plan[field] = value
                    self.assertFalse(validate_web_bom_integration_dry_run_plan(temp_dir, plan)["passed"])

    def test_validation_rejects_direct_evidence_candidate_and_process_bom_mapping(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            plan = build_web_bom_integration_dry_run_plan(temp_dir)
            plan["dry_run_bom_item_plans"][0]["supporting_evidence"] = ["evidence_web_device_001_housing_exists"]
            self.assertFalse(validate_web_bom_integration_dry_run_plan(temp_dir, plan)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            plan = build_web_bom_integration_dry_run_plan(temp_dir)
            plan["dry_run_bom_item_plans"][0]["proposed_supporting_claims"] = [
                "web_evidence_candidate_packet_web_device_001_000001_candidate_001"
            ]
            self.assertFalse(validate_web_bom_integration_dry_run_plan(temp_dir, plan)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            plan = build_web_bom_integration_dry_run_plan(temp_dir)
            plan["dry_run_bom_item_plans"][0]["bom_process_fields"] = [CLAIM_PROCESS_ID]
            self.assertFalse(validate_web_bom_integration_dry_run_plan(temp_dir, plan)["passed"])

    def test_gate_report_writes_json_markdown_and_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            report = run_web_bom_integration_gate_check(temp_dir)
            events = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(3, report["qualified_web_claim_count"])
            self.assertEqual(2, report["bom_eligible_claim_count"])
            self.assertGreaterEqual(report["process_boundary_restricted_count"], 1)
            self.assertGreaterEqual(report["dry_run_bom_item_plan_count"], 1)
            self.assertEqual(0, report["actual_web_bom_object_count"])
            self.assertEqual(0, report["direct_evidence_to_bom_violation_count"])
            self.assertTrue((Path(temp_dir) / "views/web_bom_integration_gate_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_bom_integration_gate_report.md").is_file())
            self.assertGreater(len(events), before)
            self.assertIn("web_bom_integration_gate_check_run", {event["event"] for event in events})

    def test_no_network_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            self.assertTrue(check_no_web_runtime_enabled(temp_dir)["passed"])

    def test_compatibility_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            run_web_bom_integration_gate_check(temp_dir)

            self.assertTrue(run_web_claim_qualification_gate_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_bom_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_candidate_review_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_device_001_candidate_conversion(temp_dir)["passed"])
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
