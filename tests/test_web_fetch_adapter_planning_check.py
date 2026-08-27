import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter_planning_check import (
    check_no_live_network_patterns,
    run_web_fetch_adapter_planning_check,
)
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPO_ROOT = Path(__file__).resolve().parents[1]

VALID_FETCH_DOC = """
# Valid Fetch Planning

Future fetch is disabled by default. Future fetch is an explicit operator
action. No environment variable should silently enable fetch behavior.
Fetch creates cache artifact only. Fetched content is not Evidence. Fetched
content is untrusted Source content. Prompt injection risk must be handled.
No Claim creation happens during fetch. No BOM creation happens during fetch.
No automatic search occurs during fetch. Release checks must not fetch. No tests should
require live internet. Future adapter has dry-run behavior and mocked-fetch
tests.

Required provenance metadata includes source_id, source_url, requested_at,
fetched_at, fetch_method, operator_id, response_status, final_url,
redirect_chain, content_type, content_sha256, content_length,
cache_artifact_id, cache_path, capture_notes, fetch_warnings,
provenance_status, evidence_status: not_evidence, and extraction_status:
not_extracted.

Fetch metadata is not Evidence. URL is not Evidence. Snippet is not Evidence.
"""


def prepare_fetch_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies", "scripts"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def write_valid_fetch_docs(root):
    docs_dir = Path(root) / "docs"
    for name in (
        "web_fetch_adapter_plan.md",
        "web_fetch_safety_boundaries.md",
        "web_fetch_provenance_requirements.md",
        "web_fetch_disabled_by_default_policy.md",
    ):
        (docs_dir / name).write_text(VALID_FETCH_DOC, encoding="utf-8")


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def snapshot_store(root, store_name):
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return {}
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(store_dir.glob("*.json"))}


def passed_baseline(*_args, **_kwargs):
    return {
        "status": "passed",
        "passed": True,
        "check_group": "baseline_checks",
        "checks": [{"check_name": "patched_baseline", "status": "passed", "passed": True, "message": "patched", "path": ""}],
        "blocking_issues": [],
    }


class WebFetchAdapterPlanningCheckTests(unittest.TestCase):
    def test_required_fetch_planning_docs_exist(self):
        for relative_path in (
            "docs/web_fetch_adapter_plan.md",
            "docs/web_fetch_safety_boundaries.md",
            "docs/web_fetch_provenance_requirements.md",
            "docs/web_fetch_disabled_by_default_policy.md",
        ):
            self.assertTrue((REPO_ROOT / relative_path).is_file())

    def test_planning_checker_creates_json_and_markdown_report(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)

            report = run_web_fetch_adapter_planning_check(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("disabled_by_default_web_fetch_adapter", report["planning_stage"])
            self.assertTrue((Path(temp_dir) / "views/web_fetch_adapter_planning_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_fetch_adapter_planning_report.md").is_file())
            written = read_json(temp_dir, "views/web_fetch_adapter_planning_report.json")
            self.assertEqual("passed", written["status"])

    def test_checker_passes_for_valid_docs(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            write_valid_fetch_docs(temp_dir)
            with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                report = run_web_fetch_adapter_planning_check(temp_dir)
            self.assertTrue(report["passed"])

    def test_checker_fails_if_docs_omit_disabled_by_default(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            write_valid_fetch_docs(temp_dir)
            for path in (Path(temp_dir) / "docs").glob("web_fetch_*.md"):
                path.write_text(path.read_text(encoding="utf-8").replace("disabled by default", "available by explicit policy"), encoding="utf-8")
            with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                report = run_web_fetch_adapter_planning_check(temp_dir)
            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_imply_fetch_creates_evidence_claims_or_bom(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            write_valid_fetch_docs(temp_dir)
            (Path(temp_dir) / "docs/web_fetch_adapter_plan.md").write_text(
                VALID_FETCH_DOC + "\nFetch creates Evidence. Fetch creates Claims. Fetch creates BOM.\n",
                encoding="utf-8",
            )
            with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                report = run_web_fetch_adapter_planning_check(temp_dir)
            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_omit_prompt_injection_risk(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            write_valid_fetch_docs(temp_dir)
            for path in (Path(temp_dir) / "docs").glob("web_fetch_*.md"):
                path.write_text(path.read_text(encoding="utf-8").replace("Prompt injection risk", "Content risk"), encoding="utf-8")
            with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                report = run_web_fetch_adapter_planning_check(temp_dir)
            self.assertFalse(report["passed"])

    def test_checker_fails_if_docs_omit_provenance_metadata(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            write_valid_fetch_docs(temp_dir)
            for path in (Path(temp_dir) / "docs").glob("web_fetch_*.md"):
                path.write_text(path.read_text(encoding="utf-8").replace("content_sha256", "content hash"), encoding="utf-8")
            with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                report = run_web_fetch_adapter_planning_check(temp_dir)
            self.assertFalse(report["passed"])

    def test_checker_fails_if_network_patterns_appear_in_scripts(self):
        markers = (
            "requests.get",
            "urllib.request.urlopen",
            "httpx",
            "aiohttp",
            "subprocess curl",
            "subprocess wget",
            "OPENAI_API_KEY",
        )
        for marker in markers:
            with self.subTest(marker=marker), TemporaryDirectory() as temp_dir:
                prepare_fetch_root(temp_dir)
                write_valid_fetch_docs(temp_dir)
                (Path(temp_dir) / "scripts/bad_fetch_marker.py").write_text(marker, encoding="utf-8")
                with patch("scripts.web_fetch_adapter_planning_check.check_existing_v0_2_baseline", passed_baseline):
                    report = run_web_fetch_adapter_planning_check(temp_dir)
                self.assertFalse(report["passed"])

    def test_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            before = {event["object_id"] for event in list_audit_events(temp_dir)}

            run_web_fetch_adapter_planning_check(temp_dir)

            after_events = list_audit_events(temp_dir)
            after = {event["object_id"] for event in after_events}
            self.assertTrue(before.issubset(after))
            self.assertTrue(any(event.get("event") == "web_fetch_adapter_planning_check_run" for event in after_events))

    def test_checker_does_not_create_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            before = {
                store_name: snapshot_store(temp_dir, store_name)
                for store_name in ("source", "evidence", "claim", "bom", "review")
            }

            run_web_fetch_adapter_planning_check(temp_dir)

            after = {
                store_name: snapshot_store(temp_dir, store_name)
                for store_name in ("source", "evidence", "claim", "bom", "review")
            }
            self.assertEqual(before, after)

    def test_check_profiles_fast_web_acceptance_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_acceptance_checks(temp_dir)["passed"])

    def test_web_v0_2_release_check_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            self.assertTrue(run_web_v0_2_release_check(temp_dir, include_baseline=False)["passed"])

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            self.assertTrue(run_validators(temp_dir)["passed"])

    def test_audit_replay_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            prepare_fetch_root(temp_dir)
            self.assertTrue(replay_audit(temp_dir)["passed"])

    def test_current_scripts_have_no_live_network_patterns(self):
        self.assertTrue(check_no_live_network_patterns(REPO_ROOT)["passed"])


if __name__ == "__main__":
    unittest.main()
