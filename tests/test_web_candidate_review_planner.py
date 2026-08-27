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
from scripts.web_candidate_review_planner import (
    build_web_candidate_review_packet,
    list_web_candidate_review_packets,
    pair_claim_candidates_with_evidence_candidates,
    run_web_candidate_review_planning_check,
    validate_web_candidate_review_packet,
    write_web_candidate_review_packet,
)
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check
from tests.test_web_claim_candidate_generator import (
    CLAIM_PACKET_ID,
    EVIDENCE_PACKET_ID,
    REPO_ROOT,
    create_claim_packet,
    prepare_minimal_root,
    prepare_release_root,
    read_json,
    write_json,
)


REVIEW_PACKET_ID = "web_candidate_review_packet_000001"


def snapshot_downstream_dirs(root):
    snapshot = {}
    for relative in ("extracted", "stores/evidence", "stores/claim", "stores/bom", "stores/conflict", "stores/unknown_gap"):
        path = Path(root) / relative
        snapshot[relative] = sorted(item.name for item in path.glob("*")) if path.exists() else []
    return snapshot


class WebCandidateReviewPlannerTests(unittest.TestCase):
    def test_builds_review_packet_from_valid_candidate_packets(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)

            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)

            self.assertEqual("Review Packet", packet["object_type"])
            self.assertEqual("web_candidate_conversion_review", packet["review_type"])
            self.assertEqual("pending_review", packet["status"])
            self.assertTrue(packet["reviewer_decision_required"])
            self.assertFalse(packet["conversion_allowed"])
            self.assertTrue(packet["conversion_blocked_until_review"])
            self.assertFalse(packet["bom_integration_allowed"])
            self.assertIn(EVIDENCE_PACKET_ID, packet["evidence_candidate_packet_ids"])
            self.assertIn(CLAIM_PACKET_ID, packet["claim_candidate_packet_ids"])
            self.assertTrue(packet["evidence_candidates"])
            self.assertTrue(packet["claim_candidates"])
            self.assertTrue(packet["candidate_pairings"])
            self.assertTrue(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

    def test_review_packet_write_and_listing(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)

            written = write_web_candidate_review_packet(temp_dir, packet)
            listed = list_web_candidate_review_packets(temp_dir)

            self.assertEqual("Review Packet", written["object_type"])
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{REVIEW_PACKET_ID}.json").is_file())
            self.assertEqual(REVIEW_PACKET_ID, listed[0]["object_id"])

    def test_claim_candidates_are_paired_with_referenced_evidence_candidates(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            evidence_packet = read_json(temp_dir, f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json")
            claim_packet = read_json(temp_dir, f"stores/lifecycle/{CLAIM_PACKET_ID}.json")

            pairings = pair_claim_candidates_with_evidence_candidates(temp_dir, [claim_packet], [evidence_packet])

            self.assertTrue(pairings)
            self.assertTrue(all(pairing["paired"] for pairing in pairings))
            self.assertIn("The housing material is ABS.", [pairing["excerpt_text"] for pairing in pairings])
            self.assertTrue(all(pairing["source_location"] for pairing in pairings))
            self.assertTrue(any(pairing["proposed_claim_statement"] for pairing in pairings))

    def test_conversion_plan_blocks_conversion_and_bom_integration(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            plan = packet["conversion_plan"]

            self.assertTrue(plan["no_conversion_performed"])
            self.assertTrue(plan["no_bom_integration_performed"])
            self.assertTrue(plan["evidence_object_creation_deferred"])
            self.assertTrue(plan["claim_object_creation_deferred"])
            self.assertFalse(packet["conversion_allowed"])
            self.assertFalse(packet["bom_integration_allowed"])

    def test_review_packet_does_not_create_downstream_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            before = snapshot_downstream_dirs(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            write_web_candidate_review_packet(temp_dir, packet)

            self.assertEqual(before, snapshot_downstream_dirs(temp_dir))

    def test_validation_rejects_unsafe_review_packet_states(self):
        cases = [
            ("status", "accepted"),
            ("conversion_allowed", True),
            ("bom_integration_allowed", True),
            ("source_of_truth", True),
            ("selected_process", "not allowed"),
            ("recommended_process", "not allowed"),
            ("manufacturing_feasibility", "not allowed"),
            ("reliability_score", "not allowed"),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_minimal_root(temp_dir)
                    create_claim_packet(temp_dir)
                    packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
                    packet[field] = value

                    self.assertFalse(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

    def test_validation_rejects_conversion_performed_claim(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            packet["conversion_plan"]["conversion_performed"] = True

            self.assertFalse(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

    def test_validation_rejects_missing_pairing_and_supporting_evidence_shortcut(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            packet["candidate_pairings"][0]["evidence_candidate_id"] = "missing_candidate"
            self.assertFalse(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            packet["claim_candidates"][0]["supporting_evidence"] = ["evidence_001"]
            self.assertFalse(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

    def test_process_related_candidate_adds_boundary_review(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)

            self.assertIn("process_boundary", packet["risk_flags"])
            self.assertIn("mark_process_boundary_risk", packet["proposed_review_actions"])
            self.assertIn("no process selection", json.dumps(packet["conversion_plan"]))
            self.assertIn("normal Claim only", json.dumps(packet["conversion_plan"]))
            self.assertTrue(validate_web_candidate_review_packet(temp_dir, packet)["passed"])

    def test_creating_review_packet_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            before = len(list_audit_events(temp_dir))
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            write_web_candidate_review_packet(temp_dir, packet)
            events = list_audit_events(temp_dir)

            self.assertEqual(before + 1, len(events))
            self.assertEqual("web_candidate_review_packet_created", events[-1]["event"])

    def test_review_planning_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            write_web_candidate_review_packet(temp_dir, packet)

            report = run_web_candidate_review_planning_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(1, report["review_packet_count"])
            self.assertEqual(0, report["conversion_allowed_count"])
            self.assertEqual(0, report["bom_integration_allowed_count"])
            self.assertTrue((Path(temp_dir) / "views/web_candidate_review_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_candidate_review_report.md").is_file())

    def test_no_network_call_patterns_are_introduced(self):
        self.assertTrue(check_no_web_runtime_enabled(REPO_ROOT)["passed"])

    def test_existing_web_checks_still_pass_on_valid_review_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            write_web_candidate_review_packet(temp_dir, packet)

            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])

    def test_core_repo_checks_still_pass_with_review_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            create_claim_packet(temp_dir)
            packet = build_web_candidate_review_packet(temp_dir, review_packet_id=REVIEW_PACKET_ID)
            write_web_candidate_review_packet(temp_dir, packet)
            run_web_candidate_review_planning_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
