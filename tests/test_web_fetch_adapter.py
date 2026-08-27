import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import (
    build_mock_fetch_request,
    execute_mock_fetch,
    get_fetch_adapter_config,
    list_mock_fetch_results,
    run_web_fetch_adapter_check,
    validate_fetch_adapter_disabled_by_default,
    validate_mock_fetch_request,
)
from scripts.web_fetch_adapter_planning_check import run_web_fetch_adapter_planning_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "source_web_mock_001"
ARTIFACT_ID = "web_cache_artifact_source_web_mock_001_mock_000001"


def prepare_adapter_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def write_registered_web_source(root, *, source_id=SOURCE_ID, source_type="webpage", source_origin="web_source_candidate"):
    source = {
        "object_type": "Source",
        "object_id": source_id,
        "status": "candidate",
        "source_identity": source_id,
        "file_reference": f"sources/{source_id}.txt",
        "source_type": source_type,
        "source_origin": source_origin,
        "source_context": "registered web source metadata only; body not fetched",
        "target_device_context": "mock device",
        "applicability": "unknown",
        "source_quality_note": "Mock registered web Source for Step 44 tests.",
        "qualification_reason": "",
        "source_id": source_id,
        "source_url": "https://example.invalid/mock-source",
        "source_title": "Mock Source",
        "discovery_snippet": "Snippet metadata only.",
        "search_query": "mock source",
        "candidate_packet_id": "web_source_candidate_packet_mock_001",
        "candidate_id": "web_source_candidate_mock_001",
        "qualification_status": "pending",
        "cache_status": "not_cached",
        "extraction_status": "not_extracted",
        "evidence_eligible": False,
        "applicability_hint": "unknown",
        "authority_hint": "unknown",
        "risk_flags": [],
        "notes": "Test registered web Source.",
        "audit_events": [],
    }
    write_json(root, f"stores/source/{source_id}.json", source)
    return source


def write_mock_input_file(root):
    path = Path(root) / "fixtures" / "mock_fetch_input.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("The mock page states the housing material is ABS.\n", encoding="utf-8")
    return path


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def store_snapshot(root, relative_path):
    path = Path(root) / relative_path
    if not path.exists():
        return {}
    return {item.relative_to(path).as_posix(): item.read_text(encoding="utf-8", errors="replace") for item in sorted(path.rglob("*.json"))}


