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
from scripts.web_cache_provenance import run_web_cache_provenance_check
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_candidate_review_planner import run_web_candidate_review_planning_check
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_claim_qualification_gate import (
    apply_web_claim_qualification_decision,
    build_web_claim_qualification_decision,
    list_web_claim_qualification_decisions,
    run_web_claim_qualification_gate_check,
    validate_web_claim_qualification_decision,
    validate_web_claim_qualification_eligibility,
    validate_web_claim_qualification_outputs,
    write_web_claim_qualification_decision,
)
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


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


def prepare_web_conversion_root(root):
    run_web_device_001_candidate_conversion(root)


def prepare_release_root(root):
    root_path = Path(root)
    for file_name in ("README.md",):
        shutil.copy2(REPO_ROOT / file_name, root_path / file_name)
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def snapshot_forbidden_output_dirs(root):
    snapshot = {}
    for relative in ("extracted", "stores/bom", "stores/conflict", "stores/unknown_gap"):
        path = Path(root) / relative
        snapshot[relative] = {
            item.name: item.read_text(encoding="utf-8", errors="replace") if item.is_file() else ""
            for item in sorted(path.glob("*.json"))
        } if path.exists() else {}
    return snapshot


def build_and_write_decision(root, claim_ids=None):
    decision = build_web_claim_qualification_decision(
        root,
        claim_ids or CLAIM_IDS,
        decision_id=DECISION_ID,
        rationale=RATIONALE,
    )
    return write_web_claim_qualification_decision(root, decision)


