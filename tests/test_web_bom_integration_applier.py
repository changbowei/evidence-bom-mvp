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
from scripts.web_bom_integration_applier import (
    APPLICATION_ID,
    BOM_ITEM_ID,
    DECISION_ID,
    build_web_bom_integration_decision,
    apply_web_bom_integration_decision,
    run_web_bom_integration_application_check,
    validate_web_bom_integration_decision,
    write_web_bom_integration_decision,
)
from scripts.web_bom_integration_gate import run_web_bom_integration_gate_check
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
QUALIFICATION_DECISION_ID = "web_claim_qualification_decision_web_device_001_000001"
CLAIM_IDS = [CLAIM_HOUSING_ID, CLAIM_MATERIAL_ID, CLAIM_PROCESS_ID]
QUALIFICATION_RATIONALE = "Converted web Claims are supported by reviewed converted Evidence and captured cached Source provenance."
INTEGRATION_RATIONALE = "Qualified web item and material Claims passed the dry-run gate and are approved for controlled BOM integration."


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def store_ids(root, store, prefix):
    path = Path(root) / "stores" / store
    if not path.exists():
        return []
    return sorted(item.stem for item in path.glob(f"{prefix}*.json"))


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
    decision_path = Path(root) / "stores/review" / f"{QUALIFICATION_DECISION_ID}.json"
    if not decision_path.exists():
        decision = build_web_claim_qualification_decision(
            root,
            CLAIM_IDS,
            decision_id=QUALIFICATION_DECISION_ID,
            rationale=QUALIFICATION_RATIONALE,
        )
        write_web_claim_qualification_decision(root, decision)
    application_path = Path(root) / "stores/review" / f"web_claim_qualification_application_{QUALIFICATION_DECISION_ID}.json"
    if not application_path.exists():
        apply_web_claim_qualification_decision(root, QUALIFICATION_DECISION_ID)
    run_web_claim_qualification_gate_check(root)
    run_web_bom_integration_gate_check(root)


def apply_controlled_web_bom(root):
    decision = build_web_bom_integration_decision(root, decision_id=DECISION_ID, rationale=INTEGRATION_RATIONALE)
    written = write_web_bom_integration_decision(root, decision)
    application = apply_web_bom_integration_decision(root, DECISION_ID)
    report = run_web_bom_integration_application_check(root)
    return written, application, report


