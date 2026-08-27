import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fixture_registry import (
    list_fixtures,
    read_fixture_metadata,
    validate_all_fixture_structures,
    validate_fixture_structure,
)
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_test_device_001 import run_test_device_001
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"
NEW_FIXTURES = (
    "test_device_002_material_known",
    "test_device_003_process_boundary",
    "test_device_004_material_conflict",
    "test_device_005_bad_source_exclusion",
)


def fixture_file(fixture_id, relative_path):
    return REPO_ROOT / "fixtures" / fixture_id / relative_path


class FixtureRegistryTests(unittest.TestCase):
    def test_list_fixtures_includes_expected_fixtures(self):
        fixtures = list_fixtures(REPO_ROOT)

        self.assertIn("test_device_001", fixtures)
        self.assertIn("test_device_002_material_known", fixtures)
        self.assertIn("test_device_003_process_boundary", fixtures)
        self.assertIn("test_device_004_material_conflict", fixtures)
        self.assertIn("test_device_005_bad_source_exclusion", fixtures)

    def test_each_new_fixture_has_required_files_and_sources(self):
        for fixture_id in NEW_FIXTURES:
            with self.subTest(fixture_id=fixture_id):
                self.assertTrue(fixture_file(fixture_id, "target.md").is_file())
                self.assertTrue((REPO_ROOT / "fixtures" / fixture_id / "sources").is_dir())
                self.assertTrue(fixture_file(fixture_id, "sources/manual_excerpt.txt").is_file())
                self.assertTrue(fixture_file(fixture_id, "expected_checks.md").is_file())
                self.assertTrue(fixture_file(fixture_id, "expected_negative_checks.md").is_file())
                self.assertTrue(fixture_file(fixture_id, "manual_notes.md").is_file())

    def test_validate_all_fixture_structures_passes(self):
        report = validate_all_fixture_structures(REPO_ROOT)

        self.assertTrue(report["passed"])
        self.assertEqual(0, report["violation_count"])

    def test_fixture_validator_does_not_require_complete_gold_bom(self):
        report = validate_fixture_structure(REPO_ROOT, "test_device_002_material_known")
        metadata = read_fixture_metadata(REPO_ROOT, "test_device_002_material_known")

        self.assertTrue(report["passed"])
        self.assertFalse(report["requires_gold_bom"])
        self.assertFalse(metadata["has_complete_gold_bom"])

    def test_process_boundary_fixture_does_not_require_selected_process(self):
        expected = fixture_file("test_device_003_process_boundary", "expected_checks.md").read_text(encoding="utf-8")

        self.assertNotIn("selected_process", expected)
        self.assertNotIn("selected manufacturing process", expected)

    def test_material_conflict_fixture_mentions_preserving_conflict(self):
        expected = fixture_file("test_device_004_material_conflict", "expected_checks.md").read_text(encoding="utf-8")

        self.assertIn("Conflict object preserves all Conflicting Claims", expected)

    def test_bad_source_fixture_mentions_excluded_source_cannot_produce_evidence(self):
        expected = fixture_file("test_device_005_bad_source_exclusion", "expected_checks.md").read_text(encoding="utf-8")

        self.assertIn("excluded Source cannot produce Evidence", expected)

    def test_policy_validator_still_passes(self):
        report = scan_forbidden_patterns(REPO_ROOT, policy_path=REPO_POLICY)

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        report = run_validators(REPO_ROOT)

        self.assertTrue(report["passed"])

    def test_mvp_closure_check_for_test_device_001_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            run_test_device_001(temp_dir)

            report = run_mvp_closure_check(temp_dir)

            self.assertTrue(report["passed"])

    def test_missing_source_file_fails_structure_validation(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fixture = root / "fixtures" / "fixture_missing_source"
            (fixture / "sources").mkdir(parents=True)
            for filename in ("target.md", "expected_checks.md", "expected_negative_checks.md", "manual_notes.md"):
                (fixture / filename).write_text("# placeholder\n", encoding="utf-8")

            report = validate_fixture_structure(root, "fixture_missing_source")

            self.assertFalse(report["passed"])


if __name__ == "__main__":
    unittest.main()
