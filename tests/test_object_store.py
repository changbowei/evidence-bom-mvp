from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.object_store import (
    ObjectStoreError,
    create_object,
    list_objects,
    read_object,
    validate_object_store,
)


def minimal_object(object_type, object_id, status="candidate"):
    return {
        "object_type": object_type,
        "object_id": object_id,
        "status": status,
    }


class ObjectStoreTests(unittest.TestCase):
    def test_can_create_read_list_source_object(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = minimal_object("Source", "source_001")

            create_object(root, "source", "source_001", data)

            self.assertEqual(read_object(root, "source", "source_001"), data)
            self.assertEqual(list_objects(root, "source"), ["source_001"])
            self.assertTrue(validate_object_store(root, "source")["valid"])

    def test_can_create_read_list_evidence_object(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = minimal_object("Evidence", "evidence_001")

            create_object(root, "evidence", "evidence_001", data)

            self.assertEqual(read_object(root, "evidence", "evidence_001"), data)
            self.assertEqual(list_objects(root, "evidence"), ["evidence_001"])
            self.assertTrue(validate_object_store(root, "evidence")["valid"])

    def test_can_create_read_list_claim_object(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = minimal_object("Claim", "claim_001")

            create_object(root, "claim", "claim_001", data)

            self.assertEqual(read_object(root, "claim", "claim_001"), data)
            self.assertEqual(list_objects(root, "claim"), ["claim_001"])
            self.assertTrue(validate_object_store(root, "claim")["valid"])

    def test_can_create_read_list_bom_item_object(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = minimal_object("BOM Item", "bom_item_001")

            create_object(root, "bom", "bom_item_001", data)

            self.assertEqual(read_object(root, "bom", "bom_item_001"), data)
            self.assertEqual(list_objects(root, "bom"), ["bom_item_001"])
            self.assertTrue(validate_object_store(root, "bom")["valid"])

    def test_unknown_gap_allows_unknown_value_and_gap_report(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            unknown = minimal_object("Unknown Value", "unknown_001")
            gap = minimal_object("Gap Report", "gap_001")

            create_object(root, "unknown_gap", "unknown_001", unknown)
            create_object(root, "unknown_gap", "gap_001", gap)

            self.assertEqual(list_objects(root, "unknown_gap"), ["gap_001", "unknown_001"])

    def test_object_type_must_match_store(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "evidence",
                    "source_001",
                    minimal_object("Source", "source_001"),
                )

    def test_unknown_store_name_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "unknown",
                    "object_001",
                    minimal_object("Source", "object_001"),
                )

    def test_path_traversal_object_id_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "source",
                    "../source_001",
                    minimal_object("Source", "../source_001"),
                )

    def test_missing_object_type_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "source",
                    "source_001",
                    {"object_id": "source_001", "status": "candidate"},
                )

    def test_missing_object_id_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "source",
                    "source_001",
                    {"object_type": "Source", "status": "candidate"},
                )

    def test_missing_status_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "source",
                    "source_001",
                    {"object_type": "Source", "object_id": "source_001"},
                )

    def test_claim_cannot_be_written_into_bom_store(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "bom",
                    "claim_001",
                    minimal_object("Claim", "claim_001"),
                )

    def test_bom_item_cannot_be_written_into_claim_store(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(ObjectStoreError):
                create_object(
                    temp_dir,
                    "claim",
                    "bom_item_001",
                    minimal_object("BOM Item", "bom_item_001"),
                )

    def test_selected_process_inside_bom_item_fails(self):
        with TemporaryDirectory() as temp_dir:
            data = minimal_object("BOM Item", "bom_item_001")
            data["selected_process"] = "casting"

            with self.assertRaises(ObjectStoreError):
                create_object(temp_dir, "bom", "bom_item_001", data)

    def test_reliability_score_inside_any_store_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            data = minimal_object("Source", "source_001")
            data["reliability_score"] = 0.99

            with self.assertRaises(ObjectStoreError):
                create_object(temp_dir, "source", "source_001", data)


if __name__ == "__main__":
    unittest.main()
