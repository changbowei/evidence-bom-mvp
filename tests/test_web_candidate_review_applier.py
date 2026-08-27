import json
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
from scripts.web_candidate_review_applier import (
    apply_web_candidate_review_decision,
    build_web_candidate_review_decision_template,
    list_web_candidate_review_decisions,
    run_web_candidate_review_application_check,
    validate_web_candidate_conversion_outputs,
    validate_web_candidate_review_decision,
    write_web_candidate_review_decision,
)
from scripts.web_candidate_review_planner import (
    build_web_candidate_review_packet,
    run_web_candidate_review_planning_check,
    write_web_candidate_review_packet,
)
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check
from tests.test_web_claim_candidate_generator import (
    REPO_ROOT,
    create_claim_packet,
    prepare_minimal_root,
    prepare_release_root,
    read_json,
)


REVIEW_PACKET_ID = "web_candidate_review_packet_000001"
DECISION_ID = "web_candidate_review_decision_000001"


def create_review_packet(root):
    create_claim_packet(root)
    packet = build_web_candidate_review_packet(root, review_packet_id=REVIEW_PACKET_ID)
    return write_web_candidate_review_packet(root, packet)


def build_accepting_decision(root, claim_type=None):
    packet = read_json(root, f"stores/review/{REVIEW_PACKET_ID}.json")
    decision = build_web_candidate_review_decision_template(root, REVIEW_PACKET_ID, decision_id=DECISION_ID)
    claim_candidate = next(
        candidate
        for candidate in packet["claim_candidates"]
        if claim_type is None or candidate["proposed_claim_type"] == claim_type
    )
    evidence_candidate_id = claim_candidate["evidence_candidate_refs"][0]
    evidence_decision = next(
        item for item in decision["evidence_candidate_decisions"] if item["evidence_candidate_id"] == evidence_candidate_id
    )
    claim_decision = next(
        item for item in decision["claim_candidate_decisions"] if item["claim_candidate_id"] == claim_candidate["claim_candidate_id"]
    )
    evidence_decision.update(
        {
            "decision": "accept_for_conversion",
            "rationale": "Reviewer accepts verbatim source excerpt for conversion.",
            "target_evidence_object_id": f"evidence_web_{evidence_candidate_id[-3:]}",
            "conversion_allowed": True,
        }
    )
    claim_decision.update(
        {
            "decision": "accept_for_conversion",
            "rationale": "Reviewer accepts explicit claim candidate for conversion.",
            "target_claim_object_id": f"claim_web_{claim_candidate['claim_candidate_id'][-3:]}",
            "required_evidence_candidate_ids": [evidence_candidate_id],
            "conversion_allowed": True,
        }
    )
    decision["conversion_authorized"] = True
    return decision, evidence_decision["target_evidence_object_id"], claim_decision["target_claim_object_id"]


def snapshot_non_allowed_dirs(root):
    snapshot = {}
    for relative in ("extracted", "stores/bom", "stores/conflict", "stores/unknown_gap"):
        path = Path(root) / relative
        snapshot[relative] = sorted(item.name for item in path.glob("*")) if path.exists() else []
    return snapshot


