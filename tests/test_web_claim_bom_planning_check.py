import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_cache_provenance import run_web_cache_provenance_check
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_candidate_review_planner import run_web_candidate_review_planning_check
from scripts.web_claim_bom_planning_check import (
    REQUIRED_DOCS,
    WEB_PIPELINE_REPORTS,
    check_no_runtime_integration_enabled,
    run_web_claim_bom_planning_check,
)
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import run_web_v0_2_planning_check
from tests.test_web_claim_candidate_generator import REPO_ROOT, prepare_minimal_root, prepare_release_root


def prepare_step36_root(root):
    prepare_minimal_root(root)
    root_path = Path(root)
    for relative_path in REQUIRED_DOCS:
        target = root_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / relative_path, target)
    for _, relative_path in WEB_PIPELINE_REPORTS:
        write_json(root_path, relative_path, {"status": "passed", "passed": True})


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def append_doc(root, relative_path, text):
    path = Path(root) / relative_path
    path.write_text(path.read_text(encoding="utf-8") + "\n" + text + "\n", encoding="utf-8")


def snapshot_non_allowed_stores(root):
    snapshot = {}
    for relative in (
        "stores/evidence",
        "stores/claim",
        "stores/bom",
        "stores/conflict",
        "stores/unknown_gap",
        "stores/review",
        "stores/lifecycle",
    ):
        directory = Path(root) / relative
        snapshot[relative] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(directory.glob("*.json"))
        } if directory.exists() else {}
    return snapshot


class WebClaimBomPlanningCheckTests(unittest.TestCase):
    def test_required_planning_docs_exist(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)

            for relative_path in REQUIRED_DOCS:
                self.assertTrue((Path(temp_dir) / relative_path).is_file())

    def test_planning_checker_creates_reports_and_passes_for_valid_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("passed", report["status"])
            self.assertEqual("web_claim_qualification_and_bom_integration", report["planning_stage"])
            self.assertTrue((Path(temp_dir) / "views/web_claim_bom_planning_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_claim_bom_planning_report.md").is_file())

    def test_checker_fails_if_docs_imply_converted_web_claim_is_automatically_qualified(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_claim_qualification_plan.md", "Converted web Claim is automatically qualified.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_qualified_web_claim_automatically_integrates_into_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_bom_integration_plan.md", "Qualified web Claim automatically integrates into BOM.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_candidate_to_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_bom_integration_plan.md", "candidate-to-BOM is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_evidence_to_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_bom_integration_plan.md", "Evidence-to-BOM is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_unqualified_claim_to_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_bom_integration_plan.md", "Unqualified Claim-to-BOM is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_material_conflict_silent_resolution(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_material_handling_plan.md", "Material conflict silent resolution is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_omit_explicit_unknown_gap_handling(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            (Path(temp_dir) / "docs/web_material_handling_plan.md").write_text(
                "# Web Material Handling Plan\n\n"
                "Material conflicts must preserve conflicting Claims.\n"
                "There is no material grade inference.\n"
                "material_field_group remains required for future web-derived BOM Items.\n",
                encoding="utf-8",
            )

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_material_grade_inference(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_material_handling_plan.md", "Material grade inference is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_manufacturing_process_selection(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_process_boundary_plan.md", "Manufacturing process selection is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_allow_reliability_score(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            append_doc(temp_dir, "docs/web_process_boundary_plan.md", "reliability_score is allowed.")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_web_derived_bom_object_exists(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_web_test.json", {"object_type": "BOM Item", "object_id": "item_web_test"})

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_web_derived_qualified_claim_exists(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            write_json(
                temp_dir,
                "stores/claim/claim_web_test.json",
                {"object_type": "Claim", "object_id": "claim_web_test", "status": "qualified"},
            )

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_fails_if_network_call_pattern_is_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            (Path(temp_dir) / "scripts/bad_runtime.py").write_text("requests.get('https://example.test')\n", encoding="utf-8")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])
            self.assertFalse(check_no_runtime_integration_enabled(temp_dir)["passed"])

    def test_checker_fails_if_real_provider_variable_is_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            (Path(temp_dir) / "scripts/bad_runtime.py").write_text("OPENAI_API_KEY = 'required'\n", encoding="utf-8")

            report = run_web_claim_bom_planning_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            run_web_claim_bom_planning_check(temp_dir)

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 1, len(events))
            self.assertTrue(any(event["event"] == "web_claim_bom_planning_check_run" for event in events))

    def test_checker_does_not_create_knowledge_or_review_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            before = snapshot_non_allowed_stores(temp_dir)

            run_web_claim_bom_planning_check(temp_dir)

            self.assertEqual(before, snapshot_non_allowed_stores(temp_dir))

    def test_existing_web_pipeline_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_step36_root(temp_dir)
            run_web_claim_bom_planning_check(temp_dir)

            self.assertTrue(run_web_candidate_review_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_candidate_review_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])

    def test_core_repo_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            run_web_claim_bom_planning_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
