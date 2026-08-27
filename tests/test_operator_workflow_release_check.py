import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.operator_workflow_release_check import (
    NOT_READY_RECOMMENDATION,
    READY_RECOMMENDATION,
    RELEASE_CANDIDATE,
    check_live_fetch_disabled,
    check_live_search_disabled,
    check_material_boundary,
    check_network_disabled,
    check_operator_confirmation_boundaries,
    check_process_boundary,
    check_root_store_cleanliness,
    check_step57_closure,
    check_traceability_boundary,
    run_operator_workflow_release_check,
    _check_bom_claim_support_boundary,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
STEP57 = REPO_ROOT / "views/operator_search_to_bom_demo_report.json"


def snapshot(path):
    path = Path(path)
    return {item.relative_to(path).as_posix(): item.read_bytes() for item in sorted(path.rglob("*")) if item.is_file()} if path.exists() else {}


def prepare_report_root(root):
    root = Path(root)
    (root / "views").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    for relative in ("stores/source", "stores/evidence", "stores/claim", "stores/bom", "stores/review", "stores/lifecycle", "sources/web_cache", "extracted"):
        (root / relative).mkdir(parents=True, exist_ok=True)
    shutil.copy2(STEP57, root / "views/operator_search_to_bom_demo_report.json")
    shutil.copy2(REPO_ROOT / "scripts/run_operator_search_to_bom_demo.py", root / "scripts/run_operator_search_to_bom_demo.py")


def mutate_report(root, **updates):
    path = Path(root) / "views/operator_search_to_bom_demo_report.json"
    data = json.loads(path.read_text(encoding="utf-8")); data.update(updates)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class OperatorWorkflowReleaseCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stores = ("source", "evidence", "claim", "bom", "review", "lifecycle")
        cls.before = {store: snapshot(REPO_ROOT / "stores" / store) for store in stores}
        cls.audit_before = len(list((REPO_ROOT / "stores/audit").glob("audit_operator_workflow_release_check_run_*.json")))
        cls.report = run_operator_workflow_release_check(REPO_ROOT)
        cls.after = {store: snapshot(REPO_ROOT / "stores" / store) for store in stores}
        cls.audit_after = len(list((REPO_ROOT / "stores/audit").glob("audit_operator_workflow_release_check_run_*.json")))

    def test_successful_release_report_and_recommendation(self):
        self.assertTrue(self.report["passed"])
        self.assertEqual("passed", self.report["status"])
        self.assertEqual(RELEASE_CANDIDATE, self.report["release_candidate"])
        self.assertEqual(READY_RECOMMENDATION, self.report["release_recommendation"])
        self.assertEqual([], self.report["blocking_issues"])
        self.assertTrue((REPO_ROOT / "views/operator_workflow_release_report.json").is_file())
        self.assertTrue((REPO_ROOT / "views/operator_workflow_release_report.md").is_file())

    def test_release_boundaries_and_disabled_runtime_pass(self):
        for field in (
            "isolated_operator_demo_passed", "operator_confirmation_boundary_passed",
            "root_store_cleanliness_passed", "traceability_boundary_passed",
            "bom_claim_support_boundary_passed", "material_boundary_passed",
            "process_boundary_passed",
        ):
            self.assertTrue(self.report[field], field)
        self.assertFalse(self.report["live_search_enabled"])
        self.assertFalse(self.report["live_fetch_enabled"])
        self.assertFalse(self.report["network_access_allowed"])
        self.assertFalse(self.report["provider_clients_enabled"])
        self.assertEqual(0, self.report["direct_evidence_to_bom_violation_count"])

    def test_release_checker_does_not_mutate_knowledge_and_appends_one_event(self):
        self.assertEqual(self.before, self.after)
        self.assertEqual(self.audit_before + 1, self.audit_after)

    def test_prior_releases_profiles_policy_validation_and_audit_pass(self):
        self.assertTrue(all(self.report["baseline_checks"].values()))
        self.assertTrue(all(self.report["runtime_profile_checks"].values()))
        self.assertEqual(0, self.report["policy_violation_count"])
        self.assertEqual(0, self.report["validation_violation_count"])
        self.assertEqual(0, self.report["audit_violation_count"])

    def test_step57_report_is_required_and_failed_closure_blocks(self):
        with TemporaryDirectory() as root:
            self.assertFalse(check_step57_closure(root)["passed"])
        for update in ({"passed": False, "status": "failed"}, {"blocking_issues": [{"rule": "x"}]}, {"isolated_workspace_used": False}):
            with self.subTest(update=update), TemporaryDirectory() as root:
                prepare_report_root(root); mutate_report(root, **update)
                self.assertFalse(check_step57_closure(root)["passed"])

    def test_unconfirmed_stage_and_traceability_boundaries_are_enforced(self):
        with TemporaryDirectory() as root:
            prepare_report_root(root)
            path = Path(root) / "views/operator_search_to_bom_demo_report.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["blocked_action_checks"]["cache"]["status"] = "passed"
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(check_operator_confirmation_boundaries(root)["passed"])
        with TemporaryDirectory() as root:
            prepare_report_root(root); mutate_report(root, converted_claims_initially_unqualified=False)
            self.assertFalse(check_traceability_boundary(root)["passed"])

    def test_root_store_cleanliness_detects_operator_demo_objects(self):
        with TemporaryDirectory() as root:
            prepare_report_root(root)
            (Path(root) / "stores/source/source_web_search_registration_operator_demo_bad.json").write_text("{}", encoding="utf-8")
            result = check_root_store_cleanliness(root)
            self.assertFalse(result["passed"]); self.assertEqual(1, result["violation_count"])

    def test_direct_evidence_and_candidate_bom_support_are_blocked(self):
        cases = (
            {"direct_evidence_to_bom_violation_count": 1},
            {"evidence_candidate_to_bom_violation_count": 1},
            {"bom_supporting_claims": ["evidence_web_bad"]},
            {"bom_supporting_claims": ["web_evidence_candidate_bad"]},
        )
        for update in cases:
            with self.subTest(update=update), TemporaryDirectory() as root:
                prepare_report_root(root); mutate_report(root, **update)
                self.assertFalse(_check_bom_claim_support_boundary(root)["passed"])

    def test_material_specificity_and_process_integration_are_blocked(self):
        for update in ({"material_grade": "ABS-GF30"}, {"material_composition": "30 percent glass"}):
            with self.subTest(update=update), TemporaryDirectory() as root:
                prepare_report_root(root); mutate_report(root, **update)
                self.assertFalse(check_material_boundary(root)["passed"])
        for update in (
            {"process_boundary_preserved": False},
            {"process_claim_bom_integration_eligible": True},
            {"process_claim_bom_integration_performed": True},
        ):
            with self.subTest(update=update), TemporaryDirectory() as root:
                prepare_report_root(root); mutate_report(root, **update)
                self.assertFalse(check_process_boundary(root)["passed"])

    def test_forbidden_process_fields_are_detected(self):
        field_names = ("selected" + "_process", "manufacturing" + "_feasibility", "reliability" + "_score")
        for field in field_names:
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_report_root(root)
                path = Path(root) / "stores/bom/item_bad.json"
                path.write_text(json.dumps({"object_type": "BOM Item", field: "bad"}), encoding="utf-8")
                self.assertFalse(check_process_boundary(root)["passed"])

    def test_live_search_fetch_network_and_provider_enablement_are_blocked(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "config/live_search_adapter_config.json"; path.parent.mkdir(parents=True)
            for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled", "live_mode_allowed"):
                path.write_text(json.dumps({field: True}), encoding="utf-8")
                self.assertFalse(check_live_search_disabled(root)["passed"])
        with TemporaryDirectory() as root:
            path = Path(root) / "config/web_fetch_adapter_config.json"; path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"live_fetch_enabled": True}), encoding="utf-8")
            self.assertFalse(check_live_fetch_disabled(root)["passed"])
        with TemporaryDirectory() as root:
            scripts = Path(root) / "scripts"; scripts.mkdir()
            marker = "requests" + ".get"
            (scripts / "search_workflow_cli.py").write_text(marker + "('https://example.invalid')\n", encoding="utf-8")
            self.assertFalse(check_network_disabled(root)["passed"])

    def test_validation_baseline_failures_change_recommendation(self):
        bad = {
            "existing_release_baselines": {"passed": True, "blocking_issues": [], "checks": {}},
            "policy_validation_audit": {"passed": False, "blocking_issues": [{"rule": "policy_validator", "message": "failed", "blocking": True}], "policy_violation_count": 1, "validation_violation_count": 1, "audit_violation_count": 1},
            "runtime_profiles": {"passed": True, "blocking_issues": [], "checks": {}},
        }
        with patch("scripts.operator_workflow_release_check._run_isolated_baselines", return_value=bad), patch("scripts.operator_workflow_release_check.write_operator_workflow_release_report", side_effect=lambda root, report: report):
            report = run_operator_workflow_release_check(REPO_ROOT)
        self.assertFalse(report["passed"])
        self.assertEqual(NOT_READY_RECOMMENDATION, report["release_recommendation"])
        self.assertEqual(1, report["policy_violation_count"])
        self.assertEqual(1, report["validation_violation_count"])
        self.assertEqual(1, report["audit_violation_count"])


if __name__ == "__main__":
    unittest.main()
