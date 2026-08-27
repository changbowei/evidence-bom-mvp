from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.policy_validator import load_forbidden_terms, scan_forbidden_patterns


REPO_ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = REPO_ROOT / "policies/forbidden_terms.md"


class PolicyValidatorTests(unittest.TestCase):
    def test_forbidden_terms_load_from_policy_file(self):
        terms = load_forbidden_terms(POLICY_PATH)

        self.assertIn("selected_process", terms)
        self.assertIn("recommended_process", terms)
        self.assertIn("manufacturing_feasibility", terms)
        self.assertIn("reliability_score", terms)

    def test_scanner_passes_on_clean_temporary_directory(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "stores").mkdir()
            (root / "views").mkdir()
            (root / "stores" / "source").mkdir()
            (root / "stores" / "source" / "source_001.md").write_text(
                "object_type: Source\nstatus: candidate\n",
                encoding="utf-8",
            )

            report = scan_forbidden_patterns(root, terms=["selected_process"])

        self.assertTrue(report["passed"])
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["violation_count"], 0)
        self.assertEqual(report["violations"], [])

    def test_scanner_fails_on_forbidden_term_in_store_file(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "stores" / "bom").mkdir(parents=True)
            (root / "stores" / "bom" / "item_001.md").write_text(
                "object_type: BOM Item\nselected_process: casting\n",
                encoding="utf-8",
            )

            report = scan_forbidden_patterns(root, terms=["selected_process"])

        self.assertFalse(report["passed"])
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["violation_count"], 1)

    def test_scanner_ignores_excluded_design_and_policy_files(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "docs" / "design").mkdir(parents=True)
            (root / "policies").mkdir()
            (root / "stores").mkdir()
            (root / "docs" / "design" / "guardrail.md").write_text(
                "selected_process is forbidden here by design.\n",
                encoding="utf-8",
            )
            (root / "policies" / "forbidden_terms.md").write_text(
                "- selected_process\n",
                encoding="utf-8",
            )

            report = scan_forbidden_patterns(
                root,
                terms=["selected_process"],
                targets=["docs", "policies", "stores"],
            )

        self.assertTrue(report["passed"])
        self.assertEqual(report["violation_count"], 0)

    def test_violation_report_includes_required_fields(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "stores" / "bom").mkdir(parents=True)
            (root / "stores" / "bom" / "item_001.md").write_text(
                "object_type: BOM Item\nselected_process: casting\n",
                encoding="utf-8",
            )

            report = scan_forbidden_patterns(root, terms=["selected_process"])

        violation = report["violations"][0]
        self.assertEqual(report["rule_name"], "forbidden_pattern_policy")
        self.assertEqual(violation["path"], "stores/bom/item_001.md")
        self.assertEqual(violation["line_number"], 2)
        self.assertEqual(violation["matched_term"], "selected_process")
        self.assertEqual(violation["severity"], "critical")
        self.assertIs(violation["blocks_release"], True)


if __name__ == "__main__":
    unittest.main()
