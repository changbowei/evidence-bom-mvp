import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import test_runtime_profiler
from scripts.audit_recorder import list_audit_events
from scripts.mvp_release_check import run_mvp_release_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.test_runtime_profiler import (
    collect_test_runtime_summary,
    detect_expensive_test_patterns,
    run_test_runtime_profile,
)
from scripts.validation_runner import run_validators
from scripts.web_manual_e2e_closure import run_web_manual_e2e_closure
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_runtime_root(root):
    root_path = Path(root)
    for file_name in ("README.md",):
        shutil.copy2(REPO_ROOT / file_name, root_path / file_name)
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "tests"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def snapshot_store(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


class TestRuntimeProfilerTests(unittest.TestCase):
    def test_test_runtime_profiler_module_exists(self):
        self.assertTrue(hasattr(test_runtime_profiler, "collect_test_runtime_summary"))
        self.assertTrue(hasattr(test_runtime_profiler, "write_test_runtime_profile_report"))

    def test_runtime_profile_report_json_and_markdown_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)

            report = run_test_runtime_profile(temp_dir)

            self.assertTrue(report["passed"])
            self.assertIn(report["status"], {"passed", "warning"})
            self.assertIn("audit_event_count", report)
            self.assertIn("recommended_daily_commands", report)
            self.assertIn("recommended_step_acceptance_commands", report)
            self.assertIn("recommended_release_commands", report)
            self.assertTrue((Path(temp_dir) / "views/test_runtime_profile_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/test_runtime_profile_report.md").is_file())
            written = read_json(temp_dir, "views/test_runtime_profile_report.json")
            self.assertIn("python -m scripts.check_profiles fast --root .", written["recommended_daily_commands"])
            self.assertIn("python -m scripts.check_profiles acceptance --root .", written["recommended_step_acceptance_commands"])
            self.assertIn("python -m unittest discover -s tests", written["recommended_release_commands"])

    def test_profiler_does_not_run_full_discovery(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            bad_test = Path(temp_dir) / "tests/test_should_not_run.py"
            bad_test.write_text("raise RuntimeError('profiler imported a test file')\n", encoding="utf-8")

            report = collect_test_runtime_summary(temp_dir)

            self.assertTrue(report["passed"])
            self.assertGreaterEqual(report["profile_summary"]["test_file_count"], 1)

    def test_profiler_does_not_delete_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            run_test_runtime_profile(temp_dir)

            after = {event["object_id"] for event in list_audit_events(temp_dir)}
            self.assertTrue(before.issubset(after))
            self.assertGreaterEqual(len(after), len(before))

    def test_profiler_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            before = {
                store_name: snapshot_store(temp_dir, store_name)
                for store_name in ("source", "evidence", "claim", "bom", "review")
            }

            run_test_runtime_profile(temp_dir)

            after = {
                store_name: snapshot_store(temp_dir, store_name)
                for store_name in ("source", "evidence", "claim", "bom", "review")
            }
            self.assertEqual(before, after)

    def test_expensive_pattern_detection_warns_without_failing(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            heavy_test = Path(temp_dir) / "tests/test_heavy_patterns.py"
            heavy_test.write_text(
                "\n".join(
                    [
                        "def test_example():",
                        "    'python -m unittest discover -s tests'",
                        "    'python -m scripts.check_profiles release --root .'",
                        "    run_release_checks(",
                        "    replay_audit(",
                        "    run_mvp_release_check(",
                    ]
                ),
                encoding="utf-8",
            )

            warnings = detect_expensive_test_patterns(temp_dir)
            report = collect_test_runtime_summary(temp_dir)

            self.assertGreaterEqual(len(warnings), 4)
            self.assertTrue(report["passed"])
            self.assertIn(report["status"], {"passed", "warning"})

    def test_docs_reference_runtime_optimization_v2(self):
        self.assertTrue((REPO_ROOT / "docs/test_runtime_optimization_v2.md").is_file())
        command_reference = (REPO_ROOT / "docs/command_reference.md").read_text(encoding="utf-8")
        usage_guide = (REPO_ROOT / "docs/usage_guide.md").read_text(encoding="utf-8")
        self.assertIn("scripts.check_profiles acceptance", command_reference)
        self.assertIn("scripts.test_runtime_profiler profile", command_reference)
        self.assertIn("do not run full discovery repeatedly", usage_guide.lower())

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_web_manual_e2e_closure_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            self.assertTrue(run_web_manual_e2e_closure(temp_dir, include_baseline=False)["passed"])

    def test_web_v0_2_release_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])

    def test_mvp_release_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_runtime_root(temp_dir)
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
