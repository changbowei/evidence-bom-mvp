import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.search_source_cache_cli import build_mock_cache_plan, execute_confirmed_mock_cache
from scripts.search_source_qualification_cli import (
    SearchSourceQualificationCLIError,
    apply_confirmed_exclusion,
    apply_confirmed_qualification,
    build_qualification_plan,
    collect_qualification_status,
    validate_qualification_plan,
    verify_qualification_boundary,
)
from scripts.search_source_registration_cli import build_source_registration_plan, register_selected_candidate


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_source_candidate_packet_mock_search_001"
CANDIDATE_ID = f"{PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_search_registration_qualification_test_001"
ARTIFACT_ID = "web_cache_artifact_source_web_search_registration_qualification_test_001_000001"
INPUT_FILE = "fixtures/web_device_001_candidate_conversion/saved_webpage.txt"


def prepare_cached_root(root):
    root = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root / "stores" / store).mkdir(parents=True, exist_ok=True)
    for directory in ("sources/web_cache", "extracted", "views", "policies", "fixtures/web_device_001_candidate_conversion"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies/forbidden_terms.md", root / "policies/forbidden_terms.md")
    shutil.copy2(REPO_ROOT / f"stores/lifecycle/{PACKET_ID}.json", root / f"stores/lifecycle/{PACKET_ID}.json")
    shutil.copy2(REPO_ROOT / INPUT_FILE, root / INPUT_FILE)
    registration = build_source_registration_plan(root, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
    assert register_selected_candidate(root, registration, confirm_registration=True)["passed"]
    cache_plan = build_mock_cache_plan(root, SOURCE_ID, INPUT_FILE, ARTIFACT_ID)
    assert execute_confirmed_mock_cache(root, cache_plan, confirm_cache=True)["passed"]


def snapshot(root, relative):
    path = Path(root) / relative
    return {item.relative_to(path).as_posix(): item.read_text(encoding="utf-8") for item in sorted(path.rglob("*")) if item.is_file()} if path.exists() else {}


class SearchSourceQualificationCLITests(unittest.TestCase):
    def test_status_and_plan_are_structured_and_read_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            before_source = snapshot(temp_dir, "stores/source")
            before_audit = snapshot(temp_dir, "stores/audit")
            status = collect_qualification_status(temp_dir, SOURCE_ID)
            plan = build_qualification_plan(temp_dir, SOURCE_ID, "source_qualification_test_001", "Cached content and provenance match the target device.")
            self.assertTrue(status["passed"])
            self.assertEqual("pending", status["qualification_status"])
            self.assertFalse(plan["qualification_confirmed"])
            self.assertFalse(plan["source_update_performed"])
            self.assertEqual(before_source, snapshot(temp_dir, "stores/source"))
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_plan_requires_explicit_source_decision_and_rationale(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            cases = (("", "decision", "reason"), (SOURCE_ID, "", "reason"), (SOURCE_ID, "decision", ""))
            for case in cases:
                with self.assertRaises(SearchSourceQualificationCLIError):
                    build_qualification_plan(temp_dir, *case)

    def test_unconfirmed_qualification_is_blocked_without_mutation_or_audit(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            plan = build_qualification_plan(temp_dir, SOURCE_ID, "source_qualification_test_001", "Cached content and provenance match.")
            before_source = snapshot(temp_dir, "stores/source")
            before_audit = snapshot(temp_dir, "stores/audit")
            result = apply_confirmed_qualification(temp_dir, plan)
            self.assertEqual("blocked", result["status"])
            self.assertEqual(before_source, snapshot(temp_dir, "stores/source"))
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_qualification_fails_without_cache_or_provenance(self):
        for field, value in (("cache_status", "not_cached"), ("provenance_status", "not_captured")):
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_cached_root(temp_dir)
                path = Path(temp_dir) / f"stores/source/{SOURCE_ID}.json"
                source = json.loads(path.read_text(encoding="utf-8")); source[field] = value
                path.write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
                with self.assertRaises(SearchSourceQualificationCLIError):
                    build_qualification_plan(temp_dir, SOURCE_ID, "source_qualification_test_001", "A valid rationale.")

    def test_confirmed_qualification_succeeds_without_downstream_creation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            plan = build_qualification_plan(temp_dir, SOURCE_ID, "source_qualification_test_001", "Cached content and provenance match the target device.")
            result = apply_confirmed_qualification(temp_dir, plan, confirm_qualification=True)
            source = json.loads((Path(temp_dir) / f"stores/source/{SOURCE_ID}.json").read_text(encoding="utf-8"))
            self.assertTrue(result["passed"])
            self.assertEqual("qualified_for_evidence_candidate_extraction", source["qualification_status"])
            self.assertTrue(source["evidence_candidate_eligible"])
            self.assertEqual("not_extracted", source["extraction_status"])
            self.assertTrue(verify_qualification_boundary(temp_dir, SOURCE_ID)["passed"])
            self.assertEqual(0, result["evidence_candidate_created_count"])
            self.assertEqual(0, result["evidence_created_count"])
            self.assertEqual(0, result["claim_created_count"])
            self.assertEqual(0, result["bom_created_count"])
            self.assertTrue((Path(temp_dir) / "views/search_source_qualification_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_source_qualification_report.md").is_file())
            self.assertTrue(any(event["event"] == "web_source_qualified_for_evidence_candidates" for event in list_audit_events(temp_dir)))

    def test_confirmed_exclusion_sets_excluded_and_not_eligible(self):
        with TemporaryDirectory() as temp_dir:
            prepare_cached_root(temp_dir)
            plan = build_qualification_plan(temp_dir, SOURCE_ID, "source_exclusion_test_001", "Cached content is off-target.", decision="exclude")
            result = apply_confirmed_exclusion(temp_dir, plan, confirm_exclusion=True)
            source = json.loads((Path(temp_dir) / f"stores/source/{SOURCE_ID}.json").read_text(encoding="utf-8"))
            self.assertTrue(result["passed"])
            self.assertEqual("excluded", source["qualification_status"])
            self.assertFalse(source["evidence_candidate_eligible"])
            self.assertFalse(source["evidence_eligible"])

    def test_validation_rejects_policy_boundary_fields(self):
        for field, value in (("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1)):
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_cached_root(temp_dir)
                plan = build_qualification_plan(temp_dir, SOURCE_ID, "source_qualification_test_001", "A valid rationale.")
                plan[field] = value
                self.assertFalse(validate_qualification_plan(temp_dir, plan)["passed"])


if __name__ == "__main__":
    unittest.main()
