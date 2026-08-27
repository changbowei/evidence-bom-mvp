from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import unittest

from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_release_check import REQUIRED_DOCUMENTS
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.view_generator import generate_views


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_view(root, name):
    return (Path(root) / "views" / name).read_text(encoding="utf-8")


def snapshot_knowledge_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


def copy_release_docs(root):
    for relative_path in REQUIRED_DOCUMENTS:
        source = REPO_ROOT / relative_path
        target = Path(root) / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def table_row(text, object_id):
    for line in text.splitlines():
        if line.startswith("|") and object_id in line:
            return line
    return ""


class EvidenceBomMaterialRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = TemporaryDirectory()
        cls.root = Path(cls.temp_dir.name)
        copy_release_docs(cls.root)
        run_multi_fixture_e2e_suite(cls.root)
        cls.before_generate_snapshot = snapshot_knowledge_stores(cls.root)
        generate_views(cls.root)
        cls.after_generate_snapshot = snapshot_knowledge_stores(cls.root)
        cls.evidence_bom_view = read_view(cls.root, "evidence_bom_view.md")
        cls.material_view = read_view(cls.root, "material_view.md")

        cls.policy_report = scan_forbidden_patterns(
            cls.root,
            policy_path=REPO_ROOT / "policies" / "forbidden_terms.md",
        )
        cls.validation_report = run_validators(cls.root)
        cls.audit_replay_report = replay_audit(cls.root)
        cls.fixture_suite_report = run_fixture_suite(cls.root)
        cls.multi_fixture_report = run_multi_fixture_e2e_suite(cls.root)
        cls.mvp_toolkit_report = run_core_checks(cls.root)
        cls.mvp_release_report = run_mvp_release_check(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_evidence_bom_view_renders_abs_for_fixture_002_material_known(self):
        row = table_row(self.evidence_bom_view, "item_test_device_002_housing")

        self.assertIn("material_known", row)
        self.assertIn("ABS", row)

    def test_evidence_bom_view_renders_abs_for_fixture_003_material_known(self):
        row = table_row(self.evidence_bom_view, "item_test_device_003_housing")

        self.assertIn("material_known", row)
        self.assertIn("ABS", row)

    def test_evidence_bom_view_renders_material_conflict_for_fixture_004(self):
        row = table_row(self.evidence_bom_view, "item_test_device_004_cover")

        self.assertIn("material_conflict", row)
        self.assertIn("conflict_test_device_004_cover_material", row)

    def test_evidence_bom_view_renders_both_conflicting_material_values_for_fixture_004(self):
        row = table_row(self.evidence_bom_view, "item_test_device_004_cover")

        self.assertIn("ABS", row)
        self.assertIn("polycarbonate", row)

    def test_evidence_bom_view_does_not_silently_choose_abs_as_final_material_for_fixture_004(self):
        row = table_row(self.evidence_bom_view, "item_test_device_004_cover")

        self.assertIn("material_conflict", row)
        self.assertNotIn("| ABS |", row)

    def test_evidence_bom_view_does_not_silently_choose_polycarbonate_as_final_material_for_fixture_004(self):
        row = table_row(self.evidence_bom_view, "item_test_device_004_cover")

        self.assertIn("material_conflict", row)
        self.assertNotIn("| polycarbonate |", row)

    def test_evidence_bom_view_includes_material_claim_ids(self):
        self.assertIn("claim_test_device_002_housing_material_abs", self.evidence_bom_view)
        self.assertIn("claim_test_device_004_cover_material_abs", self.evidence_bom_view)
        self.assertIn("claim_test_device_004_cover_material_polycarbonate", self.evidence_bom_view)

    def test_evidence_bom_view_includes_material_evidence_ids(self):
        self.assertIn("evidence_test_device_002_housing_material_abs", self.evidence_bom_view)
        self.assertIn("evidence_test_device_004_cover_material_abs", self.evidence_bom_view)
        self.assertIn("evidence_test_device_004_cover_material_polycarbonate", self.evidence_bom_view)

    def test_evidence_bom_view_preserves_generated_not_source_of_truth_disclaimer(self):
        self.assertIn("generated_view: true", self.evidence_bom_view)
        self.assertIn("source_of_truth: false", self.evidence_bom_view)
        self.assertIn("This is not source of truth.", self.evidence_bom_view)
        self.assertNotIn("source_of_truth: true", self.evidence_bom_view)

    def test_material_view_still_renders_abs(self):
        self.assertIn("ABS", self.material_view)
        self.assertIn("material_known", self.material_view)

    def test_no_source_evidence_claim_bom_object_schemas_are_changed_by_view_generation(self):
        self.assertEqual(self.before_generate_snapshot, self.after_generate_snapshot)

    def test_policy_validator_still_passes(self):
        self.assertTrue(self.policy_report["passed"])

    def test_validation_runner_still_passes(self):
        self.assertTrue(self.validation_report["passed"])

    def test_audit_replay_still_passes(self):
        self.assertTrue(self.audit_replay_report["passed"])

    def test_fixture_suite_still_passes(self):
        self.assertTrue(self.fixture_suite_report["passed"])

    def test_multi_fixture_e2e_suite_still_passes(self):
        self.assertTrue(self.multi_fixture_report["passed"])

    def test_mvp_toolkit_run_checks_still_passes(self):
        self.assertTrue(self.mvp_toolkit_report["passed"])

    def test_mvp_release_check_still_passes(self):
        self.assertTrue(self.mvp_release_report["passed"])


if __name__ == "__main__":
    unittest.main()
