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
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    list_web_source_candidate_packets,
    run_web_source_candidate_intake_check,
    validate_web_source_candidate_packet,
    validate_web_source_candidate_packets,
    write_web_source_candidate_packet,
)
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_minimal_root(root):
    root_path = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root_path / "stores" / store).mkdir(parents=True, exist_ok=True)
    (root_path / "policies").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "policies" / "forbidden_terms.md", root_path / "policies" / "forbidden_terms.md")
    (root_path / "views").mkdir(parents=True, exist_ok=True)
    (root_path / "scripts").mkdir(parents=True, exist_ok=True)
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


def valid_packet(packet_id="web_source_candidate_packet_manual_001"):
    return build_web_source_candidate_packet(
        packet_id=packet_id,
        search_query="example device manual material",
        result_title="Example Device Manual",
        result_url="https://example.com/device-manual",
        result_snippet="Example search result snippet",
        target_device_context="example device",
        proposed_source_type="webpage",
    )


def snapshot_core_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = sorted(path.name for path in store_dir.glob("*.json")) if store_dir.exists() else []
    return snapshot


class WebSourceCandidateIntakeTests(unittest.TestCase):
    def assert_invalid(self, packet):
        result = validate_web_source_candidate_packet(packet)
        self.assertFalse(result["passed"])
        self.assertTrue(result["violations"])

    def test_create_candidate_packet_writes_under_lifecycle(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            packet = write_web_source_candidate_packet(temp_dir, valid_packet())

            self.assertTrue((Path(temp_dir) / "stores" / "lifecycle" / "web_source_candidate_packet_manual_001.json").is_file())
            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])

    def test_candidate_shape_is_candidate_only(self):
        packet = valid_packet()
        candidate = packet["candidates"][0]

        self.assertEqual("Web Source Candidate", candidate["candidate_object_type"])
        self.assertEqual("candidate", candidate["candidate_status"])
        self.assertNotEqual("Source", packet["object_type"])
        self.assertNotEqual("Evidence", candidate.get("object_type"))

    def test_required_flags_must_be_true(self):
        for flag in ("qualification_required", "cache_required", "audit_required"):
            packet = valid_packet(f"web_source_candidate_packet_{flag}")
            packet["candidates"][0][flag] = False

            self.assert_invalid(packet)

    def test_missing_required_candidate_fields_fail(self):
        for field in ("result_url", "search_query", "target_device_context"):
            packet = valid_packet(f"web_source_candidate_packet_missing_{field}")
            packet["candidates"][0][field] = ""

            self.assert_invalid(packet)

    def test_knowledge_object_types_fail_validation(self):
        for object_type in ("Source", "Evidence", "Claim", "BOM Item"):
            packet = valid_packet(f"web_source_candidate_packet_bad_{object_type.replace(' ', '_')}")
            packet["object_type"] = object_type

            self.assert_invalid(packet)

    def test_candidate_claiming_snippet_is_evidence_fails(self):
        packet = valid_packet()
        packet["candidates"][0]["snippet_is_evidence"] = True

        self.assert_invalid(packet)

    def test_candidate_claiming_url_is_evidence_fails(self):
        packet = valid_packet()
        packet["candidates"][0]["url_is_evidence"] = True

        self.assert_invalid(packet)

    def test_candidate_claiming_direct_bom_creation_fails(self):
        packet = valid_packet()
        packet["candidates"][0]["notes"] = "direct BOM creation"

        self.assert_invalid(packet)

    def test_candidate_source_of_truth_true_fails(self):
        packet = valid_packet()
        packet["candidates"][0]["source_of_truth"] = True

        self.assert_invalid(packet)

    def test_forbidden_boundary_fields_fail(self):
        for field in ("selected_process", "manufacturing_feasibility", "reliability_score"):
            packet = valid_packet(f"web_source_candidate_packet_bad_{field}")
            packet["candidates"][0][field] = "not allowed"

            self.assert_invalid(packet)

    def test_list_candidates_returns_written_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            write_web_source_candidate_packet(temp_dir, valid_packet())

            self.assertEqual(["web_source_candidate_packet_manual_001"], list_web_source_candidate_packets(temp_dir))

    def test_validate_candidates_returns_passed_for_valid_packets(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            write_web_source_candidate_packet(temp_dir, valid_packet())

            report = validate_web_source_candidate_packets(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(1, report["packet_count"])
            self.assertEqual(1, report["valid_candidate_count"])

    def test_intake_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            report = run_web_source_candidate_intake_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views" / "web_source_candidate_intake_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "web_source_candidate_intake_report.md").is_file())

    def test_creating_packet_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            write_web_source_candidate_packet(temp_dir, valid_packet())

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 1, len(events))
            self.assertEqual("web_source_candidate_packet_created", events[-1]["event"])

    def test_intake_module_does_not_write_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            before = snapshot_core_stores(temp_dir)

            write_web_source_candidate_packet(temp_dir, valid_packet())
            run_web_source_candidate_intake_check(temp_dir)

            self.assertEqual(before, snapshot_core_stores(temp_dir))

    def test_no_network_call_patterns_are_introduced(self):
        report = check_no_web_runtime_enabled(REPO_ROOT)

        self.assertTrue(report["passed"])

    def test_planning_policy_validation_and_replay_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            write_web_source_candidate_packet(temp_dir, valid_packet())
            run_web_source_candidate_intake_check(temp_dir)

            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


class WebSourceCandidateBaselineIntegrationTests(unittest.TestCase):
    def test_existing_baseline_reports_still_pass_with_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            write_web_source_candidate_packet(temp_dir, valid_packet())
            run_web_source_candidate_intake_check(temp_dir)

            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
