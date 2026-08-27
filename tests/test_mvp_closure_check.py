import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import BOM_ITEM_ID, CLAIM_ID, EVIDENCE_ID, GAP_ID, SOURCE_ID, UNKNOWN_ID, run_test_device_001
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prepare_valid_state(root):
    run_test_device_001(root)


def snapshot_knowledge_stores(root):
    snapshot = {}
    for store in ["source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle"]:
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        }
    return snapshot


class MvpClosureCheckTests(unittest.TestCase):
    def test_closure_check_passes_on_valid_fixture_state(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)

            report = run_mvp_closure_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("passed", report["status"])

    def test_missing_source_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "stores" / "source" / f"{SOURCE_ID}.json").unlink()

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_evidence_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "stores" / "evidence" / f"{EVIDENCE_ID}.json").unlink()

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_claim_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "stores" / "claim" / f"{CLAIM_ID}.json").unlink()

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_claim_not_qualified_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            claim = read_json(temp_dir, f"stores/claim/{CLAIM_ID}.json")
            claim["status"] = "candidate"
            write_json(temp_dir, f"stores/claim/{CLAIM_ID}.json", claim)

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_bom_item_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "stores" / "bom" / f"{BOM_ITEM_ID}.json").unlink()

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_bom_item_without_supporting_claim_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            item["supporting_claims"] = []
            write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_material_unknown_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            item.pop("material_unknown", None)
            item["material_field_group"] = {}
            write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_missing_material_gap_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "stores" / "unknown_gap" / f"{GAP_ID}.json").unlink()

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_readiness_status_blocked_fails_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            readiness = read_json(temp_dir, "views/readiness_report.json")
            readiness["status"] = "blocked"
            readiness["passed"] = False
            write_json(temp_dir, "views/readiness_report.json", readiness)

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_readiness_status_ready_with_limitations_passes_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)

            report = run_mvp_closure_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("ready_with_limitations", read_json(temp_dir, "views/readiness_report.json")["status"])

    def test_selected_process_boundary_violation_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            item["selected_process"] = "not allowed"
            write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_view_source_of_truth_true_blocks_closure(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            (Path(temp_dir) / "views" / "evidence_bom_view.md").write_text(
                "generated_view: true\nsource_of_truth: true\ndo_not_edit_as_truth: true\n",
                encoding="utf-8",
            )

            report = run_mvp_closure_check(temp_dir)

            self.assertFalse(report["passed"])

    def test_closure_checker_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            before = snapshot_knowledge_stores(temp_dir)

            run_mvp_closure_check(temp_dir)

            self.assertEqual(before, snapshot_knowledge_stores(temp_dir))

    def test_closure_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            before_count = len(list_audit_events(temp_dir))

            run_mvp_closure_check(temp_dir)

            self.assertEqual(before_count + 1, len(list_audit_events(temp_dir)))

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            run_mvp_closure_check(temp_dir)

            self.assertTrue(scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_valid_state(temp_dir)
            run_mvp_closure_check(temp_dir)

            self.assertTrue(run_validators(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
