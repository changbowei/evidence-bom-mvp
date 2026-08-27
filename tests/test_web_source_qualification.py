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
from scripts.web_cache_provenance import cache_web_source, run_web_cache_provenance_check
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    run_web_source_candidate_intake_check,
    write_web_source_candidate_packet,
)
from scripts.web_source_qualification import (
    can_web_source_produce_evidence_candidates,
    exclude_web_source_from_evidence_candidates,
    list_web_source_qualification_states,
    qualify_web_source_for_evidence_candidates,
    run_web_source_qualification_check,
    validate_web_source_qualification_eligibility,
    validate_web_source_qualification_state,
)
from scripts.web_source_registry_adapter import (
    register_web_source_from_candidate,
    run_web_source_registry_adapter_check,
)
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_source_candidate_packet_manual_001"
CANDIDATE_ID = f"{PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_manual_001"
ARTIFACT_ID = "web_cache_artifact_source_web_manual_001_000001"
QUAL_DECISION_ID = "web_source_qualification_decision_001"
EXCLUDE_DECISION_ID = "web_source_qualification_decision_002"


def prepare_minimal_root(root):
    root_path = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root_path / "stores" / store).mkdir(parents=True, exist_ok=True)
    for directory in ("sources", "views", "scripts", "policies"):
        (root_path / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies" / "forbidden_terms.md", root_path / "policies" / "forbidden_terms.md")
    write_planning_docs(root_path)
    for file_name in ("mvp_release_report.json", "multi_fixture_e2e_report.json", "mvp_status_report.json"):
        (root_path / "views" / file_name).write_text(json.dumps({"status": "passed", "passed": True}) + "\n", encoding="utf-8")


def prepare_release_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(REPO_ROOT / directory, target)


def write_planning_docs(root):
    text = """# Web Planning

Web search results are not Evidence.
Web Source Candidate is not Source.
no direct web-to-BOM.
no direct Evidence-to-BOM.
no manufacturing process selection.
AI remains candidate-only.
generated views are not source of truth.
"""
    for relative in (
        "docs/web_assisted_v0_2_plan.md",
        "docs/web_source_candidate_model.md",
        "docs/web_research_boundaries.md",
        "docs/web_assisted_workflow.md",
        "docs/web_v0_2_step_plan.md",
    ):
        path = Path(root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def candidate_packet():
    return build_web_source_candidate_packet(
        packet_id=PACKET_ID,
        candidate_id=CANDIDATE_ID,
        search_query="example device manual material",
        result_title="Example Device Manual",
        result_url="https://example.com/device-manual",
        result_snippet="Example search result snippet",
        target_device_context="example device",
        proposed_source_type="webpage",
    )


def register_source(root):
    write_web_source_candidate_packet(root, candidate_packet())
    return register_web_source_from_candidate(root, PACKET_ID, candidate_id=CANDIDATE_ID, source_id=SOURCE_ID)


def write_input_file(root):
    path = Path(root) / "saved_webpage.txt"
    path.write_text("Saved webpage content for controlled qualification tests.", encoding="utf-8")
    return path


def cache_source(root):
    register_source(root)
    return cache_web_source(root, SOURCE_ID, write_input_file(root), artifact_id=ARTIFACT_ID)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_disallowed_stores(root):
    snapshot = {}
    for relative in ("extracted", "stores/evidence", "stores/claim", "stores/bom", "stores/conflict", "stores/unknown_gap", "stores/review"):
        path = Path(root) / relative
        snapshot[relative] = sorted(item.name for item in path.glob("*")) if path.exists() else []
    return snapshot


class WebSourceQualificationTests(unittest.TestCase):
    def test_qualification_eligibility_passes_for_cached_source_with_provenance(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)

            self.assertTrue(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_not_cached_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)

            self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_missing_cache_artifact(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            result = cache_source(temp_dir)
            source = dict(result["source"])
            source["cache_artifacts"] = []
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_missing_source_url(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            result = cache_source(temp_dir)
            source = dict(result["source"])
            source["source_url"] = ""
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_missing_candidate_packet_id(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            result = cache_source(temp_dir)
            source = dict(result["source"])
            source["candidate_packet_id"] = ""
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_source_of_truth_true(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            result = cache_source(temp_dir)
            source = dict(result["source"])
            source["source_of_truth"] = True
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualification_eligibility_fails_for_forbidden_boundary_fields(self):
        for field in ("selected_process", "manufacturing_feasibility", "reliability_score"):
            with TemporaryDirectory() as temp_dir:
                prepare_minimal_root(temp_dir)
                result = cache_source(temp_dir)
                source = dict(result["source"])
                source[field] = "not allowed"
                write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

                self.assertFalse(validate_web_source_qualification_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_qualify_source_updates_state_and_history(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)

            source = qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            self.assertEqual("qualified_for_evidence_candidate_extraction", source["qualification_status"])
            self.assertEqual("qualified", source["qualification_decision"])
            self.assertTrue(source["evidence_candidate_eligible"])
            self.assertTrue(source["evidence_eligible"])
            self.assertEqual(1, len(source["qualification_history"]))
            self.assertEqual(QUAL_DECISION_ID, source["qualification_history"][0]["decision_id"])
            self.assertTrue(validate_web_source_qualification_state(temp_dir, SOURCE_ID)["passed"])

    def test_qualify_source_requires_non_empty_rationale(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)

            with self.assertRaises(ValueError):
                qualify_web_source_for_evidence_candidates(temp_dir, SOURCE_ID, decision_id=QUAL_DECISION_ID, rationale="")

    def test_exclude_source_updates_state_and_disables_eligibility(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)

            source = exclude_web_source_from_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=EXCLUDE_DECISION_ID,
                rationale="Cached page is off-target.",
            )

            self.assertEqual("excluded", source["qualification_status"])
            self.assertEqual("excluded", source["qualification_decision"])
            self.assertFalse(source["evidence_candidate_eligible"])
            self.assertFalse(source["evidence_eligible"])
            self.assertEqual(1, len(source["qualification_history"]))

    def test_can_produce_candidates_only_after_qualification(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)

            self.assertFalse(can_web_source_produce_evidence_candidates(temp_dir, SOURCE_ID))
            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            self.assertTrue(can_web_source_produce_evidence_candidates(temp_dir, SOURCE_ID))

    def test_can_produce_candidates_false_for_excluded_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            exclude_web_source_from_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=EXCLUDE_DECISION_ID,
                rationale="Cached page is off-target.",
            )

            self.assertFalse(can_web_source_produce_evidence_candidates(temp_dir, SOURCE_ID))

    def test_can_produce_candidates_false_for_not_cached_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)

            self.assertFalse(can_web_source_produce_evidence_candidates(temp_dir, SOURCE_ID))

    def test_no_downstream_objects_or_extracted_artifacts_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            before = snapshot_disallowed_stores(temp_dir)

            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            self.assertEqual(before, snapshot_disallowed_stores(temp_dir))

    def test_qualifying_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            before = len(list_audit_events(temp_dir))

            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 1, len(events))
            self.assertEqual("web_source_qualified_for_evidence_candidates", events[-1]["event"])

    def test_excluding_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            before = len(list_audit_events(temp_dir))

            exclude_web_source_from_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=EXCLUDE_DECISION_ID,
                rationale="Cached page is off-target.",
            )

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 1, len(events))
            self.assertEqual("web_source_excluded_from_evidence_candidates", events[-1]["event"])

    def test_qualification_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            report = run_web_source_qualification_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(1, report["qualified_source_count"])
            self.assertEqual(1, report["evidence_candidate_eligible_count"])
            self.assertTrue((Path(temp_dir) / "views" / "web_source_qualification_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "web_source_qualification_report.md").is_file())

    def test_list_qualification_states(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )

            states = list_web_source_qualification_states(temp_dir)

            self.assertEqual(1, len(states))
            self.assertTrue(states[0]["can_produce_evidence_candidates"])

    def test_no_network_call_patterns_are_introduced(self):
        report = check_no_web_runtime_enabled(REPO_ROOT)

        self.assertTrue(report["passed"])

    def test_related_checks_still_pass_with_qualified_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )
            run_web_source_qualification_check(temp_dir)

            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


class WebSourceQualificationBaselineIntegrationTests(unittest.TestCase):
    def test_existing_baseline_reports_still_pass_with_qualified_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            cache_source(temp_dir)
            qualify_web_source_for_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id=QUAL_DECISION_ID,
                rationale="Cached page matches target device and has captured provenance.",
            )
            run_web_source_qualification_check(temp_dir)

            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