class WebFetchAdapterTests(unittest.TestCase):
    def test_adapter_config_defaults_to_live_fetch_disabled(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            config = get_fetch_adapter_config(temp_dir)
            validation = validate_fetch_adapter_disabled_by_default(temp_dir)

            self.assertFalse(config["adapter_enabled"])
            self.assertFalse(config["live_fetch_enabled"])
            self.assertFalse(config["network_access_allowed"])
            self.assertTrue(config["mock_fetch_enabled"])
            self.assertTrue(validation["passed"])

    def test_adapter_check_report_json_and_markdown_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)

            report = run_web_fetch_adapter_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertFalse(report["live_fetch_enabled"])
            self.assertFalse(report["network_access_allowed"])
            self.assertTrue((Path(temp_dir) / "views/web_fetch_adapter_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_fetch_adapter_report.md").is_file())
            written = read_json(temp_dir, "views/web_fetch_adapter_report.json")
            self.assertEqual("passed", written["status"])

    def test_mock_fetch_request_can_be_built_for_registered_web_source(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            write_registered_web_source(temp_dir)
            input_file = write_mock_input_file(temp_dir)

            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)

            self.assertEqual("Mock Web Fetch Request", request["object_type"])
            self.assertFalse(request["live_fetch"])
            self.assertFalse(request["network_access"])
            self.assertFalse(request["evidence_creation_allowed"])
            self.assertFalse(request["claim_creation_allowed"])
            self.assertFalse(request["bom_creation_allowed"])
            self.assertEqual("mock_file", request["mode"])

    def test_mock_fetch_fails_for_missing_source_non_web_source_and_missing_input(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            input_file = write_mock_input_file(temp_dir)
            missing_request = {
                "object_type": "Mock Web Fetch Request",
                "request_id": "mock_web_fetch_request_missing",
                "source_id": "source_web_missing",
                "source_url": "https://example.invalid/missing",
                "mock_input_file": input_file.as_posix(),
                "requested_at": "2026-01-01T00:00:00+00:00",
                "requested_by": "operator",
                "mode": "mock_file",
                "live_fetch": False,
                "network_access": False,
                "cache_only": True,
                "evidence_creation_allowed": False,
                "claim_creation_allowed": False,
                "bom_creation_allowed": False,
            }
            self.assertFalse(validate_mock_fetch_request(temp_dir, missing_request)["passed"])

            write_registered_web_source(temp_dir, source_type="pdf")
            non_web = build_mock_fetch_request
            with self.assertRaises(Exception):
                non_web(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)

            write_registered_web_source(temp_dir, source_type="webpage")
            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
            request["mock_input_file"] = str(Path(temp_dir) / "missing.txt")
            self.assertFalse(validate_mock_fetch_request(temp_dir, request)["passed"])

    def test_mock_fetch_creates_cache_artifact_and_updates_source_only(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            write_registered_web_source(temp_dir)
            input_file = write_mock_input_file(temp_dir)
            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
            before_evidence = store_snapshot(temp_dir, "stores/evidence")
            before_claim = store_snapshot(temp_dir, "stores/claim")
            before_bom = store_snapshot(temp_dir, "stores/bom")
            before_extracted = sorted(item.name for item in (Path(temp_dir) / "extracted").glob("*"))

            result = execute_mock_fetch(temp_dir, request)

            self.assertTrue(result["passed"])
            self.assertTrue((Path(temp_dir) / f"sources/web_cache/{ARTIFACT_ID}.txt").is_file())
            self.assertTrue((Path(temp_dir) / f"sources/web_cache/{ARTIFACT_ID}.json").is_file())
            source = read_json(temp_dir, f"stores/source/{SOURCE_ID}.json")
            self.assertEqual("cached", source["cache_status"])
            self.assertEqual("captured", source["provenance_status"])
            self.assertEqual(ARTIFACT_ID, source["latest_cache_artifact"])
            self.assertFalse(source["evidence_eligible"])
            self.assertEqual(before_evidence, store_snapshot(temp_dir, "stores/evidence"))
            self.assertEqual(before_claim, store_snapshot(temp_dir, "stores/claim"))
            self.assertEqual(before_bom, store_snapshot(temp_dir, "stores/bom"))
            self.assertEqual(before_extracted, sorted(item.name for item in (Path(temp_dir) / "extracted").glob("*")))

    def test_request_validation_rejects_live_network_and_downstream_creation_flags(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            write_registered_web_source(temp_dir)
            input_file = write_mock_input_file(temp_dir)
            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
            for field in ("live_fetch", "network_access", "evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
                modified = dict(request)
                modified[field] = True
                self.assertFalse(validate_mock_fetch_request(temp_dir, modified)["passed"], field)

    def test_request_validation_rejects_truth_and_boundary_fields(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            write_registered_web_source(temp_dir)
            input_file = write_mock_input_file(temp_dir)
            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
            request["source_of_truth"] = True
            self.assertFalse(validate_mock_fetch_request(temp_dir, request)["passed"])
            for field in ("selected_process", "manufacturing_feasibility", "reliability_score"):
                modified = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
                modified[field] = "not allowed"
                self.assertFalse(validate_mock_fetch_request(temp_dir, modified)["passed"], field)

    def test_list_mock_results_returns_mock_artifact(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            write_registered_web_source(temp_dir)
            input_file = write_mock_input_file(temp_dir)
            request = build_mock_fetch_request(temp_dir, SOURCE_ID, input_file, artifact_id=ARTIFACT_ID)
            execute_mock_fetch(temp_dir, request)

            results = list_mock_fetch_results(temp_dir)

            self.assertTrue(any(item["artifact_id"] == ARTIFACT_ID for item in results))

    def test_no_live_network_patterns_are_introduced(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            report = run_web_fetch_adapter_check(temp_dir)
            self.assertTrue(report["passed"])
            self.assertFalse(report["runtime_checks"][0].get("affected_paths", []))

    def test_planning_release_profiles_policy_validation_and_audit_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_adapter_root(temp_dir)
            self.assertTrue(run_web_fetch_adapter_planning_check(temp_dir)["passed"])
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
