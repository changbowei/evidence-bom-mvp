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
from scripts.web_evidence_candidate_extractor import (
    build_web_evidence_candidate_packet,
    extract_candidate_excerpts_from_cached_content,
    list_web_evidence_candidate_packets,
    load_latest_web_cache_artifact,
    load_qualified_web_source,
    run_web_evidence_candidate_check,
    validate_web_evidence_candidate_packet,
    write_web_evidence_candidate_packet,
)
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    run_web_source_candidate_intake_check,
    write_web_source_candidate_packet,
)
from scripts.web_source_qualification import (
    exclude_web_source_from_evidence_candidates,
    qualify_web_source_for_evidence_candidates,
    run_web_source_qualification_check,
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
EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_source_web_manual_001_000001"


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


def source_candidate_packet():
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
    write_web_source_candidate_packet(root, source_candidate_packet())
    return register_web_source_from_candidate(root, PACKET_ID, candidate_id=CANDIDATE_ID, source_id=SOURCE_ID)


def write_input_file(root, text=None):
    path = Path(root) / "saved_webpage.txt"
    path.write_text(text or "The housing material is ABS.\nThe battery pack is listed.\n", encoding="utf-8")
    return path


def cache_source(root):
    register_source(root)
    return cache_web_source(root, SOURCE_ID, write_input_file(root), artifact_id=ARTIFACT_ID)


def qualify_source(root):
    cache_source(root)
    return qualify_web_source_for_evidence_candidates(
        root,
        SOURCE_ID,
        decision_id="web_source_qualification_decision_001",
        rationale="Cached page matches target device and has captured provenance.",
    )


def build_packet(root):
    excerpts = extract_candidate_excerpts_from_cached_content(root, SOURCE_ID, {"target_terms": ["housing", "material"]})
    return build_web_evidence_candidate_packet(root, SOURCE_ID, excerpts, packet_id=EVIDENCE_PACKET_ID)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_boundary_dirs(root):
    snapshot = {}
    for relative in ("extracted", "stores/evidence", "stores/claim", "stores/bom", "stores/conflict", "stores/unknown_gap", "stores/review"):
        path = Path(root) / relative
        snapshot[relative] = sorted(item.name for item in path.glob("*")) if path.exists() else []
    return snapshot


class WebEvidenceCandidateExtractorTests(unittest.TestCase):
    def test_extracts_candidate_excerpts_from_qualified_cached_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)

            source = load_qualified_web_source(temp_dir, SOURCE_ID)
            artifact = load_latest_web_cache_artifact(temp_dir, SOURCE_ID)
            excerpts = extract_candidate_excerpts_from_cached_content(temp_dir, SOURCE_ID, {"target_terms": ["housing"]})

            self.assertEqual(SOURCE_ID, source["object_id"])
            self.assertEqual(ARTIFACT_ID, artifact["artifact_id"])
            self.assertTrue(excerpts)
            self.assertEqual("The housing material is ABS.", excerpts[0]["excerpt_text"])
            self.assertEqual(1, excerpts[0]["line_start"])

    def test_extraction_fails_for_unqualified_excluded_not_cached_or_missing_cache(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            with self.assertRaises(Exception):
                extract_candidate_excerpts_from_cached_content(temp_dir, SOURCE_ID, {"target_terms": ["housing"]})

        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            cache_source(temp_dir)
            exclude_web_source_from_evidence_candidates(
                temp_dir,
                SOURCE_ID,
                decision_id="web_source_qualification_decision_002",
                rationale="Cached page is off-target.",
            )
            with self.assertRaises(Exception):
                extract_candidate_excerpts_from_cached_content(temp_dir, SOURCE_ID, {"target_terms": ["housing"]})

        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            register_source(temp_dir)
            with self.assertRaises(Exception):
                extract_candidate_excerpts_from_cached_content(temp_dir, SOURCE_ID, {"target_terms": ["housing"]})

        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)
            Path(temp_dir, f"sources/web_cache/{ARTIFACT_ID}.json").unlink()
            with self.assertRaises(Exception):
                load_latest_web_cache_artifact(temp_dir, SOURCE_ID)

    def test_candidate_packet_structure_and_verbatim_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)

            packet = build_packet(temp_dir)
            candidate = packet["candidates"][0]

            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_evidence_candidate", packet["candidate_type"])
            self.assertEqual("Evidence Candidate", candidate["candidate_object_type"])
            self.assertEqual("candidate", candidate["candidate_status"])
            self.assertEqual("The housing material is ABS.", candidate["excerpt_text"])
            self.assertIn("source_location", candidate)
            self.assertEqual(load_latest_web_cache_artifact(temp_dir, SOURCE_ID)["content_sha256"], candidate["content_sha256"])
            self.assertTrue(candidate["evidence_required_validation"])
            self.assertTrue(candidate["review_required"])
            self.assertTrue(candidate["conversion_required"])
            self.assertTrue(validate_web_evidence_candidate_packet(temp_dir, packet)["passed"])

            packet["candidates"][0]["excerpt_text"] = "Text not in cached content."
            self.assertFalse(validate_web_evidence_candidate_packet(temp_dir, packet)["passed"])

    def test_validation_rejects_boundary_crossing_candidates(self):
        cases = [
            ("candidate_object_type", "Evidence"),
            ("evidence_required_validation", False),
            ("review_required", False),
            ("conversion_required", False),
            ("notes", "candidate is Evidence"),
            ("notes", "supports Claim directly"),
            ("notes", "create BOM item"),
            ("source_of_truth", True),
            ("selected_process", "forbidden"),
            ("manufacturing_feasibility", "forbidden"),
            ("reliability_score", "forbidden"),
            ("notes", "ProcessClaim"),
            ("notes", "ProcessEvidence"),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                with TemporaryDirectory() as temp_dir:
                    prepare_minimal_root(temp_dir)
                    qualify_source(temp_dir)
                    packet = build_packet(temp_dir)
                    packet["candidates"][0][field] = value

                    self.assertFalse(validate_web_evidence_candidate_packet(temp_dir, packet)["passed"])

    def test_write_packet_creates_lifecycle_packet_and_audit_without_downstream_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)
            before = snapshot_boundary_dirs(temp_dir)

            created = write_web_evidence_candidate_packet(temp_dir, build_packet(temp_dir))

            self.assertEqual(EVIDENCE_PACKET_ID, created["object_id"])
            self.assertTrue(Path(temp_dir, f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json").is_file())
            self.assertEqual(before, snapshot_boundary_dirs(temp_dir))
            self.assertTrue(any(event["event"] == "web_evidence_candidate_packet_created" for event in list_audit_events(temp_dir)))
            self.assertEqual(EVIDENCE_PACKET_ID, list_web_evidence_candidate_packets(temp_dir)[0]["object_id"])

    def test_evidence_candidate_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)
            write_web_evidence_candidate_packet(temp_dir, build_packet(temp_dir))

            report = run_web_evidence_candidate_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(Path(temp_dir, "views/web_evidence_candidate_report.json").is_file())
            self.assertTrue(Path(temp_dir, "views/web_evidence_candidate_report.md").is_file())
            self.assertTrue(any(event["event"] == "web_evidence_candidate_check_run" for event in list_audit_events(temp_dir)))

    def test_validation_and_web_checks_pass_on_clean_candidate_root(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            qualify_source(temp_dir)
            write_web_evidence_candidate_packet(temp_dir, build_packet(temp_dir))

            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])

    def test_no_network_call_patterns_are_introduced(self):
        self.assertTrue(check_no_web_runtime_enabled(REPO_ROOT)["passed"])

    def test_existing_mvp_baseline_checks_still_pass_with_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            qualify_source(temp_dir)
            write_web_evidence_candidate_packet(temp_dir, build_packet(temp_dir))

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