class WebBomIntegrationApplierTests(unittest.TestCase):
    def test_builds_and_validates_bom_integration_decision(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            decision = build_web_bom_integration_decision(temp_dir, decision_id=DECISION_ID, rationale=INTEGRATION_RATIONALE)
            validation = validate_web_bom_integration_decision(temp_dir, decision)

            self.assertTrue(validation["passed"])
            self.assertEqual("Review Decision", decision["object_type"])
            self.assertEqual("web_bom_integration_decision", decision["decision_type"])
            self.assertEqual(BOM_ITEM_ID, decision["proposed_bom_item_id"])
            self.assertEqual(CLAIM_HOUSING_ID, decision["item_claim_id"])
            self.assertEqual(CLAIM_MATERIAL_ID, decision["material_claim_id"])
            self.assertIn(CLAIM_PROCESS_ID, decision["excluded_claim_ids"])

    def test_decision_validation_rejects_missing_rationale_and_forbidden_shortcuts(self):
        cases = [
            ("decision_rationale", ""),
            ("selected_process", "bad"),
            ("manufacturing_feasibility", "bad"),
            ("reliability_score", 1),
            ("supporting_claims", ["evidence_web_device_001_housing_exists"]),
            ("supporting_claims", ["web_evidence_candidate_packet_web_device_001_000001_candidate_001"]),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_qualified_web_root(temp_dir)
                    decision = build_web_bom_integration_decision(temp_dir, decision_id=DECISION_ID, rationale=INTEGRATION_RATIONALE)
                    decision[field] = value

                    self.assertFalse(validate_web_bom_integration_decision(temp_dir, decision)["passed"])

    def test_apply_decision_creates_controlled_web_bom_item_with_material_support(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            before_events = len(list_audit_events(temp_dir))

            decision, application, report = apply_controlled_web_bom(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            material_group = item["material_field_group"]
            item_claim = read_json(temp_dir, f"stores/claim/{CLAIM_HOUSING_ID}.json")
            material_claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
            process_claim = read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json")
            events = list_audit_events(temp_dir)

            self.assertEqual(DECISION_ID, decision["object_id"])
            self.assertEqual(APPLICATION_ID, application["object_id"])
            self.assertEqual("BOM Item", item["object_type"])
            self.assertEqual([CLAIM_HOUSING_ID], item["supporting_claims"])
            self.assertFalse(any(value.startswith("evidence_") for value in item["supporting_claims"]))
            self.assertFalse(any("candidate" in value for value in item["supporting_claims"]))
            self.assertEqual("material_known", material_group["material_status"])
            self.assertEqual("ABS", material_group["material_name"])
            self.assertIn(CLAIM_MATERIAL_ID, material_group["material_claims"])
            self.assertIn("evidence_web_device_001_housing_material_abs", material_group["material_evidence"])
            self.assertEqual("unknown", material_group["material_grade"]["status"])
            self.assertEqual("unknown", material_group["material_composition"]["status"])
            self.assertNotIn(CLAIM_PROCESS_ID, item["supporting_claims"])
            self.assertNotIn("selected_process", json.dumps(item))
            self.assertNotIn("manufacturing_feasibility", json.dumps(item))
            self.assertTrue(item_claim["bom_integration_performed"])
            self.assertTrue(material_claim["bom_integration_performed"])
            self.assertFalse(process_claim["bom_integration_performed"])
            self.assertFalse(process_claim["bom_integration_eligible"])
            self.assertEqual([BOM_ITEM_ID], application["created_bom_items"])
            self.assertFalse(application["direct_evidence_to_bom_performed"])
            self.assertEqual(1, report["created_web_bom_item_count"])
            self.assertEqual(2, report["integrated_claim_count"])
            self.assertEqual(1, report["material_claim_applied_count"])
            self.assertEqual(1, report["process_claim_excluded_count"])
            self.assertEqual(0, report["direct_evidence_to_bom_violation_count"])
            self.assertEqual(0, report["process_boundary_violation_count"])
            self.assertEqual(0, report["source_of_truth_violation_count"])
            self.assertEqual(0, report["unknown_gap_created_count"])
            self.assertGreater(len(events), before_events)
            self.assertIn("web_bom_integration_decision_created", {event["event"] for event in events})
            self.assertIn("web_bom_item_created", {event["event"] for event in events})
            self.assertIn("web_bom_integration_application_created", {event["event"] for event in events})

    def test_no_forbidden_downstream_objects_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            apply_controlled_web_bom(temp_dir)

            self.assertEqual([BOM_ITEM_ID], store_ids(temp_dir, "bom", "item_web_device_001"))
            self.assertFalse(store_ids(temp_dir, "conflict", "conflict_web"))
            self.assertFalse(store_ids(temp_dir, "unknown_gap", "unknown_web"))
            self.assertFalse(store_ids(temp_dir, "unknown_gap", "gap_web"))
            self.assertFalse(list((Path(temp_dir) / "extracted").glob("web_*")))

    def test_evidence_bom_view_renders_controlled_web_item(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)

            apply_controlled_web_bom(temp_dir)
            text = (Path(temp_dir) / "views/evidence_bom_view.md").read_text(encoding="utf-8")

            self.assertIn(BOM_ITEM_ID, text)
            self.assertIn("material_known", text)
            self.assertIn("ABS", text)
            self.assertIn(CLAIM_HOUSING_ID, text)
            self.assertIn(CLAIM_MATERIAL_ID, text)
            self.assertIn("evidence_web_device_001_housing_material_abs", text)
            self.assertIn("This is not source of truth.", text)
            self.assertNotIn("source_of_truth: true", text)
            self.assertNotIn("selected_process", text)

    def test_application_check_writes_report_and_compatibility_checks_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_web_root(temp_dir)
            apply_controlled_web_bom(temp_dir)

            self.assertTrue((Path(temp_dir) / "views/web_bom_integration_application_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_bom_integration_application_report.md").is_file())
            self.assertTrue(run_web_bom_integration_gate_check(temp_dir)["passed"])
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

    def test_no_network_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)

            self.assertTrue(check_no_web_runtime_enabled(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
