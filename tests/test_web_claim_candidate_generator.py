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
from scripts.web_claim_candidate_generator import (
    build_web_claim_candidate_packet,
    generate_claim_candidates_from_evidence_candidates,
    list_web_claim_candidate_packets,
    run_web_claim_candidate_check,
    validate_web_claim_candidate_packet,
    write_web_claim_candidate_packet,
)
from scripts.web_evidence_candidate_extractor import (
    build_web_evidence_candidate_packet,
    extract_candidate_excerpts_from_cached_content,
    run_web_evidence_candidate_check,
    write_web_evidence_candidate_packet,
)
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    run_web_source_candidate_intake_check,
    write_web_source_candidate_packet,
)
from scripts.web_source_qualification import (
    qualify_web_source_for_evidence_candidates,
    run_web_source_qualification_check,
)
from scripts.web_source_registry_adapter import (
    register_web_source_from_candidate,
    run_web_source_registry_adapter_check,
)
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_PACKET_ID = "web_source_candidate_packet_manual_001"
SOURCE_CANDIDATE_ID = f"{SOURCE_PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_manual_001"
ARTIFACT_ID = "web_cache_artifact_source_web_manual_001_000001"
EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_source_web_manual_001_000001"
CLAIM_PACKET_ID = "web_claim_candidate_packet_source_web_manual_001_000001"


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
        packet_id=SOURCE_PACKET_ID,
        candidate_id=SOURCE_CANDIDATE_ID,
        search_query="example device housing material",
        result_title="Example Device Manual",
        result_url="https://example.com/device-manual",
        result_snippet="Example search result snippet",
        target_device_context="example device",
        proposed_source_type="webpage",
    )


def register_source(root):
    write_web_source_candidate_packet(root, source_candidate_packet())
    return register_web_source_from_candidate(root, SOURCE_PACKET_ID, candidate_id=SOURCE_CANDIDATE_ID, source_id=SOURCE_ID)


def write_input_file(root, text=None):
    path = Path(root) / "saved_webpage.txt"
    path.write_text(
        text
        or "The test device includes a housing.\n"
        "The housing material is ABS.\n"
        "The housing is injection molded ABS.\n",
        encoding="utf-8",
    )
    return path


def qualify_source(root, text=None):
    register_source(root)
    cache_web_source(root, SOURCE_ID, write_input_file(root, text=text), artifact_id=ARTIFACT_ID)
    return qualify_web_source_for_evidence_candidates(
        root,
        SOURCE_ID,
        decision_id="web_source_qualification_decision_001",
        rationale="Cached page matches target device and has captured provenance.",
    )


def create_evidence_packet(root, text=None):
    qualify_source(root, text=text)
    excerpts = extract_candidate_excerpts_from_cached_content(root, SOURCE_ID, {"target_terms": ["housing"]})
    packet = build_web_evidence_candidate_packet(root, SOURCE_ID, excerpts, packet_id=EVIDENCE_PACKET_ID)
    return write_web_evidence_candidate_packet(root, packet)


