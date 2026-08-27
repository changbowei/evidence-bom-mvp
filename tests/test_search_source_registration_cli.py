import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import get_live_search_adapter_config, run_live_search_adapter_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_source_registration_cli import (
    SearchSourceRegistrationCLIError,
    build_source_registration_plan,
    check_no_downstream_objects,
    collect_registration_status,
    list_selectable_candidates,
    register_selected_candidate,
    validate_source_registration_plan,
    verify_registered_source_boundary,
)
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import get_fetch_adapter_config
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_source_candidate_packet_mock_search_001"
CANDIDATE_ID = f"{PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_search_registration_test_001"


def prepare_root(root):
    root_path = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root_path / "stores" / store).mkdir(parents=True, exist_ok=True)
    for directory in ("sources", "sources/web_cache", "extracted", "views", "policies"):
        (root_path / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies/forbidden_terms.md", root_path / "policies/forbidden_terms.md")
    shutil.copy2(
        REPO_ROOT / f"stores/lifecycle/{PACKET_ID}.json",
        root_path / f"stores/lifecycle/{PACKET_ID}.json",
    )


def snapshot(root, relative):
    path = Path(root) / relative
    if not path.exists():
        return {}
    return {item.relative_to(path).as_posix(): item.read_text(encoding="utf-8") for item in sorted(path.rglob("*")) if item.is_file()}


class SearchSourceRegistrationCLITests(unittest.TestCase):
    def test_status_and_candidate_listing_are_structured_read_only_and_rank_is_not_authority(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            before = snapshot(temp_dir, "stores")
            status = collect_registration_status(temp_dir, PACKET_ID)
            candidates = list_selectable_candidates(temp_dir, PACKET_ID)

            self.assertTrue(status["passed"])
            self.assertEqual(2, status["candidate_count"])
            self.assertEqual(2, len(candidates))
            self.assertTrue(all(item["rank_is_not_authority"] for item in candidates))
            self.assertTrue(all(item["selectable"] for item in candidates))
            self.assertEqual(before, snapshot(temp_dir, "stores"))

    def test_plan_requires_explicit_candidate_and_does_not_mutate_or_audit(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            before_sources = snapshot(temp_dir, "stores/source")
            before_audit = snapshot(temp_dir, "stores/audit")
            with self.assertRaises(SearchSourceRegistrationCLIError):
                build_source_registration_plan(temp_dir, PACKET_ID, "", SOURCE_ID)

            plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)

            self.assertTrue(plan["operator_selection_required"])
            self.assertTrue(plan["rank_is_not_authority"])
            self.assertFalse(plan["registration_confirmed"])
            self.assertFalse(plan["fetch_performed"])
            self.assertEqual(before_sources, snapshot(temp_dir, "stores/source"))
            self.assertEqual(before_audit, snapshot(temp_dir, "stores/audit"))

    def test_registration_without_confirmation_is_blocked_without_writes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
            before = snapshot(temp_dir, "stores")
            before_sources = snapshot(temp_dir, "sources")

            result = register_selected_candidate(temp_dir, plan)

            self.assertEqual("blocked", result["status"])
            self.assertFalse(result["passed"])
            self.assertFalse(result["source_created"])
            self.assertEqual(before, snapshot(temp_dir, "stores"))
            self.assertEqual(before_sources, snapshot(temp_dir, "sources"))

    def test_confirmed_registration_creates_only_pending_source_and_stub(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)

            result = register_selected_candidate(temp_dir, plan, confirm_registration=True)
            source = json.loads((Path(temp_dir) / f"stores/source/{SOURCE_ID}.json").read_text(encoding="utf-8"))
            boundary = verify_registered_source_boundary(temp_dir, SOURCE_ID)
            downstream = check_no_downstream_objects(temp_dir, SOURCE_ID)

            self.assertTrue(result["passed"])
            self.assertTrue(result["source_created"])
            self.assertEqual("Source", source["object_type"])
            self.assertEqual("webpage", source["source_type"])
            self.assertEqual("web_source_candidate", source["source_origin"])
            self.assertEqual(PACKET_ID, source["candidate_packet_id"])
            self.assertEqual(CANDIDATE_ID, source["candidate_id"])
            self.assertEqual("not_cached", source["cache_status"])
            self.assertEqual("pending", source["qualification_status"])
            self.assertEqual("not_extracted", source["extraction_status"])
            self.assertFalse(source["evidence_eligible"])
            self.assertIsNot(source.get("source_of_truth"), True)
            self.assertTrue(boundary["passed"])
            self.assertTrue(downstream["passed"])
            self.assertTrue((Path(temp_dir) / f"sources/{SOURCE_ID}.txt").is_file())
            self.assertFalse(any((Path(temp_dir) / "sources/web_cache").glob("*")))
            self.assertFalse(any((Path(temp_dir) / "extracted").glob("*")))
            for store in ("evidence", "claim", "bom", "conflict", "unknown_gap", "review"):
                self.assertEqual([], list((Path(temp_dir) / "stores" / store).glob("*.json")))

    def test_url_and_snippet_remain_metadata_not_evidence(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
            register_selected_candidate(temp_dir, plan, confirm_registration=True)
            source = json.loads((Path(temp_dir) / f"stores/source/{SOURCE_ID}.json").read_text(encoding="utf-8"))

            self.assertEqual(plan["result_url"], source["source_url"])
            self.assertEqual(plan["result_snippet"], source["discovery_snippet"])
            self.assertNotIn("evidence_text", source)
            self.assertNotIn("supporting_evidence", source)
            self.assertFalse(any((Path(temp_dir) / "stores/evidence").glob("*.json")))

    def test_plan_validation_rejects_policy_boundary_fields(self):
        cases = (("selected_process", "blocked"), ("manufacturing_feasibility", "blocked"), ("reliability_score", 1))
        for field, value in cases:
            with self.subTest(field=field), TemporaryDirectory() as temp_dir:
                prepare_root(temp_dir)
                plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
                plan[field] = value
                self.assertFalse(validate_source_registration_plan(temp_dir, plan)["passed"])

    def test_success_writes_reports_and_registration_audits(self):
        with TemporaryDirectory() as temp_dir:
            prepare_root(temp_dir)
            plan = build_source_registration_plan(temp_dir, PACKET_ID, CANDIDATE_ID, SOURCE_ID)
            result = register_selected_candidate(temp_dir, plan, confirm_registration=True)
            events = list_audit_events(temp_dir)

            self.assertTrue(result["passed"])
            self.assertTrue((Path(temp_dir) / "views/search_source_registration_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/search_source_registration_report.md").is_file())
            self.assertTrue(any(item.get("event") == "web_source_registered_from_candidate" for item in events))
            self.assertTrue(any(item.get("event") == "search_source_registration_demo_run" for item in events))

    def test_disabled_adapters_and_existing_baselines_still_pass(self):
        self.assertFalse(get_live_search_adapter_config(REPO_ROOT)["live_search_enabled"])
        self.assertFalse(get_fetch_adapter_config(REPO_ROOT)["live_fetch_enabled"])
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
