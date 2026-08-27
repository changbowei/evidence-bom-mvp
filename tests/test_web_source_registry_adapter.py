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
    run_web_source_candidate_intake_check,
    write_web_source_candidate_packet,
)
from scripts.web_source_registry_adapter import (
    build_registered_web_source,
    can_registered_web_source_produce_evidence,
    list_registered_web_sources,
    load_web_source_candidate_packet,
    register_web_source_from_candidate,
    run_web_source_registry_adapter_check,
    select_web_source_candidate,
    validate_registered_web_source,
    validate_registered_web_source_data,
    validate_registered_web_sources,
)
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKET_ID = "web_source_candidate_packet_manual_001"
CANDIDATE_ID = f"{PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_manual_001"


def prepare_minimal_root(root):
    root_path = Path(root)
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (root_path / "stores" / store).mkdir(parents=True, exist_ok=True)
    (root_path / "sources").mkdir(parents=True, exist_ok=True)
    (root_path / "views").mkdir(parents=True, exist_ok=True)
    (root_path / "scripts").mkdir(parents=True, exist_ok=True)
    (root_path / "policies").mkdir(parents=True, exist_ok=True)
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


def prepare_candidate(root):
    return write_web_source_candidate_packet(root, candidate_packet())


def register_source(root):
    prepare_candidate(root)
    return register_web_source_from_candidate(root, PACKET_ID, candidate_id=CANDIDATE_ID, source_id=SOURCE_ID)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_non_allowed_stores(root):
    snapshot = {}
    for relative in ("extracted", "stores/evidence", "stores/claim", "stores/bom", "stores/conflict", "stores/unknown_gap"):
        path = Path(root) / relative
        snapshot[relative] = sorted(item.name for item in path.glob("*")) if path.exists() else []
    return snapshot


class WebSourceRegistryAdapterTests(unittest.TestCase):
    def test_adapter_loads_web_source_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            prepare_candidate(temp_dir)

            packet = load_web_source_candidate_packet(temp_dir, PACKET_ID)

            self.assertEqual(PACKET_ID, packet["object_id"])
            self.assertEqual("web_source_candidate", packet["candidate_type"])

    def test_adapter_registers_source_object_under_source_store(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)

            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").is_file())
            self.assertEqual("Source", source["object_type"])
            self.assertEqual("webpage", source["source_type"])
            self.assertEqual("web_source_candidate", source["source_origin"])

    def test_registered_source_has_required_web_metadata(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)

            self.assertEqual("https://example.com/device-manual", source["source_url"])
            self.assertEqual(PACKET_ID, source["candidate_packet_id"])
            self.assertEqual(CANDIDATE_ID, source["candidate_id"])
            self.assertEqual("not_cached", source["cache_status"])
            self.assertEqual("not_extracted", source["extraction_status"])
            self.assertNotIn(source["status"], {"qualified", "limited"})
            self.assertFalse(source["evidence_eligible"])

    def test_registered_source_writes_metadata_stub(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)

            stub = Path(temp_dir) / source["file_reference"]
            self.assertTrue(stub.is_file())
            text = stub.read_text(encoding="utf-8")
            self.assertIn("Web content has not been fetched.", text)
            self.assertIn("URL and snippet are not Evidence.", text)

    def test_can_registered_web_source_produce_evidence_returns_false(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)

            self.assertFalse(can_registered_web_source_produce_evidence(temp_dir, SOURCE_ID))

    def test_url_and_snippet_are_not_treated_as_evidence(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)

            self.assertNotEqual("Evidence", source["object_type"])
            self.assertNotIn("supporting_evidence", source)
            self.assertFalse(can_registered_web_source_produce_evidence(temp_dir, SOURCE_ID))

    def test_source_of_truth_true_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            source["source_of_truth"] = True

            self.assertFalse(validate_registered_web_source_data(source)["passed"])

    def test_evidence_eligible_true_fails_for_not_cached_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            source["evidence_eligible"] = True

            self.assertFalse(validate_registered_web_source_data(source)["passed"])

    def test_qualified_web_source_without_cache_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            source["status"] = "qualified"

            self.assertFalse(validate_registered_web_source_data(source)["passed"])

    def test_missing_required_fields_fail_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            for field in ("source_url", "candidate_packet_id"):
                modified = dict(source)
                modified[field] = ""

                self.assertFalse(validate_registered_web_source_data(modified)["passed"])

    def test_forbidden_boundary_fields_fail_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            for field in ("selected_process", "manufacturing_feasibility", "reliability_score"):
                modified = dict(source)
                modified[field] = "not allowed"

                self.assertFalse(validate_registered_web_source_data(modified)["passed"])

    def test_registering_source_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            prepare_candidate(temp_dir)
            before = len(list_audit_events(temp_dir))

            register_web_source_from_candidate(temp_dir, PACKET_ID, candidate_id=CANDIDATE_ID, source_id=SOURCE_ID)

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 1, len(events))
            self.assertEqual("web_source_registered_from_candidate", events[-1]["event"])

    def test_adapter_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            report = run_web_source_registry_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views" / "web_source_registry_adapter_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "web_source_registry_adapter_report.md").is_file())

    def test_adapter_does_not_write_disallowed_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            before = snapshot_non_allowed_stores(temp_dir)

            register_source(temp_dir)
            run_web_source_registry_adapter_check(temp_dir)

            self.assertEqual(before, snapshot_non_allowed_stores(temp_dir))

    def test_list_and_validate_registered_web_sources(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)

            self.assertEqual([SOURCE_ID], list_registered_web_sources(temp_dir))
            self.assertTrue(validate_registered_web_source(temp_dir, SOURCE_ID)["passed"])
            self.assertTrue(validate_registered_web_sources(temp_dir)["passed"])

    def test_build_registered_source_from_selected_candidate(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            packet = prepare_candidate(temp_dir)
            candidate = select_web_source_candidate(packet, CANDIDATE_ID)

            source = build_registered_web_source(temp_dir, packet, candidate, SOURCE_ID)

            self.assertEqual("Source", source["object_type"])
            self.assertEqual("webpage", source["source_type"])

    def test_no_network_call_patterns_are_introduced(self):
        report = check_no_web_runtime_enabled(REPO_ROOT)

        self.assertTrue(report["passed"])

    def test_intake_planning_policy_validation_and_replay_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            run_web_source_registry_adapter_check(temp_dir)

            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


class WebSourceRegistryAdapterBaselineIntegrationTests(unittest.TestCase):
    def test_existing_baseline_reports_still_pass_with_registered_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            register_source(temp_dir)
            run_web_source_registry_adapter_check(temp_dir)

            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