def create_claim_packet(root, text=None):
    create_evidence_packet(root, text=text)
    packet = generate_claim_candidates_from_evidence_candidates(root, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
    return write_web_claim_candidate_packet(root, packet)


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


class WebClaimCandidateGeneratorTests(unittest.TestCase):
    def test_generates_claim_candidate_packet_from_valid_evidence_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir)

            packet = generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)

            self.assertEqual("Candidate Lifecycle", packet["object_type"])
            self.assertEqual("web_claim_candidate", packet["candidate_type"])
            self.assertEqual("candidate_generated", packet["status"])
            self.assertGreaterEqual(len(packet["candidates"]), 3)
            for candidate in packet["candidates"]:
                self.assertEqual("Claim Candidate", candidate["candidate_object_type"])
                self.assertEqual("candidate", candidate["candidate_status"])
                self.assertTrue(candidate["proposed_claim_statement"])
                self.assertTrue(candidate["proposed_claim_type"])
                self.assertTrue(candidate["proposed_target_field_or_relation"])
                self.assertTrue(candidate["evidence_candidate_refs"])
                self.assertTrue(candidate["evidence_object_required"])
                self.assertTrue(candidate["claim_required_validation"])
                self.assertTrue(candidate["review_required"])
                self.assertTrue(candidate["conversion_required"])
            self.assertTrue(validate_web_claim_candidate_packet(temp_dir, packet)["passed"])

    def test_fails_for_invalid_evidence_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir)
            packet = read_json(temp_dir, f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json")
            packet["candidates"][0]["candidate_status"] = "accepted"
            write_json(temp_dir, f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json", packet)

            with self.assertRaises(Exception):
                generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)

    def test_missing_evidence_candidate_ref_fails_validation(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir)
            packet = generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
            packet["candidates"][0]["evidence_candidate_refs"] = ["missing_candidate"]

            self.assertFalse(validate_web_claim_candidate_packet(temp_dir, packet)["passed"])

    def test_validation_rejects_boundary_crossing_candidates(self):
        cases = [
            ("candidate_object_type", "Claim"),
            ("evidence_object_required", False),
            ("claim_required_validation", False),
            ("review_required", False),
            ("conversion_required", False),
            ("notes", "candidate is Claim"),
            ("supporting_evidence", ["evidence_001"]),
            ("notes", "supports BOM directly"),
            ("notes", "create BOM item"),
            ("source_of_truth", True),
            ("selected_process", "forbidden"),
            ("recommended_process", "forbidden"),
            ("manufacturing_feasibility", "forbidden"),
            ("reliability_score", "forbidden"),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_minimal_root(temp_dir)
                    create_evidence_packet(temp_dir)
                    packet = generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
                    packet["candidates"][0][field] = value

                    self.assertFalse(validate_web_claim_candidate_packet(temp_dir, packet)["passed"])

    def test_source_explicit_process_related_candidate_boundary(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir)

            packet = generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
            process_candidates = [item for item in packet["candidates"] if item["proposed_claim_type"] == "source-explicit process-related"]

            self.assertEqual(1, len(process_candidates))
            candidate = process_candidates[0]
            self.assertIn("injection molded", candidate["excerpt_text"])
            self.assertIn("process_boundary", candidate["risk_flags"])
            self.assertNotEqual("selected_process", candidate["proposed_target_field_or_relation"])
            self.assertTrue(validate_web_claim_candidate_packet(temp_dir, packet)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir, text="The test device includes a housing.\n")
            evidence_packet = read_json(temp_dir, f"stores/lifecycle/{EVIDENCE_PACKET_ID}.json")
            evidence_candidate = evidence_packet["candidates"][0]
            manual_candidate = {
                "candidate_object_type": "Claim Candidate",
                "candidate_id": f"{CLAIM_PACKET_ID}_candidate_001",
                "evidence_candidate_packet_id": EVIDENCE_PACKET_ID,
                "evidence_candidate_id": evidence_candidate["candidate_id"],
                "source_id": evidence_candidate["source_id"],
                "cache_artifact_id": evidence_candidate["cache_artifact_id"],
                "source_url": evidence_candidate["source_url"],
                "source_location": evidence_candidate["source_location"],
                "excerpt_text": evidence_candidate["excerpt_text"],
                "proposed_claim_type": "source-explicit process-related",
                "proposed_claim_statement": "Source states housing has process wording.",
                "proposed_target_object_hint": "housing",
                "proposed_target_field_or_relation": "source_explicit_process_related_information",
                "proposed_claim_value": "housing has process wording",
                "evidence_candidate_refs": [evidence_candidate["candidate_id"]],
                "evidence_object_required": True,
                "claim_required_validation": True,
                "review_required": True,
                "conversion_required": True,
                "candidate_status": "candidate",
                "risk_flags": ["process_boundary"],
                "notes": "manual test candidate",
            }
            claim_packet = build_web_claim_candidate_packet(temp_dir, evidence_packet, [manual_candidate], packet_id=CLAIM_PACKET_ID)

            self.assertFalse(validate_web_claim_candidate_packet(temp_dir, claim_packet)["passed"])

    def test_write_packet_creates_audit_and_no_downstream_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_evidence_packet(temp_dir)
            before = snapshot_boundary_dirs(temp_dir)

            packet = generate_claim_candidates_from_evidence_candidates(temp_dir, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
            created = write_web_claim_candidate_packet(temp_dir, packet)

            self.assertEqual(CLAIM_PACKET_ID, created["object_id"])
            self.assertTrue(Path(temp_dir, f"stores/lifecycle/{CLAIM_PACKET_ID}.json").is_file())
            self.assertEqual(before, snapshot_boundary_dirs(temp_dir))
            self.assertTrue(any(event["event"] == "web_claim_candidate_packet_created" for event in list_audit_events(temp_dir)))
            self.assertEqual(CLAIM_PACKET_ID, list_web_claim_candidate_packets(temp_dir)[0]["object_id"])

    def test_claim_candidate_check_writes_reports(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)

            report = run_web_claim_candidate_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertTrue(Path(temp_dir, "views/web_claim_candidate_report.json").is_file())
            self.assertTrue(Path(temp_dir, "views/web_claim_candidate_report.md").is_file())
            self.assertTrue(any(event["event"] == "web_claim_candidate_check_run" for event in list_audit_events(temp_dir)))

    def test_validation_and_web_checks_pass_on_clean_claim_candidate_root(self):
        with TemporaryDirectory() as temp_dir:
            prepare_minimal_root(temp_dir)
            create_claim_packet(temp_dir)

            self.assertTrue(run_web_claim_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_evidence_candidate_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_qualification_check(temp_dir)["passed"])
            self.assertTrue(run_web_cache_provenance_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_candidate_intake_check(temp_dir)["passed"])
            self.assertTrue(run_web_source_registry_adapter_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_planning_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])

    def test_no_network_call_patterns_are_introduced(self):
        self.assertTrue(check_no_web_runtime_enabled(REPO_ROOT)["passed"])

    def test_existing_mvp_baseline_checks_still_pass_with_claim_candidate_packet(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            create_claim_packet(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_fixture_suite(temp_dir)["passed"])
            self.assertTrue(run_multi_fixture_e2e_suite(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
