import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import get_live_search_adapter_config, run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_evidence_candidate_cli import (
    SearchEvidenceCandidateCLIError,
    build_evidence_candidate_extraction_plan,
    collect_evidence_candidate_status,
    execute_confirmed_evidence_candidate_extraction,
    validate_evidence_candidate_extraction_plan,
    verify_evidence_candidate_packet_boundary,
)
from scripts.search_source_qualification_cli import apply_confirmed_exclusion, apply_confirmed_qualification, build_qualification_plan
from tests.test_search_source_qualification_cli import SOURCE_ID, prepare_cached_root, snapshot
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import get_fetch_adapter_config, run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_evidence_candidate_packet_search_test_001"


def prepare_qualified_root(root):
    prepare_cached_root(root)
    plan = build_qualification_plan(root, SOURCE_ID, "source_qualification_extraction_test_001", "Cached content and provenance match the target device.")
    assert apply_confirmed_qualification(root, plan, confirm_qualification=True)["passed"]


class SearchEvidenceCandidateCLITests(unittest.TestCase):
    def test_status_and_plan_are_structured_and_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            before = snapshot(temp_dir, "stores")
            status = collect_evidence_candidate_status(temp_dir, SOURCE_ID)
            plan = build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing", "material"])
            self.assertTrue(status["passed"])
            self.assertTrue(status["evidence_candidate_eligible"])
            self.assertFalse(plan["extraction_confirmed"])
            self.assertTrue(plan["verbatim_excerpt_required"])
            self.assertEqual(before, snapshot(temp_dir, "stores"))

    def test_plan_requires_source_packet_and_terms(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            for args in (("", PACKET_ID, ["housing"]), (SOURCE_ID, "", ["housing"]), (SOURCE_ID, PACKET_ID, [])):
                with self.assertRaises(SearchEvidenceCandidateCLIError):
                    build_evidence_candidate_extraction_plan(temp_dir, *args)

    def test_unconfirmed_extraction_is_blocked_without_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            plan = build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])
            before_audit = snapshot(temp_dir, "stores/audit")
            result = execute_confirmed_evidence_candidate_extraction(temp_dir, plan)
            self.assertEqual("blocked", result["status"])
            self.assertFalse((Path(temp_dir) / f"stores/lifecycle/{PACKET_ID}.json").exists())
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_extraction_rejects_pending_excluded_and_missing_cache(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            with self.assertRaises(SearchEvidenceCandidateCLIError):
                build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            exclusion = build_qualification_plan(temp_dir, SOURCE_ID, "source_exclusion_test_001", "Off target.", decision="exclude")
            apply_confirmed_exclusion(temp_dir, exclusion, confirm_exclusion=True)
            with self.assertRaises(SearchEvidenceCandidateCLIError):
                build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            source_path = Path(temp_dir) / f"stores/source/{SOURCE_ID}.json"
            source = json.loads(source_path.read_text(encoding="utf-8")); source["latest_cache_artifact"] = "missing_artifact"
            source_path.write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(SearchEvidenceCandidateCLIError):
                build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])

    def test_confirmed_extraction_creates_verbatim_candidate_only_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            plan = build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing", "material"])
            result = execute_confirmed_evidence_candidate_extraction(temp_dir, plan, confirm_extraction=True)
            packet = json.loads((Path(temp_dir) / f"stores/lifecycle/{PACKET_ID}.json").read_text(encoding="utf-8"))
            content = (Path(temp_dir) / plan["content_path"]).read_text(encoding="utf-8")
            self.assertTrue(result["passed"])
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_evidence_candidate", packet["candidate_type"])
            self.assertEqual("deterministic_local_extractor", packet["provider"])
            self.assertEqual(3, len(packet["candidates"]))
            for candidate in packet["candidates"]:
                self.assertEqual("Evidence Candidate", candidate["candidate_object_type"])
                self.assertEqual("candidate", candidate["candidate_status"])
                self.assertIn(candidate["excerpt_text"], content.splitlines())
                self.assertTrue(candidate["source_location"])
                self.assertEqual(hashlib.sha256(content.encode("utf-8")).hexdigest(), candidate["content_sha256"])
                self.assertTrue(candidate["evidence_required_validation"])
                self.assertTrue(candidate["review_required"])
                self.assertTrue(candidate["conversion_required"])
            self.assertTrue(verify_evidence_candidate_packet_boundary(temp_dir, PACKET_ID)["passed"])
            self.assertTrue((Path(temp_dir) / "views/search_evidence_candidate_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_evidence_candidate_report.md").is_file())

    def test_extraction_creates_no_formal_downstream_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_qualified_root(temp_dir)
            plan = build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])
            result = execute_confirmed_evidence_candidate_extraction(temp_dir, plan, confirm_extraction=True)
            self.assertEqual(0, result["formal_evidence_created_count"])
            self.assertEqual(0, result["claim_candidate_created_count"])
            self.assertEqual(0, result["claim_created_count"])
            self.assertEqual(0, result["bom_created_count"])
            for store in ("evidence", "claim", "bom", "conflict", "unknown_gap", "review"):
                self.assertFalse(any((Path(temp_dir) / "stores" / store).glob("*.json")))
            self.assertFalse(any((Path(temp_dir) / "extracted").glob("*")))

    def test_plan_validation_rejects_policy_boundary_fields(self):
        cases = (("source_of_truth", True), ("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1))
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_qualified_root(temp_dir)
                plan = build_evidence_candidate_extraction_plan(temp_dir, SOURCE_ID, PACKET_ID, ["housing"])
                plan[field] = value
                self.assertFalse(validate_evidence_candidate_extraction_plan(temp_dir, plan)["passed"])

    def test_disabled_adapters_and_existing_baselines_still_pass(self):
        self.assertFalse(get_fetch_adapter_config(REPO_ROOT)["live_fetch_enabled"])
        self.assertFalse(get_live_search_adapter_config(REPO_ROOT)["live_search_enabled"])
        self.assertTrue(run_web_fetch_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_live_search_adapter_check(REPO_ROOT)["passed"])
        self.assertTrue(run_web_search_mock_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_search_demo_closure(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_web_v0_2_release_check(REPO_ROOT, include_baseline=False)["passed"])
        self.assertTrue(run_fast_checks(REPO_ROOT)["passed"])
        self.assertTrue(run_web_checks(REPO_ROOT)["passed"])
        self.assertTrue(run_acceptance_checks(REPO_ROOT)["passed"])
        self.assertTrue(scan_forbidden_patterns(REPO_ROOT)["passed"])
        self.assertTrue(run_validators(REPO_ROOT)["passed"])
        self.assertTrue(replay_audit(REPO_ROOT)["passed"])


if __name__ == "__main__":
    unittest.main()
