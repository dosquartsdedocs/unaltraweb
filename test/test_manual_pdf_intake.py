"""New HOST intake cases only; no old focal replay or native application."""
import copy
import json
import subprocess
import unittest
from unittest.mock import patch

from unaltraweb_mcp import artifact_publication as artifacts, cli
import test_manual_artifact_delivery as fixture


class ManualPdfIntakeTests(unittest.TestCase):
    # Reuse the original synthetic consumer fixture, not a second reader/engine.
    write = fixture.ManualArtifactDeliveryTests.write
    configure = fixture.ManualArtifactDeliveryTests.configure
    plan = fixture.ManualArtifactDeliveryTests.plan
    publish = fixture.ManualArtifactDeliveryTests.publish

    def setUp(self):
        fixture.ManualArtifactDeliveryTests.setUp(self)
        self.original_native = (self.root / "tmp/manual-pdf/ca/manifest.json").read_bytes()

    def export(self):
        directory = "tmp/manual-pdf-poster-2026-12-03/ca"
        native = copy.deepcopy(self.native)
        native["pdf"] = directory + "/manual-ca.pdf"
        native["cover"] = directory + "/manual-cover-ca.png"
        pdf = self.pdf + b"separate original export, not the current build\n"
        native["artifacts"]["pdf"] = {"sha256": artifacts.digest(pdf), "size": len(pdf)}
        self.write(native["pdf"], pdf)
        self.write(directory + "/manifest.json", artifacts.canonical(native))
        route = self.selection["artifacts"]["manual-ca"]
        route.update(source_kind="manual-pdf-export-v1", receipt=directory + "/manifest.json",
                     receipt_sha256=artifacts.digest(artifacts.canonical(native)))
        self.configure()
        return route, native, pdf

    def observation(self, *, versioned=True):
        self.write("sandbox/recovery/manual-ca.pdf", self.pdf)
        report = b'{"inspection":"original observed copy, not a native build receipt"}\n'
        self.write("sandbox/recovery/host-inspection.json", report)
        request = {
            "kind": "unaltraweb.observed-manual-pdf", "schema_version": 1,
            "language": "ca", "edition_label": "Previous published edition; build lineage unknown",
            "source_url": "https://example.invalid/tigit/assets/pdf/manual-ca.pdf",
            "pdf": {"path": "sandbox/recovery/manual-ca.pdf", "bytes": len(self.pdf),
                    "sha256": artifacts.digest(self.pdf)},
            "observation": {"path": "sandbox/recovery/host-inspection.json", "bytes": len(report),
                            "sha256": artifacts.digest(report)},
            "build_commit": None, "build_receipt": None,
        }
        name = ".unaltraweb/observed-manual.json"
        self.write(name, artifacts.canonical(request))
        if versioned:
            subprocess.run(["git", "-C", str(self.root), "add", "--", name], check=True)
        self.selection["artifacts"]["manual-ca"].update(
            source_kind="manual-pdf-observed-v1", receipt=name,
            receipt_sha256=artifacts.digest(artifacts.canonical(request)))
        self.configure()
        return request

    def test_separate_native_export_retains_exact_manifest_without_factory_or_current_replacement(self):
        route, native, pdf = self.export()
        original_export = (self.root / route["receipt"]).read_bytes()
        with patch.object(cli, "find_factory_dir", side_effect=AssertionError("No builder path resolver")), \
             patch.object(fixture.transports, "connect", side_effect=AssertionError("No provider in intake")):
            prepared = self.plan()
            staged = artifacts.stage(self.root, artifacts.CONFIG, self.sha, "manual-ca",
                                     "sandbox/artifacts/manual-ca/separate-export")
        self.assertEqual(prepared["source"], native["pdf"])
        self.assertEqual((self.root / staged["stage"] / "manual-ca.pdf").read_bytes(), pdf)
        metadata = json.loads(prepared["metadata"])
        self.assertEqual(metadata["native_manifest_sha256"], route["receipt_sha256"])
        self.assertEqual(metadata["intake"], "explicit-retained-native-export")
        self.assertIs(metadata["configured_current_build_selected"], False)
        self.assertIs(metadata["freshness_revalidated"], False)
        self.assertEqual((self.root / route["receipt"]).read_bytes(), original_export)
        self.assertEqual((self.root / "tmp/manual-pdf/ca/manifest.json").read_bytes(), self.original_native)

    def test_legacy_configured_intake_and_export_directory_confinement_stay_strict(self):
        route, native, _ = self.export()
        route["source_kind"] = "manual-pdf-v1"
        self.configure()
        with self.assertRaisesRegex(ValueError, "exact native manual build manifest"):
            self.plan()
        route["source_kind"] = "manual-pdf-export-v1"
        native["pdf"] = "tmp/manual-pdf/ca/manual-ca.pdf"
        self.write(route["receipt"], artifacts.canonical(native))
        route["receipt_sha256"] = artifacts.digest(artifacts.canonical(native))
        self.configure()
        with self.assertRaisesRegex(ValueError, "exact retained manifest directory"):
            self.plan()

    def test_observed_manual_has_distinct_family_and_receipt_without_fabricated_lineage(self):
        self.observation()
        with patch.object(cli, "find_factory_dir", side_effect=AssertionError("No native build lineage")):
            prepared = self.plan()
            receipt, entry = self.publish()
        metadata = json.loads(prepared["metadata"])
        self.assertEqual(prepared["manifest"]["native"]["format"], "unaltraweb-observed-manual-pdf-v1")
        self.assertEqual(receipt["kind"], "unaltraweb.observed-manual-pdf-artifact-receipt")
        self.assertIsNone(metadata["build_commit"])
        self.assertIsNone(metadata["build_receipt"])
        self.assertIs(metadata["native_build_lineage_known"], False)
        self.assertIs(metadata["observation_claims_recertified"], False)
        self.assertEqual(set(self.client.objects), {"manuals/20261204/manual-ca.pdf"})
        self.assertNotIn("url", entry)
        self.assertEqual((self.root / "tmp/manual-pdf/ca/manifest.json").read_bytes(), self.original_native)

    def test_observed_selection_must_be_versioned_and_keep_original_observation(self):
        self.observation(versioned=False)
        with self.assertRaisesRegex(ValueError, "versioned, non-ignored request"):
            self.plan()
        subprocess.run(["git", "-C", str(self.root), "add", "--", ".unaltraweb/observed-manual.json"], check=True)
        self.write("sandbox/recovery/host-inspection.json", b"changed")
        with self.assertRaisesRegex(ValueError, "observed provenance differs"):
            self.plan()

    def test_observed_request_rejects_lineage_invention_and_changed_pdf_bytes(self):
        request = self.observation()
        name = self.selection["artifacts"]["manual-ca"]["receipt"]
        request["build_commit"] = "a" * 40
        self.write(name, artifacts.canonical(request))
        self.selection["artifacts"]["manual-ca"]["receipt_sha256"] = artifacts.digest(artifacts.canonical(request))
        self.configure()
        with self.assertRaises((ValueError, artifacts.h.HandoffError)):
            self.plan()
        request["build_commit"] = None
        self.write(name, artifacts.canonical(request))
        self.selection["artifacts"]["manual-ca"]["receipt_sha256"] = artifacts.digest(artifacts.canonical(request))
        self.configure()
        self.write(request["pdf"]["path"], self.pdf + b"changed")
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            self.plan()


if __name__ == "__main__":
    unittest.main()