class WebCandidateReviewApplierTests(unittest.TestCase):
    def test_builds_review_decision_template_from_review_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)

            decision = build_web_candidate_review_decision_template(temp_dir, REVIEW_PACKET_ID, decision_id=DECISION_ID)

            self.assertEqual("Review Decision", decision["object_type"])
            self.assertEqual("web_candidate_conversion_decision", decision["decision_type"])
            self.assertEqual("decision_recorded", decision["status"])
            self.assertEqual(REVIEW_PACKET_ID, decision["review_packet_id"])
            self.assertTrue(decision["evidence_candidate_decisions"])
            self.assertTrue(decision["claim_candidate_decisions"])
            self.assertFalse(decision["bom_integration_authorized"])
            self.assertTrue(validate_web_candidate_review_decision(temp_dir, decision)["passed"])

    def test_review_decision_writes_under_review_store_and_lists(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision = build_web_candidate_review_decision_template(temp_dir, REVIEW_PACKET_ID, decision_id=DECISION_ID)

            written = write_web_candidate_review_decision(temp_dir, decision)
            listed = list_web_candidate_review_decisions(temp_dir)

            self.assertEqual("Review Decision", written["object_type"])
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{DECISION_ID}.json").is_file())
            self.assertEqual(DECISION_ID, listed[0]["object_id"])

    def test_review_decision_rejects_missing_rationale_and_unsafe_flags(self):
        cases = [
            ("decision_rationale", ""),
            ("bom_integration_authorized", True),
            ("notes", "claim qualified"),
            ("selected_process", "not allowed"),
            ("manufacturing_feasibility", "not allowed"),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_minimal_root(temp_dir)
                    create_review_packet(temp_dir)
                    decision = build_web_candidate_review_decision_template(temp_dir, REVIEW_PACKET_ID, decision_id=DECISION_ID)
                    decision[field] = value

                    self.assertFalse(validate_web_candidate_review_decision(temp_dir, decision)["passed"])

    def test_applying_accepted_candidates_creates_evidence_and_claim(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision, evidence_id, claim_id = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)

            application = apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            evidence = read_json(temp_dir, f"stores/evidence/{evidence_id}.json")
            claim = read_json(temp_dir, f"stores/claim/{claim_id}.json")

            self.assertIn(evidence_id, application["converted_evidence_objects"])
            self.assertIn(claim_id, application["converted_claim_objects"])
            self.assertEqual("Evidence", evidence["object_type"])
            self.assertEqual("candidate", evidence["status"])
            self.assertTrue(evidence["source_id"])
            self.assertTrue(evidence["source_location_detail"])
            self.assertIn(evidence["content"], ["The test device includes a housing.", "The housing material is ABS.", "The housing is injection molded ABS."])
            self.assertEqual(DECISION_ID, evidence["review_decision_id"])
            self.assertEqual("Claim", claim["object_type"])
            self.assertEqual("candidate", claim["status"])
            self.assertIn(evidence_id, claim["supporting_evidence"])
            self.assertNotIn("candidate", claim["supporting_evidence"][0])
            self.assertEqual(DECISION_ID, claim["review_decision_id"])
            self.assertTrue(validate_web_candidate_conversion_outputs(temp_dir, application)["passed"])

    def test_rejected_and_deferred_candidates_do_not_create_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision = build_web_candidate_review_decision_template(temp_dir, REVIEW_PACKET_ID, decision_id=DECISION_ID)
            decision["evidence_candidate_decisions"][0]["decision"] = "reject"
            decision["evidence_candidate_decisions"][0]["rationale"] = "Reviewer rejects candidate."
            decision["claim_candidate_decisions"][0]["decision"] = "request_more_context"
            decision["claim_candidate_decisions"][0]["rationale"] = "Reviewer needs more context."
            write_web_candidate_review_decision(temp_dir, decision)

            application = apply_web_candidate_review_decision(temp_dir, DECISION_ID)

            self.assertFalse(application["converted_evidence_objects"])
            self.assertFalse(application["converted_claim_objects"])
            self.assertTrue(application["rejected_candidates"])
            self.assertTrue(application["deferred_candidates"])
            self.assertFalse(any((Path(temp_dir) / "stores/evidence").glob("evidence_web_*.json")))
            self.assertFalse(any((Path(temp_dir) / "stores/claim").glob("claim_web_*.json")))

    def test_process_related_candidate_converts_only_as_normal_claim(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision, _, claim_id = build_accepting_decision(temp_dir, claim_type="source-explicit process-related")
            write_web_candidate_review_decision(temp_dir, decision)

            apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            claim = read_json(temp_dir, f"stores/claim/{claim_id}.json")

            self.assertEqual("Claim", claim["object_type"])
            self.assertEqual("source-explicit process-related", claim["claim_type"])
            self.assertEqual("source_explicit_process_related_information", claim["target_field_or_relation"])
            self.assertIn("process_boundary", claim["risk_flags"])
            self.assertNotIn("selected_process", json.dumps(claim))
            self.assertNotIn("ProcessClaim", json.dumps(claim))

    def test_no_forbidden_downstream_objects_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            before = snapshot_non_allowed_dirs(temp_dir)
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)

            application = apply_web_candidate_review_decision(temp_dir, DECISION_ID)

            self.assertEqual(before, snapshot_non_allowed_dirs(temp_dir))
            self.assertFalse(application["bom_integration_performed"])
            self.assertFalse(application["claim_qualification_performed"])
            self.assertFalse(application["conflict_resolution_performed"])
            self.assertFalse(application["unknown_closure_performed"])

    def test_validation_rejects_bad_application_outputs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)
            application = apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            application["bom_integration_performed"] = True

            self.assertFalse(validate_web_candidate_conversion_outputs(temp_dir, application)["passed"])

    def test_creating_and_applying_decision_creates_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            before = len(list_audit_events(temp_dir))
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)
            apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            events = list_audit_events(temp_dir)
            names = [event["event"] for event in events[before:]]

            self.assertIn("web_candidate_review_decision_created", names)
            self.assertIn("web_evidence_candidate_converted_to_evidence", names)
            self.assertIn("web_claim_candidate_converted_to_claim", names)
            self.assertIn("web_candidate_review_application_created", names)

    def test_application_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)
            apply_web_candidate_review_decision(temp_dir, DECISION_ID)

            report = run_web_candidate_review_application_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(1, report["review_decision_count"])
            self.assertEqual(1, report["review_application_count"])
            self.assertEqual(0, report["bom_integration_performed_count"])
            self.assertEqual(0, report["claim_qualification_performed_count"])
            self.assertTrue((Path(temp_dir) / "views/web_candidate_review_application_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_candidate_review_application_report.md").is_file())

    def test_no_network_call_patterns_are_introduced(self):
        self.assertTrue(check_no_web_runtime_enabled(REPO_ROOT)["passed"])

    def test_existing_web_checks_still_pass_after_review_application(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_review_packet(temp_dir)
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)
            apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            run_web_candidate_review_application_check(temp_dir)

            self.assertTrue(run_web_candidate_review_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])

    def test_core_repo_checks_still_pass_with_review_application(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            create_review_packet(temp_dir)
            decision, _, _ = build_accepting_decision(temp_dir)
            write_web_candidate_review_decision(temp_dir, decision)
            apply_web_candidate_review_decision(temp_dir, DECISION_ID)
            run_web_candidate_review_application_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
