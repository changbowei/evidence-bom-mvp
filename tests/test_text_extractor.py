from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import (
    TextExtractionError,
    extract_text,
    list_extracted_artifacts,
    read_extracted_artifact,
)
from scripts.validation_runner import run_validators


def register_source(root, status="qualified", suffix=".txt", content="source text"):
    raw = Path(root) / f"raw_source{suffix}"
    if suffix == ".bin":
        raw.write_bytes(b"\x00\x01\x02")
    else:
        raw.write_text(content, encoding="utf-8")
    source = add_source(
        root=root,
        source_id="source_001",
        file_path=raw,
        source_type="manual",
        target_device_context="test device",
    )
    if status != "candidate":
        source = qualify_source(root, "source_001", status, f"set {status}")
    return source


class TextExtractorTests(unittest.TestCase):
    def test_qualified_source_can_produce_extracted_text_artifact(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            artifact = extract_text(temp_dir, "source_001")

        self.assertEqual(artifact["extraction_status"], "succeeded")

    def test_limited_source_can_produce_extracted_text_artifact(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "limited")
            artifact = extract_text(temp_dir, "source_001")

        self.assertEqual(artifact["created_from_source_status"], "limited")
        self.assertEqual(artifact["extraction_status"], "succeeded")

    def test_candidate_source_cannot_produce_extracted_text_artifact(self):
        self.assert_blocked_status("candidate")

    def test_excluded_source_cannot_produce_extracted_text_artifact(self):
        self.assert_blocked_status("excluded")

    def test_review_required_source_cannot_produce_extracted_text_artifact(self):
        self.assert_blocked_status("review_required")

    def test_superseded_source_cannot_produce_extracted_text_artifact(self):
        self.assert_blocked_status("superseded")

    def test_extracted_metadata_links_to_source(self):
        with TemporaryDirectory() as temp_dir:
            source = register_source(temp_dir, "qualified")
            artifact = extract_text(temp_dir, "source_001")

        self.assertEqual(artifact["source_id"], "source_001")
        self.assertEqual(artifact["source_reference"], source["file_reference"])
        self.assertEqual(artifact["artifact_type"], "extracted_text")

    def test_extracted_text_file_is_created_for_txt_source(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified", ".txt", "hello source")
            artifact = extract_text(temp_dir, "source_001")
            content_path = Path(temp_dir) / artifact["content_file"]

            self.assertTrue(content_path.is_file())
            self.assertEqual(content_path.read_text(encoding="utf-8"), "hello source")

    def test_extracted_artifact_is_not_stored_under_evidence_store(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            artifact = extract_text(temp_dir, "source_001")

            self.assertFalse((Path(temp_dir) / "stores" / "evidence").exists())
            self.assertTrue((Path(temp_dir) / "extracted" / f"{artifact['artifact_id']}.json").is_file())

    def test_extracted_artifact_does_not_have_evidence_object_type(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            artifact = extract_text(temp_dir, "source_001")
            read_back = read_extracted_artifact(temp_dir, artifact["artifact_id"])

        self.assertNotEqual(read_back.get("object_type"), "Evidence")

    def test_unsupported_pdf_source_creates_unreadable_artifact_without_parsing(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified", ".pdf", "%PDF placeholder")
            artifact = extract_text(temp_dir, "source_001")
            content_path = Path(temp_dir) / artifact["content_file"]
            extracted_content = content_path.read_text(encoding="utf-8")

        self.assertEqual(artifact["extraction_status"], "unreadable")
        self.assertIn("not implemented", artifact["limitation"])
        self.assertEqual(extracted_content, "")

    def test_unsupported_binary_source_creates_unreadable_artifact_without_parsing(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified", ".bin")
            artifact = extract_text(temp_dir, "source_001")

        self.assertEqual(artifact["extraction_status"], "unreadable")
        self.assertIn("not implemented", artifact["limitation"])

    def test_successful_extraction_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            extract_text(temp_dir, "source_001")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "text_extraction_created")
        self.assertEqual(events[-1]["audited_object_type"], "Extracted Artifact")

    def test_blocked_extraction_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "excluded")
            with self.assertRaises(TextExtractionError):
                extract_text(temp_dir, "source_001")
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "text_extraction_blocked")
        self.assertEqual(events[-1]["audited_object_type"], "Source")

    def test_policy_validator_still_passes_after_extraction(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            extract_text(temp_dir, "source_001")
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes_after_extraction(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            extract_text(temp_dir, "source_001")
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])

    def test_list_extracted_artifacts(self):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, "qualified")
            artifact = extract_text(temp_dir, "source_001")

            self.assertEqual(list_extracted_artifacts(temp_dir), [artifact["artifact_id"]])

    def assert_blocked_status(self, status):
        with TemporaryDirectory() as temp_dir:
            register_source(temp_dir, status)
            with self.assertRaises(TextExtractionError):
                extract_text(temp_dir, "source_001")


if __name__ == "__main__":
    unittest.main()
