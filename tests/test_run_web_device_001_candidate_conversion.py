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
from scripts.run_web_device_001_candidate_conversion import (
    CACHE_ARTIFACT_ID,
    CLAIM_MATERIAL_ID,
    CLAIM_PACKET_ID,
    CLAIM_PROCESS_ID,
    EVIDENCE_MATERIAL_ID,
    EVIDENCE_PACKET_ID,
    FIXTURE_ID,
    REVIEW_APPLICATION_ID,
    REVIEW_DECISION_ID,
    REVIEW_PACKET_ID,
    SOURCE_ID,
    SOURCE_PACKET_ID,
    run_web_device_001_candidate_conversion,
)
from scripts.validation_runner import run_validators
from scripts.web_cache_provenance import run_web_cache_provenance_check
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_candidate_review_planner import run_web_candidate_review_planning_check
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def store_ids(root, store_name, prefix):
    store_dir = Path(root) / "stores" / store_name
    return sorted(path.stem for path in store_dir.glob(f"{prefix}*.json")) if store_dir.exists() else []


def all_store_and_view_text(root):
    chunks = []
    for relative in ("stores", "views"):
        base = Path(root) / relative
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file():
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks)


class RunWebDevice001CandidateConversionTests(unittest.TestCase):
    def test_runner_creates_candidate_pipeline_objects(self):
        with TemporaryDirectory() as temp_dir:
            report = run_web_device_001_candidate_conversion(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(FIXTURE_ID, report["fixture_id"])
            self.assertTrue((Path(temp_dir) / "stores/lifecycle" / f"{SOURCE_PACKET_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/source" / f"{SOURCE_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "sources/web_cache" / f"{CACHE_ARTIFACT_ID}.txt").is_file())
            self.assertTrue((Path(temp_dir) / "sources/web_cache" / f"{CACHE_ARTIFACT_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/lifecycle" / f"{EVIDENCE_PACKET_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/lifecycle" / f"{CLAIM_PACKET_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{REVIEW_PACKET_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{REVIEW_DECISION_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores/review" / f"{REVIEW_APPLICATION_ID}.json").is_file())

            source = read_json(temp_dir, f"stores/source/{SOURCE_ID}.json")
            self.assertEqual("Source", source["object_type"])
            self.assertEqual("web_source_candidate", source["source_origin"])
            self.assertEqual("cached", source["cache_status"])
            self.assertEqual("qualified_for_evidence_candidate_extraction", source["qualification_status"])

    def test_converted_evidence_objects_are_traceable(self):
        with TemporaryDirectory() as temp_dir:
            report = run_web_device_001_candidate_conversion(temp_dir)

            self.assertEqual(3, report["converted_evidence_count"])
            for evidence_id in report["converted_evidence_objects"]:
                evidence = read_json(temp_dir, f"stores/evidence/{evidence_id}.json")
                self.assertEqual("Evidence", evidence["object_type"])
                self.assertEqual("candidate", evidence["status"])
                self.assertEqual(SOURCE_ID, evidence["source_id"])
                self.assertTrue(evidence["source_location_detail"])
                self.assertTrue(evidence["source_location_detail"]["content_sha256"])
                self.assertIn(evidence["content"], Path(temp_dir, "fixtures", FIXTURE_ID, "saved_webpage.txt").read_text(encoding="utf-8"))
                self.assertEqual(REVIEW_DECISION_ID, evidence["review_decision_id"])
                self.assertIn("candidate", evidence["conversion_source"])

    def test_converted_claim_objects_are_supported_by_converted_evidence(self):
        with TemporaryDirectory() as temp_dir:
            report = run_web_device_001_candidate_conversion(temp_dir)

            self.assertEqual(3, report["converted_claim_count"])
            for claim_id in report["converted_claim_objects"]:
                claim = read_json(temp_dir, f"stores/claim/{claim_id}.json")
                self.assertEqual("Claim", claim["object_type"])
                self.assertNotEqual("qualified", claim["status"])
                self.assertNotEqual("accepted", claim["status"])
                self.assertEqual(REVIEW_DECISION_ID, claim["review_decision_id"])
                self.assertTrue(claim["supporting_evidence"])
                for evidence_id in claim["supporting_evidence"]:
                    self.assertTrue(evidence_id.startswith("evidence_web_"))
                    self.assertNotIn("candidate", evidence_id)
                    self.assertTrue((Path(temp_dir) / "stores/evidence" / f"{evidence_id}.json").is_file())

            material_claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
            self.assertEqual("ABS", material_claim["claim_value"])
            self.assertIn(EVIDENCE_MATERIAL_ID, material_claim["supporting_evidence"])

    def test_process_related_claim_remains_normal_claim(self):
        with TemporaryDirectory() as temp_dir:
            run_web_device_001_candidate_conversion(temp_dir)

            claim = read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json")
            text = json.dumps(claim)

            self.assertEqual("Claim", claim["object_type"])
            self.assertEqual("candidate", claim["status"])
            self.assertEqual("source-explicit process-related", claim["claim_type"])
            self.assertEqual("source_explicit_process_related_information", claim["target_field_or_relation"])
            self.assertIn("process_boundary", claim["risk_flags"])
            self.assertNotIn("selected_process", text)
            self.assertNotIn("manufacturing_feasibility", text)
            self.assertNotIn("ProcessClaim", text)

    def test_no_bom_conflict_unknown_gap_or_extracted_artifact_is_created_for_web_fixture(self):
        with TemporaryDirectory() as temp_dir:
            report = run_web_device_001_candidate_conversion(temp_dir)

            self.assertEqual(0, report["web_bom_object_count"])
            self.assertFalse(store_ids(temp_dir, "bom", "item_web_device_001"))
            self.assertFalse(store_ids(temp_dir, "conflict", "conflict_web_device_001"))
            self.assertFalse(store_ids(temp_dir, "unknown_gap", "unknown_web_device_001"))
            self.assertFalse(store_ids(temp_dir, "unknown_gap", "gap_web_device_001"))
            extracted_dir = Path(temp_dir) / "extracted"
            self.assertFalse([path for path in extracted_dir.glob("*web_device_001*")])
            application = read_json(temp_dir, f"stores/review/{REVIEW_APPLICATION_ID}.json")
            self.assertFalse(application["bom_integration_performed"])
            self.assertFalse(application["claim_qualification_performed"])
            self.assertFalse(application["conflict_resolution_performed"])
            self.assertFalse(application["unknown_closure_performed"])

    def test_fixture_report_and_audit_event_are_created(self):
        with TemporaryDirectory() as temp_dir:
            before = len(list_audit_events(temp_dir))
            report = run_web_device_001_candidate_conversion(temp_dir)
            events = list_audit_events(temp_dir)

            self.assertTrue((Path(temp_dir) / "views/web_device_001_candidate_conversion_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_device_001_candidate_conversion_report.md").is_file())
            self.assertGreater(report["converted_evidence_count"], 0)
            self.assertGreater(report["converted_claim_count"], 0)
            self.assertEqual(0, report["qualified_claim_count"])
            self.assertEqual(0, report["web_bom_object_count"])
            self.assertFalse(report["bom_integration_performed"])
            self.assertFalse(report["claim_qualification_performed"])
            self.assertTrue(report["process_boundary_preserved"])
            self.assertGreater(len(events), before)
            self.assertTrue(any(event["event"] == "web_device_001_candidate_conversion_run" for event in events))

    def test_boundary_text_is_absent_from_scanned_outputs(self):
        with TemporaryDirectory() as temp_dir:
            run_web_device_001_candidate_conversion(temp_dir)
            text = all_store_and_view_text(temp_dir)

            self.assertNotIn("selected_process", text)
            self.assertNotIn("manufacturing_feasibility", text)
            self.assertNotIn("reliability_score", text)
            self.assertFalse(store_ids(temp_dir, "bom", "item_web"))

    def test_runner_is_idempotent_for_core_fixture_objects(self):
        with TemporaryDirectory() as temp_dir:
            first = run_web_device_001_candidate_conversion(temp_dir)
            second = run_web_device_001_candidate_conversion(temp_dir)

            self.assertTrue(first["passed"])
            self.assertTrue(second["passed"])
            self.assertEqual([SOURCE_PACKET_ID], store_ids(temp_dir, "lifecycle", SOURCE_PACKET_ID))
            self.assertEqual([SOURCE_ID], store_ids(temp_dir, "source", SOURCE_ID))
            self.assertEqual(1, len(store_ids(temp_dir, "review", REVIEW_DECISION_ID)))
            self.assertEqual(1, len(store_ids(temp_dir, "review", REVIEW_APPLICATION_ID)))

    def test_web_pipeline_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            run_web_device_001_candidate_conversion(temp_dir)

            self.assertTrue(run_web_candidate_review_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_bom_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_candidate_review_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])

    def test_core_compatibility_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            run_web_device_001_candidate_conversion(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])
            self.assertTrue(check_no_web_runtime_enabled(REPO_ROOT)["passed"])


if __name__ == "__main__":
    unittest.main()