class WebClaimQualificationGateTests(unittest.TestCase):
    def test_qualification_eligibility_passes_for_reviewed_converted_web_claim(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)

            result = validate_web_claim_qualification_eligibility(temp_dir, CLAIM_MATERIAL_ID)

            self.assertTrue(result["passed"])

    def test_qualification_eligibility_fails_for_missing_traceability_or_support(self):
        cases = [
            ("review_decision_id", ""),
            ("supporting_evidence", ["web_evidence_candidate_packet_web_device_001_000001_candidate_001"]),
            ("supporting_evidence", ["evidence_web_missing"]),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_web_conversion_root(temp_dir)
                    claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
                    claim[field] = value
                    write_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json", claim)

                    self.assertFalse(validate_web_claim_qualification_eligibility(temp_dir, CLAIM_MATERIAL_ID)["passed"])

    def test_qualification_eligibility_fails_for_bad_evidence_and_source_state(self):
        cases = [
            ("stores/evidence/evidence_web_device_001_housing_material_abs.json", "source_id", ""),
            ("stores/source/source_web_device_001_manual.json", "cache_status", "not_cached"),
            ("stores/source/source_web_device_001_manual.json", "provenance_status", "not_captured"),
        ]
        for relative_path, field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_web_conversion_root(temp_dir)
                    data = read_json(temp_dir, relative_path)
                    data[field] = value
                    write_json(temp_dir, relative_path, data)

                    self.assertFalse(validate_web_claim_qualification_eligibility(temp_dir, CLAIM_MATERIAL_ID)["passed"])

    def test_qualification_eligibility_fails_for_boundary_violations(self):
        for field in ("source_of_truth", "selected_process", "manufacturing_feasibility", "reliability_score"):
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_web_conversion_root(temp_dir)
                    claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
                    claim[field] = True
                    write_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json", claim)

                    self.assertFalse(validate_web_claim_qualification_eligibility(temp_dir, CLAIM_MATERIAL_ID)["passed"])

    def test_build_decision_creates_review_decision_object(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)

            written = build_and_write_decision(temp_dir)
            listed = list_web_claim_qualification_decisions(temp_dir)

            self.assertEqual("Review Decision", written["object_type"])
            self.assertEqual("web_claim_qualification_decision", written["decision_type"])
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{DECISION_ID}.json").is_file())
            self.assertIn(DECISION_ID, {item["object_id"] for item in listed})

    def test_decision_validation_rejects_missing_rationale_and_forbidden_actions(self):
        cases = [
            ("decision_rationale", ""),
            ("bom_integration_authorized", True),
            ("notes", "BOM Item created"),
            ("selected_process", "not allowed"),
            ("manufacturing_feasibility", "not allowed"),
            ("reliability_score", "not allowed"),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_web_conversion_root(temp_dir)
                    decision = build_web_claim_qualification_decision(temp_dir, CLAIM_IDS, decision_id=DECISION_ID, rationale=RATIONALE)
                    decision[field] = value

                    self.assertFalse(validate_web_claim_qualification_decision(temp_dir, decision)["passed"])

    def test_apply_decision_qualifies_accepted_web_claims(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            build_and_write_decision(temp_dir)

            application = apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            self.assertEqual("Review Application", application["object_type"])
            self.assertFalse(application["bom_integration_performed"])
            self.assertFalse(application["bom_item_created"])
            self.assertTrue(validate_web_claim_qualification_outputs(temp_dir, application)["passed"])
            for claim_id in CLAIM_IDS:
                claim = read_json(temp_dir, f"stores/claim/{claim_id}.json")
                self.assertEqual("qualified", claim["status"])
                self.assertEqual(DECISION_ID, claim["qualification_decision_id"])
                self.assertEqual(RATIONALE, claim["qualification_rationale"])
                self.assertFalse(claim["bom_integration_performed"])
                self.assertTrue(claim["bom_integration_decision_required"])
                self.assertTrue(claim["qualification_history"])

    def test_item_and_material_claims_can_be_future_bom_eligible_but_process_claim_cannot(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            build_and_write_decision(temp_dir)
            apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            item_claim = read_json(temp_dir, f"stores/claim/{CLAIM_HOUSING_ID}.json")
            material_claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
            process_claim = read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json")

            self.assertTrue(item_claim["bom_integration_eligible"])
            self.assertTrue(material_claim["bom_integration_eligible"])
            self.assertEqual("source-explicit process-related", process_claim["claim_type"])
            self.assertTrue(process_claim["process_boundary_restricted"])
            self.assertFalse(process_claim["bom_integration_eligible"])
            self.assertNotIn("selected_process", json.dumps(process_claim))
            self.assertNotIn("manufacturing_feasibility", json.dumps(process_claim))

    def test_rejected_and_deferred_claims_are_not_qualified(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            decision = build_web_claim_qualification_decision(temp_dir, CLAIM_IDS, decision_id=DECISION_ID, rationale=RATIONALE)
            decision["claim_decisions"][0].update({"decision": "reject", "qualification_allowed": False, "bom_integration_eligible_after_qualification": False})
            decision["claim_decisions"][1].update({"decision": "defer", "qualification_allowed": False, "bom_integration_eligible_after_qualification": False})
            decision["qualification_authorized"] = True
            write_web_claim_qualification_decision(temp_dir, decision)

            application = apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            self.assertIn(CLAIM_HOUSING_ID, application["rejected_claims"])
            self.assertIn(CLAIM_MATERIAL_ID, application["deferred_claims"])
            self.assertEqual("candidate", read_json(temp_dir, f"stores/claim/{CLAIM_HOUSING_ID}.json")["status"])
            self.assertEqual("candidate", read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")["status"])
            self.assertEqual("qualified", read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json")["status"])

    def test_no_forbidden_downstream_objects_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            before = snapshot_forbidden_output_dirs(temp_dir)
            build_and_write_decision(temp_dir)

            application = apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            self.assertEqual(before, snapshot_forbidden_output_dirs(temp_dir))
            self.assertFalse(application["conflict_resolution_performed"])
            self.assertFalse(application["unknown_closure_performed"])

    def test_audit_events_are_created_for_decision_and_application(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            build_and_write_decision(temp_dir)
            apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            events = list_audit_events(temp_dir)
            event_names = {event["event"] for event in events}
            self.assertGreaterEqual(len(events), before + 5)
            self.assertIn("web_claim_qualification_decision_created", event_names)
            self.assertIn("web_claim_qualified_by_gate", event_names)
            self.assertIn("web_claim_qualification_application_created", event_names)

    def test_qualification_gate_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            build_and_write_decision(temp_dir)
            apply_web_claim_qualification_decision(temp_dir, DECISION_ID)

            report = run_web_claim_qualification_gate_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertGreater(report["qualified_web_claim_count"], 0)
            self.assertEqual(0, report["bom_integration_performed_count"])
            self.assertEqual(0, report["bom_item_created_count"])
            self.assertTrue((Path(temp_dir) / "views/web_claim_qualification_gate_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_claim_qualification_gate_report.md").is_file())

    def test_compatibility_checks_still_pass_after_qualification(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            build_and_write_decision(temp_dir)
            apply_web_claim_qualification_decision(temp_dir, DECISION_ID)
            run_web_claim_qualification_gate_check(temp_dir)

            self.assertTrue(run_web_claim_bom_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_candidate_review_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_device_001_candidate_conversion(temp_dir)["passed"])
            self.assertTrue(run_web_candidate_review_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])

    def test_no_network_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            self.assertTrue(check_no_web_runtime_enabled(temp_dir)["passed"])

    def test_core_release_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_web_conversion_root(temp_dir)
            build_and_write_decision(temp_dir)
            apply_web_claim_qualification_decision(temp_dir, DECISION_ID)
            run_web_claim_qualification_gate_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
