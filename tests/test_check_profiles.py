import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import check_profiles
from scripts.audit_recorder import list_audit_events
from scripts.check_profiles import (
    build_check_profile_report,
    collect_check_runtime_estimate,
    run_acceptance_checks,
    run_fast_checks,
    run_release_checks,
    run_runtime_summary,
    run_web_checks,
    write_check_profile_report,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_web_device_001_candidate_conversion import run_web_device_001_candidate_conversion
from scripts.validation_runner import run_validators
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_profile_root(root):
    root_path = Path(root)
    for file_name in ("README.md",):
        shutil.copy2(REPO_ROOT / file_name, root_path / file_name)
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def snapshot_knowledge_stores(root):
    snapshot = {}
    for store_name in ("source", "evidence", "claim", "bom"):
        store_dir = Path(root) / "stores" / store_name
        snapshot[store_name] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


class CheckProfilesTests(unittest.TestCase):
    def test_check_profiles_module_exists(self):
        self.assertTrue(hasattr(check_profiles, "run_fast_checks"))
        self.assertTrue(hasattr(check_profiles, "run_web_checks"))
        self.assertTrue(hasattr(check_profiles, "run_acceptance_checks"))
        self.assertTrue(hasattr(check_profiles, "run_release_checks"))
        self.assertTrue(hasattr(check_profiles, "run_runtime_summary"))

    def test_fast_profile_returns_structured_result(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            result = run_fast_checks(temp_dir)

            self.assertEqual("fast", result["profile"])
            self.assertIn("status", result)
            self.assertIn("passed", result)
            self.assertTrue(result["passed"])
            self.assertIn("checks", result)

    def test_web_profile_returns_structured_result(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            result = run_web_checks(temp_dir)

            self.assertEqual("web", result["profile"])
            self.assertIn("status", result)
            self.assertIn("passed", result)
            self.assertTrue(result["passed"])
            names = {check["check_name"] for check in result["checks"]}
            self.assertIn("web_candidate_review_application_check", names)
            self.assertIn("web_claim_bom_planning_check", names)

    def test_release_profile_returns_structured_result(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            result = run_release_checks(temp_dir)

            self.assertEqual("release", result["profile"])
            self.assertIn("status", result)
            self.assertIn("passed", result)
            self.assertTrue(result["passed"])
            names = {check["check_name"] for check in result["checks"]}
            self.assertIn("mvp_release_check", names)
            self.assertIn("controlled_web_candidate_conversion_fixture", names)

    def test_acceptance_profile_returns_structured_result(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            result = run_acceptance_checks(temp_dir)

            self.assertEqual("acceptance", result["profile"])
            self.assertTrue(result["passed"])
            names = {check["check_name"] for check in result["checks"]}
            self.assertIn("check_profiles_web", names)
            self.assertIn("web_v0_2_release_check", names)

    def test_runtime_summary_profile_returns_structured_result(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            result = run_runtime_summary(temp_dir)

            self.assertEqual("runtime-summary", result["profile"])
            self.assertTrue(result["passed"])
            self.assertIn("runtime_summary", result)
            self.assertIn("audit_event_count", result["runtime_summary"])

    def test_profile_report_json_and_markdown_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            report = write_check_profile_report(temp_dir, build_check_profile_report(temp_dir))

            self.assertTrue(report["passed"])
            self.assertTrue((Path(temp_dir) / "views/check_profile_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/check_profile_report.md").is_file())
            written = read_json(temp_dir, "views/check_profile_report.json")
            self.assertEqual("fast", written["recommended_daily_profile"])
            self.assertEqual("release", written["recommended_release_profile"])

    def test_runtime_estimate_includes_step_42_profiles(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)

            estimate = collect_check_runtime_estimate(temp_dir)

            profiles = {item["profile"] for item in estimate["profiles"]}
            self.assertEqual({"fast", "web", "acceptance", "release", "runtime-summary"}, profiles)

    def test_documentation_files_and_references_exist(self):
        hygiene_doc = REPO_ROOT / "docs/test_runtime_and_audit_hygiene.md"
        command_reference = (REPO_ROOT / "docs/command_reference.md").read_text(encoding="utf-8")
        usage_guide = (REPO_ROOT / "docs/usage_guide.md").read_text(encoding="utf-8")

        self.assertTrue(hygiene_doc.is_file())
        self.assertIn("scripts.check_profiles fast", command_reference)
        self.assertIn("scripts.check_profiles web", command_reference)
        self.assertIn("scripts.check_profiles acceptance", command_reference)
        self.assertIn("scripts.check_profiles release", command_reference)
        self.assertIn("scripts.check_profiles runtime-summary", command_reference)
        self.assertIn("fast profile", usage_guide.lower())
        self.assertIn("acceptance profile", usage_guide.lower())
        self.assertIn("release checks remain authoritative", usage_guide.lower())

    def test_profiles_do_not_directly_create_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            before = snapshot_knowledge_stores(temp_dir)

            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(write_check_profile_report(temp_dir, build_check_profile_report(temp_dir))["passed"])

            after = snapshot_knowledge_stores(temp_dir)
            self.assertEqual(before, after)

    def test_profile_report_does_not_delete_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            write_check_profile_report(temp_dir, build_check_profile_report(temp_dir))

            after = {event["object_id"] for event in list_audit_events(temp_dir)}
            self.assertTrue(before.issubset(after))
            self.assertGreaterEqual(len(after), len(before))

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_web_review_application_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            self.assertTrue(run_web_candidate_review_application_check(temp_dir)["passed"])

    def test_web_claim_bom_planning_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_profile_root(temp_dir)
            self.assertTrue(run_web_claim_bom_planning_check(temp_dir)["passed"])

    def test_controlled_web_candidate_conversion_fixture_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            result = run_web_device_001_candidate_conversion(temp_dir)

            self.assertTrue(result["passed"])
            self.assertGreater(result["converted_evidence_count"], 0)
            self.assertGreater(result["converted_claim_count"], 0)
            self.assertEqual(0, result["qualified_claim_count"])
            self.assertEqual(0, result["web_bom_object_count"])


if __name__ == "__main__":
    unittest.main()
