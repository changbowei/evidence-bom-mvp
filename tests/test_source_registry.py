from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import (
    SourceRegistryError,
    add_source,
    can_source_produce_evidence,
    list_sources,
    qualify_source,
    read_source,
)
from scripts.validation_runner import run_validators


def write_raw_source(root, name="manual_source.txt", content="manual source text"):
    path = Path(root) / name
    path.write_text(content, encoding="utf-8")
    return path


def add_basic_source(root, source_id="source_001"):
    raw = write_raw_source(root)
    return add_source(
        root=root,
        source_id=source_id,
        file_path=raw,
        source_type="manual",
        target_device_context="test device",
        applicability="unknown",
    )


class SourceRegistryTests(unittest.TestCase):
    def test_add_source_creates_source_object(self):
        with TemporaryDirectory() as temp_dir:
            created = add_basic_source(temp_dir)
            read_back = read_source(temp_dir, "source_001")
            listed = list_sources(temp_dir)

        self.assertEqual(created["object_type"], "Source")
        self.assertEqual(read_back["object_id"], "source_001")
        self.assertEqual(listed, ["source_001"])

    def test_add_source_copies_raw_source_under_sources(self):
        with TemporaryDirectory() as temp_dir:
            source = add_basic_source(temp_dir)
            copied_path = Path(temp_dir) / source["file_reference"]

            self.assertTrue(copied_path.is_file())
            self.assertTrue(copied_path.as_posix().endswith("sources/source_001.txt"))

    def test_add_source_rejects_missing_file(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(SourceRegistryError):
                add_source(
                    root=temp_dir,
                    source_id="source_001",
                    file_path=Path(temp_dir) / "missing.txt",
                    source_type="manual",
                    target_device_context="test device",
                )

    def test_add_source_rejects_path_traversal_source_id(self):
        with TemporaryDirectory() as temp_dir:
            raw = write_raw_source(temp_dir)
            with self.assertRaises(SourceRegistryError):
                add_source(
                    root=temp_dir,
                    source_id="../source_001",
                    file_path=raw,
                    source_type="manual",
                    target_device_context="test device",
                )

    def test_source_object_has_required_fields(self):
        with TemporaryDirectory() as temp_dir:
            source = add_basic_source(temp_dir)

        for field in [
            "object_type",
            "object_id",
            "status",
            "source_identity",
            "file_reference",
            "source_type",
            "source_origin",
            "source_context",
            "target_device_context",
            "applicability",
            "source_quality_note",
            "qualification_reason",
        ]:
            self.assertIn(field, source)
        self.assertEqual(source["status"], "candidate")

    def test_add_source_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            events = list_audit_events(temp_dir)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["audited_object"], "source_001")
        self.assertEqual(events[0]["audited_object_type"], "Source")

    def test_add_source_remains_validation_compatible(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)

            policy_report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )
            validation_report = run_validators(temp_dir)

        self.assertTrue(policy_report["passed"])
        self.assertTrue(validation_report["passed"])

    def test_qualify_source_can_mark_source_as_qualified(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            updated = qualify_source(
                temp_dir,
                "source_001",
                "qualified",
                "Matches target device",
            )

        self.assertEqual(updated["status"], "qualified")
        self.assertEqual(updated["qualification_reason"], "Matches target device")

    def test_qualify_source_can_mark_source_as_excluded(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            updated = qualify_source(
                temp_dir,
                "source_001",
                "excluded",
                "Different device",
            )

        self.assertEqual(updated["status"], "excluded")

    def test_qualify_source_rejects_invalid_status(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            with self.assertRaises(SourceRegistryError):
                qualify_source(temp_dir, "source_001", "invalid", "bad status")

    def test_qualify_source_requires_reason(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            with self.assertRaises(SourceRegistryError):
                qualify_source(temp_dir, "source_001", "qualified", "")

    def test_qualify_source_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            qualify_source(temp_dir, "source_001", "qualified", "Matches target device")
            events = list_audit_events(temp_dir)

        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["event"], "source_qualification_changed")
        self.assertEqual(events[1]["prior_state"]["status"], "candidate")
        self.assertEqual(events[1]["resulting_state"]["status"], "qualified")

    def test_can_source_produce_evidence_true_for_qualified(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            qualify_source(temp_dir, "source_001", "qualified", "Matches target device")

            self.assertTrue(can_source_produce_evidence(temp_dir, "source_001"))

    def test_can_source_produce_evidence_true_for_limited(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            qualify_source(temp_dir, "source_001", "limited", "Partially applies")

            self.assertTrue(can_source_produce_evidence(temp_dir, "source_001"))

    def test_can_source_produce_evidence_false_for_candidate(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)

            self.assertFalse(can_source_produce_evidence(temp_dir, "source_001"))

    def test_can_source_produce_evidence_false_for_excluded(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            qualify_source(temp_dir, "source_001", "excluded", "Different device")

            self.assertFalse(can_source_produce_evidence(temp_dir, "source_001"))

    def test_can_source_produce_evidence_false_for_review_required(self):
        with TemporaryDirectory() as temp_dir:
            add_basic_source(temp_dir)
            qualify_source(temp_dir, "source_001", "review_required", "Needs review")

            self.assertFalse(can_source_produce_evidence(temp_dir, "source_001"))


if __name__ == "__main__":
    unittest.main()
