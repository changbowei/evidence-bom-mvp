import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import (
    BOM_ITEM_ID,
    CLAIM_ID,
    EVIDENCE_ID,
    GAP_ID,
    SOURCE_ID,
    UNKNOWN_ID,
    run_test_device_001,
)
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def read_text(root, relative_path):
    return (Path(root) / relative_path).read_text(encoding="utf-8", errors="replace")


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


class RunTestDevice001Tests(unittest.TestCase):
    def test_end_to_end_runner_creates_required_outputs(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_001(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertTrue((Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "claim" / f"{CLAIM_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "bom" / f"{BOM_ITEM_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "unknown_gap" / f"{UNKNOWN_ID}.json").is_file())
            self.assertTrue((Path(temp_dir) / "stores" / "unknown_gap" / f"{GAP_ID}.json").is_file())

    def test_end_to_end_runner_creates_extracted_artifact(self):
        with TemporaryDirectory() as temp_dir:
            report = run_test_device_001(temp_dir)

            self.assertTrue((Path(temp_dir) / "extracted" / f"{report['artifact_id']}.json").is_file())
            self.assertTrue((Path(temp_dir) / "extracted" / f"{report['artifact_id']}.txt").is_file())

    def test_claim_is_qualified(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            claim = read_json(temp_dir, f"stores/claim/{CLAIM_ID}.json")

            self.assertEqual("qualified", claim["status"])
            self.assertEqual([EVIDENCE_ID], claim["supporting_evidence"])

    def test_bom_item_has_supporting_claims_and_material_unknown(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")

            self.assertEqual([CLAIM_ID], item["supporting_claims"])
            self.assertIn("material_unknown", item)
            self.assertEqual("not found", item["material_unknown"]["unknown_reason"])

    def test_unknown_value_and_gap_report_are_created(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            unknown = read_json(temp_dir, f"stores/unknown_gap/{UNKNOWN_ID}.json")
            gap = read_json(temp_dir, f"stores/unknown_gap/{GAP_ID}.json")

            self.assertEqual("Unknown Value", unknown["object_type"])
            self.assertEqual("not found", unknown["unknown_reason"])
            self.assertEqual("Gap Report", gap["object_type"])
            self.assertEqual(UNKNOWN_ID, gap["related_unknown"])

    def test_views_expected_checks_audit_replay_and_readiness_are_generated(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "evidence_bom_view.md").is_file())
            expected = read_json(temp_dir, "views/expected_checks_report.json")
            replay = read_json(temp_dir, "views/audit_replay_report.json")
            readiness = read_json(temp_dir, "views/readiness_report.json")

            self.assertTrue(expected["passed"])
            self.assertTrue(replay["passed"])
            self.assertEqual("ready_with_limitations", readiness["status"])

    def test_runner_preserves_process_boundary(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            output_text = scanned_output_text(temp_dir)

            self.assertNotIn("selected_process", output_text)
            self.assertNotIn("manufacturing_feasibility", output_text)
            self.assertNotIn("ProcessClaim", output_text)
            self.assertNotIn("ManufacturingProcessEntity", output_text)

    def test_policy_validator_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_evidence_bom_view_has_fixture_item(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            view = read_text(temp_dir, "views/evidence_bom_view.md")

            self.assertIn(BOM_ITEM_ID, view)
            self.assertIn(CLAIM_ID, view)
            self.assertIn("not found", view)

    def test_runner_reuses_existing_fixture_objects(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)
            object_paths = [
                f"stores/source/{SOURCE_ID}.json",
                f"stores/evidence/{EVIDENCE_ID}.json",
                f"stores/claim/{CLAIM_ID}.json",
                f"stores/bom/{BOM_ITEM_ID}.json",
                f"stores/unknown_gap/{UNKNOWN_ID}.json",
                f"stores/unknown_gap/{GAP_ID}.json",
            ]
            before = {path: read_text(temp_dir, path) for path in object_paths}

            report = run_test_device_001(temp_dir)
            after = {path: read_text(temp_dir, path) for path in object_paths}

            self.assertEqual("ready_with_limitations", report["status"])
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
