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
from scripts.web_cache_provenance import (
    build_web_cache_artifact,
    cache_web_source,
    list_web_cache_artifacts,
    load_registered_web_source,
    run_web_cache_provenance_check,
    validate_cached_web_source_data,
    validate_web_cache_artifact,
    validate_web_cache_artifact_data,
    validate_web_cache_artifacts,
    validate_web_source_cache_eligibility,
)
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    run_web_source_candidate_intake_check,
    write_web_source_candidate_packet,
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


def write_input_file(root, text="The saved webpage states the housing material is ABS."):
    path = Path(root) / "saved_webpage.txt"
    path.write_text(text, encoding="utf-8")
    return path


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


class WebCacheProvenanceTests(unittest.TestCase):
    def test_cache_source_reads_local_input_file_and_writes_artifacts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            input_file = write_input_file(temp_dir)

            result = cache_web_source(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)

            self.assertTrue(result["passed"])
            self.assertTrue((Path(temp_dir) / "sources" / "web_cache" / f"{ARTIFACT_ID}.txt").is_file())
            self.assertTrue((Path(temp_dir) / "sources" / "web_cache" / f"{ARTIFACT_ID}.json").is_file())
            self.assertEqual(input_file.read_text(encoding="utf-8"), (Path(temp_dir) / "sources" / "web_cache" / f"{ARTIFACT_ID}.txt").read_text(encoding="utf-8"))

    def test_metadata_contains_required_provenance_fields(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            metadata = read_json(temp_dir, f"sources/web_cache/{ARTIFACT_ID}.json")

            self.assertEqual("Web Cache Artifact", metadata["object_type"])
            self.assertEqual(SOURCE_ID, metadata["source_id"])
            self.assertEqual("https://example.com/device-manual", metadata["source_url"])
            self.assertTrue(metadata["content_sha256"])
            self.assertEqual("cached", metadata["cache_status"])
            self.assertEqual("captured", metadata["provenance_status"])
            self.assertEqual("not_evidence", metadata["evidence_status"])
            self.assertEqual("not_extracted", metadata["extraction_status"])

    def test_source_cache_status_is_updated_without_evidence_eligibility_or_qualification(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            source = load_registered_web_source(temp_dir, SOURCE_ID)

            self.assertEqual("cached", source["cache_status"])
            self.assertEqual("captured", source["provenance_status"])
            self.assertEqual(ARTIFACT_ID, source["latest_cache_artifact"])
            self.assertFalse(source["evidence_eligible"])
            self.assertNotIn(source["status"], {"qualified", "limited"})

    def test_cached_artifact_is_not_evidence_or_extracted_artifact(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            result = cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            artifact = result["artifact"]

            self.assertNotEqual("Evidence", artifact["object_type"])
            self.assertEqual("not_evidence", artifact["evidence_status"])
            self.assertEqual("not_extracted", artifact["extraction_status"])
            self.assertFalse((Path(temp_dir) / "extracted").exists())

    def test_no_evidence_claim_or_bom_object_is_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            before = snapshot_disallowed_stores(temp_dir)

            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            self.assertEqual(before, snapshot_disallowed_stores(temp_dir))

    def test_forbidden_boundary_fields_fail_cache_artifact_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            artifact = build_web_cache_artifact(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            for field in ("selected_process", "manufacturing_feasibility", "reliability_score"):
                modified = dict(artifact)
                modified[field] = "not allowed"

                self.assertFalse(validate_web_cache_artifact_data(modified)["passed"])

    def test_source_of_truth_true_fails_cache_artifact_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            artifact = build_web_cache_artifact(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            artifact["source_of_truth"] = True

            self.assertFalse(validate_web_cache_artifact_data(artifact)["passed"])

    def test_missing_content_sha256_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            artifact = build_web_cache_artifact(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            artifact["content_sha256"] = ""

            self.assertFalse(validate_web_cache_artifact_data(artifact)["passed"])

    def test_evidence_status_evidence_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            artifact = build_web_cache_artifact(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            artifact["evidence_status"] = "Evidence"

            self.assertFalse(validate_web_cache_artifact_data(artifact)["passed"])

    def test_extraction_status_extracted_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            artifact = build_web_cache_artifact(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            artifact["extraction_status"] = "extracted"

            self.assertFalse(validate_web_cache_artifact_data(artifact)["passed"])

    def test_cache_source_creates_artifact_and_source_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            before = len(list_audit_events(temp_dir))

            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            events = list_audit_events(temp_dir)
            self.assertEqual(before + 2, len(events))
            self.assertEqual("web_cache_artifact_created", events[-2]["event"])
            self.assertEqual("web_source_cache_status_updated", events[-1]["event"])

    def test_cache_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            report = run_web_cache_provenance_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views" / "web_cache_provenance_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views" / "web_cache_provenance_report.md").is_file())
            self.assertEqual(1, report["cache_artifact_count"])
            self.assertEqual(1, report["cached_source_count"])
            self.assertEqual(0, report["evidence_eligible_count"])

    def test_list_and_validate_cache_artifacts(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)

            self.assertEqual([ARTIFACT_ID], list_web_cache_artifacts(temp_dir))
            self.assertTrue(validate_web_cache_artifact(temp_dir, ARTIFACT_ID)["passed"])
            self.assertTrue(validate_web_cache_artifacts(temp_dir)["passed"])

    def test_source_cache_eligibility_rejects_bad_states(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            source = register_source(temp_dir)
            self.assertTrue(validate_web_source_cache_eligibility(temp_dir, SOURCE_ID)["passed"])

            source["evidence_eligible"] = True
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(validate_web_source_cache_eligibility(temp_dir, SOURCE_ID)["passed"])

    def test_cached_source_validation_rejects_evidence_eligible(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            result = cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            source = dict(result["source"])
            source["evidence_eligible"] = True

            self.assertFalse(validate_cached_web_source_data(source)["passed"])

    def test_cached_source_validation_rejects_qualified_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            result = cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            source = dict(result["source"])
            source["status"] = "qualified"

            self.assertFalse(validate_cached_web_source_data(source)["passed"])

    def test_no_network_call_patterns_are_introduced(self):
        report = check_no_web_runtime_enabled(REPO_ROOT)

        self.assertTrue(report["passed"])

    def test_intake_adapter_planning_policy_validation_and_replay_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            run_web_cache_provenance_check(temp_dir)

            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


class WebCacheProvenanceBaselineIntegrationTests(unittest.TestCase):
    def test_existing_baseline_reports_still_pass_with_cached_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            register_source(temp_dir)
            cache_web_source(temp_dir, SOURCE_ID, write_input_file(temp_dir), artifact_id=ARTIFACT_ID)
            run_web_cache_provenance_check(temp_dir)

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
