from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.evidence_creator import (
    EvidenceCreatorError,
    create_evidence,
    list_evidence,
    read_evidence,
    validate_evidence_object,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.validation_runner import run_validators


def create_artifact(root, source_status="qualified", suffix=".txt", content="battery enclosure: ABS"):
    raw = Path(root) / f"raw_source{suffix}"
    if suffix == ".bin":
        raw.write_bytes(b"\x00\x01")
    else:
        raw.write_text(content, encoding="utf-8")
    add_source(
        root=root,
        source_id="source_001",
        file_path=raw,
        source_type="manual",
        target_device_context="test device",
    )
    qualify_source(root, "source_001", source_status, f"set {source_status}")
    return extract_text(root, "source_001")


def create_basic_evidence(root, **overrides):
    artifact = overrides.pop("artifact", None) or create_artifact(root)
    values = {
        "root": root,
        "evidence_id": "evidence_001",
        "artifact_id": artifact["artifact_id"],
        "source_location": "line 1",
        "content": "battery enclosure material listed as ABS",
        "directness": "direct",
        "quality": "clear",
        "applicability_context": "unknown",
    }
    values.update(overrides)
    return create_evidence(**values)


class EvidenceCreatorTests(unittest.TestCase):
    def test_can_create_evidence_from_extracted_text_artifact(self):
        with TemporaryDirectory() as temp_dir:
            evidence = create_basic_evidence(temp_dir)
            read_back = read_evidence(temp_dir, "evidence_001")

        self.assertEqual(evidence["object_type"], "Evidence")
        self.assertEqual(read_back["object_id"], "evidence_001")

    def test_evidence_object_is_stored_under_evidence_store(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            path = Path(temp_dir) / "stores" / "evidence" / "evidence_001.json"

            self.assertTrue(path.is_file())
            self.assertEqual(list_evidence(temp_dir), ["evidence_001"])

    def test_evidence_object_has_required_fields(self):
        with TemporaryDirectory() as temp_dir:
            evidence = create_basic_evidence(temp_dir)

        for field in [
            "object_type",
            "object_id",
            "status",
            "evidence_identity",
            "source_id",
            "source_reference",
            "extracted_artifact_id",
            "source_location",
            "modality",
            "content",
            "directness",
            "quality",
            "applicability_context",
            "supported_claims",
        ]:
            self.assertIn(field, evidence)

    def test_evidence_links_to_extracted_artifact(self):
        with TemporaryDirectory() as temp_dir:
            artifact = create_artifact(temp_dir)
            evidence = create_basic_evidence(temp_dir, artifact=artifact)

        self.assertEqual(evidence["extracted_artifact_id"], artifact["artifact_id"])

    def test_evidence_links_to_source(self):
        with TemporaryDirectory() as temp_dir:
            evidence = create_basic_evidence(temp_dir)

        self.assertEqual(evidence["source_id"], "source_001")
        self.assertTrue(evidence["source_reference"].startswith("sources/"))

    def test_evidence_has_source_location_modality_directness_and_quality(self):
        with TemporaryDirectory() as temp_dir:
            evidence = create_basic_evidence(temp_dir)

        self.assertEqual(evidence["source_location"], "line 1")
        self.assertEqual(evidence["modality"], "text")
        self.assertEqual(evidence["directness"], "direct")
        self.assertEqual(evidence["quality"], "clear")

    def test_supported_claims_is_empty_list_by_default(self):
        with TemporaryDirectory() as temp_dir:
            evidence = create_basic_evidence(temp_dir)

        self.assertEqual(evidence["supported_claims"], [])

    def test_missing_artifact_id_fails(self):
        with TemporaryDirectory() as temp_dir:
            artifact = create_artifact(temp_dir)
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, artifact=artifact, artifact_id="")

    def test_missing_extracted_artifact_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_evidence(
                    root=temp_dir,
                    evidence_id="evidence_001",
                    artifact_id="missing_artifact",
                    source_location="line 1",
                    content="real content",
                    directness="direct",
                    quality="clear",
                )

    def test_failed_or_unreadable_artifact_is_rejected_by_default(self):
        with TemporaryDirectory() as temp_dir:
            artifact = create_artifact(temp_dir, suffix=".bin")
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, artifact=artifact)

    def test_missing_source_location_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, source_location="")

    def test_missing_content_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, content=None)

    def test_blank_content_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, content="   ")

    def test_citation_only_evidence_fails(self):
        for content in ["page 5", "p. 5", "see page 5", "citation only", "reference only"]:
            with self.subTest(content=content):
                with TemporaryDirectory() as temp_dir:
                    with self.assertRaises(EvidenceCreatorError):
                        create_basic_evidence(temp_dir, content=content)

    def test_unsafe_evidence_id_path_traversal_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, evidence_id="../evidence_001")

    def test_selected_process_inside_evidence_content_fails(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(EvidenceCreatorError):
                create_basic_evidence(temp_dir, content="selected_process appears here")

    def test_reliability_score_inside_evidence_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            artifact = create_artifact(temp_dir)
            evidence = {
                "object_type": "Evidence",
                "object_id": "evidence_001",
                "status": "candidate",
                "evidence_identity": "evidence_001",
                "source_id": "source_001",
                "source_reference": artifact["source_reference"],
                "extracted_artifact_id": artifact["artifact_id"],
                "source_location": "line 1",
                "modality": "text",
                "content": "battery enclosure material listed as ABS",
                "directness": "direct",
                "quality": "clear",
                "applicability_context": "unknown",
                "supported_claims": [],
                "reliability_score": 0.9,
            }

            with self.assertRaises(EvidenceCreatorError):
                validate_evidence_object(evidence, root=temp_dir)

    def test_evidence_creation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "evidence_created")
        self.assertEqual(events[-1]["audited_object_type"], "Evidence")

    def test_evidence_creation_does_not_create_claim_objects(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            claim_dir = Path(temp_dir) / "stores" / "claim"

            self.assertFalse(list(claim_dir.glob("*.json")) if claim_dir.exists() else [])

    def test_evidence_creation_does_not_create_bom_objects(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            bom_dir = Path(temp_dir) / "stores" / "bom"

            self.assertFalse(list(bom_dir.glob("*.json")) if bom_dir.exists() else [])

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_basic_evidence(temp_dir)
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
