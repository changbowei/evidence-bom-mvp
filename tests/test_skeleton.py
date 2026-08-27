from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


REQUIRED_DIRECTORIES = [
    "sources",
    "extracted",
    "stores/source",
    "stores/evidence",
    "stores/claim",
    "stores/bom",
    "stores/conflict",
    "stores/unknown_gap",
    "stores/review",
    "stores/lifecycle",
    "stores/audit",
    "policies",
    "views",
    "fixtures/test_device_001",
    "tests",
    "scripts",
    "cli",
    "docs",
]

FORBIDDEN_POLICY_TERMS = [
    "selected_process",
    "recommended_process",
    "manufacturing_feasibility",
    "reliability_score",
    "source_as_evidence",
    "evidence_as_claim",
    "claim_as_bom_item",
    "blank_unknown",
    "ProcessClaim",
    "ProcessEvidence",
    "ManufacturingProcessEntity",
    "Process Inference Agent",
    "process_selection",
    "process_recommendation",
    "final_truth",
    "single BOM table source of truth",
    "one-shot prompt-to-BOM",
    "audit as debug log",
]


class RepositorySkeletonTests(unittest.TestCase):
    def test_required_directories_exist(self):
        for directory in REQUIRED_DIRECTORIES:
            with self.subTest(directory=directory):
                self.assertTrue((REPO_ROOT / directory).is_dir())

    def test_authoritative_design_files_exist(self):
        for file_path in [
            "AGENTS.md",
            "docs/design/CODING_GUARDRAILS.md",
            "docs/design/I3_BUILD_PLAN.md",
        ]:
            with self.subTest(file_path=file_path):
                self.assertTrue((REPO_ROOT / file_path).is_file())

    def test_core_object_stores_are_separate(self):
        store_paths = {
            "source": REPO_ROOT / "stores/source",
            "evidence": REPO_ROOT / "stores/evidence",
            "claim": REPO_ROOT / "stores/claim",
            "bom": REPO_ROOT / "stores/bom",
        }
        self.assertEqual(len(set(store_paths.values())), len(store_paths))
        for name, path in store_paths.items():
            with self.subTest(store=name):
                self.assertTrue(path.is_dir())

    def test_forbidden_policy_terms_are_listed(self):
        policy_text = (REPO_ROOT / "policies/forbidden_terms.md").read_text()
        for term in FORBIDDEN_POLICY_TERMS:
            with self.subTest(term=term):
                self.assertIn(term, policy_text)

    def test_generated_bom_table_is_not_source_of_truth(self):
        views_readme = (REPO_ROOT / "views/README.md").read_text().lower()
        self.assertIn("generated", views_readme)
        self.assertIn("never source of truth", views_readme)
        self.assertIn("source_of_truth: false", views_readme)
        for view_file in (REPO_ROOT / "views").glob("*"):
            if view_file.is_file():
                with self.subTest(view_file=view_file.name):
                    self.assertNotIn(
                        "source_of_truth: true",
                        view_file.read_text().lower(),
                    )


if __name__ == "__main__":
    unittest.main()
