import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.expected_checks_runner import run_expected_checks
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_005_bad_source_exclusion import (
    CLAIM_PREFIX,
    BOM_PREFIX,
    EVIDENCE_PREFIX,
    SOURCE_ID,
    run_test_device_005_bad_source_exclusion,
)
from scripts.source_registry import can_source_produce_evidence
from scripts.text_extractor import list_extracted_artifacts, read_extracted_artifact
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def scanned_output_text(root):
    chunks = []
    for target in ("stores", "views"):
        target_path = Path(root) / target
        if not target_path.exists():
            continue
        for path in sorted(target_path.rglob("*")):
            if path.is_file():
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks)


def matching_store_ids(root, store_name, prefix):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return []
    return sorted(path.stem for path in store_dir.glob(f"{prefix}*.json") if path.is_file())


class RunTestDevice005BadSourceExclusionTests(unittest.TestCase):
    def test_end_to_end_runner_creates_excluded_source(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").is_file())
            source = read_json(temp_dir, f"stores/source/{SOURCE_ID}.json")
            self.assertEqual("Source", source["object_type"])
            self.assertEqual("excluded", source["status"])

    def test_source_reason_mentions_wrong_target_or_excluded(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            source = read_json(temp_dir, f"stores/source/{SOURCE_ID}.json")
            combined = f"{source.get('qualification_reason', '')} {source.get('source_quality_note', '')}".lower()

            self.assertTrue("wrong-target" in combined or "excluded" in combined)
            self.assertNotEqual("universal", source.get("applicability"))

    def test_excluded_source_cannot_produce_evidence(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertFalse(can_source_produce_evidence(temp_dir, SOURCE_ID))

    def test_excluded_source_does_not_create_extracted_artifact(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertTrue(report["extraction_blocked"])
            artifact_ids = [
                artifact_id
                for artifact_id in list_extracted_artifacts(temp_dir)
                if read_extracted_artifact(temp_dir, artifact_id).get("source_id") == SOURCE_ID
            ]
            self.assertEqual([], artifact_ids)

    def test_excluded_source_does_not_create_evidence_claim_or_bom(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertEqual([], report["created_fixture_evidence"])
            self.assertEqual([], report["created_fixture_claims"])
            self.assertEqual([], report["created_fixture_bom_items"])
            self.assertEqual([], matching_store_ids(temp_dir, "evidence", EVIDENCE_PREFIX))
            self.assertEqual([], matching_store_ids(temp_dir, "claim", CLAIM_PREFIX))
            self.assertEqual([], matching_store_ids(temp_dir, "bom", BOM_PREFIX))

    def test_runner_preserves_process_and_score_boundaries(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            output_text = scanned_output_text(temp_dir)

            self.assertNotIn("selected_process", output_text)
            self.assertNotIn("manufacturing_feasibility", output_text)
            self.assertNotIn("reliability_score", output_text)

    def test_expected_checks_audit_replay_readiness_suite_and_closure_pass(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_005_bad_source_exclusion(temp_dir)

            expected = read_json(temp_dir, "views/expected_checks_report.json")
            replay = read_json(temp_dir, "views/audit_replay_report.json")
            readiness = read_json(temp_dir, "views/readiness_report.json")

            self.assertTrue(expected["passed"])
            self.assertTrue(replay["passed"])
            self.assertEqual("ready_with_limitations", readiness["status"])
            self.assertTrue(report["fixture_suite"]["passed"])
            self.assertTrue(report["test_device_001_closure"]["passed"])

    def test_expected_checks_can_be_rerun_for_fixture_005(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            report = run_expected_checks(temp_dir, "test_device_005_bad_source_exclusion")

            self.assertTrue(report["passed"])
            self.assertEqual(0, report["failure_count"])

    def test_fixture_suite_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            report = run_fixture_suite(temp_dir)

            self.assertTrue(report["passed"])

    def test_test_device_001_mvp_closure_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            report = run_mvp_closure_check(temp_dir, "test_device_001")

            self.assertTrue(report["passed"])

    def test_policy_validator_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_005_bad_source_exclusion(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
