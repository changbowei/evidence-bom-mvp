from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import (
    AuditRecorderError,
    append_audit_event,
    list_audit_events,
    read_audit_event,
    validate_audit_event,
)


def audit_event(audit_id="audit_001", ordering_information=1):
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": "source_001",
        "audited_object_type": "Source",
        "event": "created",
        "prior_state": {"status": "missing"},
        "resulting_state": {"status": "candidate"},
        "trigger": "unit test",
        "reason": "verify audit foundation",
        "ordering_information": ordering_information,
    }


class AuditRecorderTests(unittest.TestCase):
    def test_can_append_and_read_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            event = audit_event()

            appended = append_audit_event(temp_dir, event)
            read_back = read_audit_event(temp_dir, "audit_001")

            self.assertEqual(appended, event)
            self.assertEqual(read_back, event)

    def test_can_list_audit_events_in_deterministic_numeric_order(self):
        with TemporaryDirectory() as temp_dir:
            append_audit_event(temp_dir, audit_event("audit_002", 2))
            append_audit_event(temp_dir, audit_event("audit_001", 1))
            append_audit_event(temp_dir, audit_event("audit_010", 10))

            ordered_ids = [event["object_id"] for event in list_audit_events(temp_dir)]

            self.assertEqual(ordered_ids, ["audit_001", "audit_002", "audit_010"])

    def test_can_list_audit_events_in_deterministic_string_order(self):
        with TemporaryDirectory() as temp_dir:
            append_audit_event(temp_dir, audit_event("audit_b", "b"))
            append_audit_event(temp_dir, audit_event("audit_a", "a"))

            ordered_ids = [event["object_id"] for event in list_audit_events(temp_dir)]

            self.assertEqual(ordered_ids, ["audit_a", "audit_b"])

    def test_overwrite_existing_audit_event_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            append_audit_event(temp_dir, audit_event())

            with self.assertRaises(AuditRecorderError):
                append_audit_event(temp_dir, audit_event())

    def test_missing_audited_object_fails(self):
        self.assert_missing_required_field("audited_object")

    def test_missing_event_fails(self):
        self.assert_missing_required_field("event")

    def test_missing_prior_state_fails(self):
        self.assert_missing_required_field("prior_state")

    def test_missing_resulting_state_fails(self):
        self.assert_missing_required_field("resulting_state")

    def test_missing_trigger_fails(self):
        self.assert_missing_required_field("trigger")

    def test_missing_reason_fails(self):
        self.assert_missing_required_field("reason")

    def test_missing_ordering_information_fails(self):
        self.assert_missing_required_field("ordering_information")

    def test_object_type_must_be_audit_event(self):
        event = audit_event()
        event["object_type"] = "Source"

        with self.assertRaises(AuditRecorderError):
            validate_audit_event(event)

    def test_path_traversal_object_id_fails(self):
        event = audit_event("../audit_001")

        with self.assertRaises(AuditRecorderError):
            append_audit_event(".", event)

    def test_selected_process_inside_audit_event_fails(self):
        with TemporaryDirectory() as temp_dir:
            event = audit_event()
            event["resulting_state"] = {"selected_process": "casting"}

            with self.assertRaises(AuditRecorderError):
                append_audit_event(temp_dir, event)

    def test_reliability_score_inside_audit_event_fails(self):
        with TemporaryDirectory() as temp_dir:
            event = audit_event()
            event["resulting_state"] = {"reliability_score": 0.99}

            with self.assertRaises(AuditRecorderError):
                append_audit_event(temp_dir, event)

    def test_audit_event_lives_under_stores_audit(self):
        with TemporaryDirectory() as temp_dir:
            append_audit_event(temp_dir, audit_event())

            self.assertTrue(
                (Path(temp_dir) / "stores" / "audit" / "audit_001.json").is_file()
            )

    def assert_missing_required_field(self, field):
        event = audit_event()
        event.pop(field)

        with self.assertRaises(AuditRecorderError):
            validate_audit_event(event)


if __name__ == "__main__":
    unittest.main()
