import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.ai_candidate_generator import (
    AiCandidateGeneratorError,
    list_candidate_packets,
    propose_claim_candidates,
    propose_evidence_candidates,
    validate_candidate_packet,
    write_candidate_packet,
)
from scripts.audit_recorder import list_audit_events
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.object_store import create_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import EVIDENCE_ID, run_test_device_001
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def store_listing(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return []
    return sorted(path.name for path in store_dir.glob("*.json"))


def prepare_fixture(root):
    report = run_test_device_001(root)
    return report["artifact_id"]


def packet_template(packet_id, candidate_type, candidates):
    return {
        "object_type": "Candidate Lifecycle",
        "object_id": packet_id,
        "status": "candidate_generated",
        "lifecycle_target": "candidate_generation",
        "current_state": "candidate_generated",
        "previous_state": "not_generated",
        "resulting_state": "candidate_packet_available",
        "transition_reason": "Mock provider generated candidates.",
        "candidate_type": candidate_type,
        "candidates": candidates,
        "provider": "mock",
        "validation_status": "validated_candidate_packet",
        "audit_event": f"audit_{packet_id}",
    }


class AiCandidateGeneratorTests(unittest.TestCase):
    def test_mock_provider_creates_evidence_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)

            candidates = propose_evidence_candidates(temp_dir, artifact_id)
            packet = write_candidate_packet(temp_dir, "candidate_packet_evidence_001", candidates)

            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("evidence_candidate", packet["candidate_type"])
            self.assertTrue((Path(temp_dir) / "stores" / "lifecycle" / "candidate_packet_evidence_001.json").is_file())
            self.assertIn("candidate_packet_evidence_001", list_candidate_packets(temp_dir))

    def test_mock_provider_creates_claim_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fixture(temp_dir)

            candidates = propose_claim_candidates(temp_dir, EVIDENCE_ID)
            packet = write_candidate_packet(temp_dir, "candidate_packet_claim_001", candidates)

            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("claim_candidate", packet["candidate_type"])
            self.assertEqual([EVIDENCE_ID], packet["candidates"][0]["proposed_supporting_evidence"])

    def test_evidence_candidates_do_not_use_evidence_object_type(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)

            candidates = propose_evidence_candidates(temp_dir, artifact_id)

            self.assertNotIn("object_type", candidates[0])
            self.assertNotEqual("Evidence", candidates[0].get("object_type"))

    def test_claim_candidates_do_not_use_claim_object_type(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fixture(temp_dir)

            candidates = propose_claim_candidates(temp_dir, EVIDENCE_ID)

            self.assertNotIn("object_type", candidates[0])
            self.assertNotEqual("Claim", candidates[0].get("object_type"))

    def test_candidate_generator_does_not_write_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            before = {
                "evidence": store_listing(temp_dir, "evidence"),
                "claim": store_listing(temp_dir, "claim"),
                "bom": store_listing(temp_dir, "bom"),
            }

            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )

            after = {
                "evidence": store_listing(temp_dir, "evidence"),
                "claim": store_listing(temp_dir, "claim"),
                "bom": store_listing(temp_dir, "bom"),
            }
            self.assertEqual(before, after)

    def test_candidate_generator_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            before_count = len(list_audit_events(temp_dir))

            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )

            self.assertEqual(before_count + 1, len(list_audit_events(temp_dir)))

    def test_selected_process_candidate_fails(self):
        with TemporaryDirectory() as temp_dir:
            candidate_type = "selected_process"
            packet = packet_template("candidate_packet_bad_001", candidate_type, [{"candidate_kind": candidate_type}])

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_manufacturing_feasibility_candidate_fails(self):
        with TemporaryDirectory() as temp_dir:
            candidate_type = "manufacturing_feasibility"
            packet = packet_template("candidate_packet_bad_001", candidate_type, [{"candidate_kind": candidate_type}])

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_reliability_score_inside_candidate_packet_fails(self):
        with TemporaryDirectory() as temp_dir:
            packet = packet_template(
                "candidate_packet_bad_001",
                "evidence_candidate",
                [
                    {
                        "candidate_kind": "evidence_candidate",
                        "source_artifact_reference": "artifact_001",
                        "proposed_source_location": "line 1",
                        "proposed_content": "content",
                        "modality": "text",
                        "directness": "candidate_direct",
                        "quality": "candidate_clear",
                        "applicability_context": "unknown",
                        "candidate_status": "proposed",
                        "reliability_score": 0.5,
                    }
                ],
            )

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_final_bom_candidate_type_fails(self):
        with TemporaryDirectory() as temp_dir:
            packet = packet_template("candidate_packet_bad_001", "final_bom", [{"candidate_kind": "final_bom"}])

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_bom_item_final_candidate_type_fails(self):
        with TemporaryDirectory() as temp_dir:
            packet = packet_template("candidate_packet_bad_001", "bom_item_final", [{"candidate_kind": "bom_item_final"}])

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_source_explicit_process_related_candidate_requires_source_text(self):
        with TemporaryDirectory() as temp_dir:
            create_object(
                temp_dir,
                "evidence",
                "evidence_process_001",
                {
                    "object_type": "Evidence",
                    "object_id": "evidence_process_001",
                    "status": "candidate",
                    "content": "The source-explicit process-related statement is present.",
                },
            )
            candidates = propose_claim_candidates(temp_dir, "evidence_process_001")

            packet = write_candidate_packet(temp_dir, "candidate_packet_claim_001", candidates)

            self.assertEqual("source-explicit process-related", packet["candidates"][0]["proposed_claim_type"])

    def test_source_explicit_process_related_candidate_fails_without_source_text(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fixture(temp_dir)
            candidate = {
                "candidate_kind": "claim_candidate",
                "proposed_claim_statement": "A normal statement.",
                "proposed_claim_type": "source-explicit process-related",
                "proposed_target_object": "target_device",
                "proposed_target_field_or_relation": "source-explicit process-related",
                "proposed_claim_value": "A normal statement.",
                "proposed_supporting_evidence": [EVIDENCE_ID],
                "proposed_applicability": "unknown",
                "candidate_status": "proposed",
            }
            packet = packet_template("candidate_packet_claim_001", "claim_candidate", [candidate])

            with self.assertRaises(AiCandidateGeneratorError):
                validate_candidate_packet(temp_dir, packet)

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )

            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_mvp_closure_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )

            report = run_mvp_closure_check(temp_dir)

            self.assertTrue(report["passed"])

    def test_candidate_packet_file_contains_no_evidence_claim_or_bom_shortcut(self):
        with TemporaryDirectory() as temp_dir:
            artifact_id = prepare_fixture(temp_dir)
            write_candidate_packet(
                temp_dir,
                "candidate_packet_evidence_001",
                propose_evidence_candidates(temp_dir, artifact_id),
            )
            packet = read_json(temp_dir, "stores/lifecycle/candidate_packet_evidence_001.json")

            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("evidence_candidate", packet["candidate_type"])
            self.assertFalse((Path(temp_dir) / "stores" / "bom" / "candidate_packet_evidence_001.json").exists())


if __name__ == "__main__":
    unittest.main()
