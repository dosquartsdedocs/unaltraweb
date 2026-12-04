"""HOST-only delta tests: no PDF renderer, Docker, real S4 or old focal rerun."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

import yaml

from unaltraweb_mcp import artifact_publication as artifacts, artifact_transports as transports, manual_downloads
from scripts import validate_workflows as workflows
from test_artifact_publication import MemoryS3, Response

ROOT = Path(__file__).resolve().parents[1]


class PublicReader:
    def __init__(self, client):
        self.client, self.calls = client, []

    def get(self, url, **kwargs):
        self.calls.append(url)
        key = unquote(urlsplit(url).path).split("/", 2)[2]
        row = self.client.objects[key]
        return Response(raw=row["Body"], headers={"Content-Type": row["ContentType"],
                                                  "Content-Disposition": row["ContentDisposition"]})

    def close(self):
        pass


class ManualArtifactDeliveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "remote", "add", "origin", "https://github.com/example/tigit.git"], check=True)
        self.write(".gitignore", b"sandbox/\ntmp/\n_site/\n")
        self.config = {"default_lang": "ca", "languages": ["ca"], "exclude": ["practiques/", "sandbox/", "dist/"],
                       "unaltraweb": {"site_profile": "unaltremanual", "manual": {"pdf": {"enabled": True, "languages": ["ca"]}}}}
        self.write("_config.yml", yaml.safe_dump(self.config).encode())
        self.pdf = b"%PDF-1.4\nsynthetic retained bytes; not a rendered PDF\n"
        self.write("tmp/manual-pdf/ca/manual-ca.pdf", self.pdf)
        self.native = {"language": "ca", "built_at": "2026-12-04T00:00:00Z", "draft": True,
                       "release_selector": "latest", "release_channel": "latest", "fingerprint": "a" * 64,
                       "dependencies": ["_chapters/ca/one.md"], "source_files": ["_chapters/ca/one.md"],
                       "pdf": "tmp/manual-pdf/ca/manual-ca.pdf", "cover": "tmp/manual-pdf/ca/manual-cover-ca.png",
                       "public_pdf": "assets/pdf/manual-ca.pdf", "public_cover": "assets/img/manual-cover-ca.png",
                       "artifacts": {"pdf": {"sha256": artifacts.digest(self.pdf), "size": len(self.pdf)}}}
        self.write("tmp/manual-pdf/ca/manifest.json", artifacts.canonical(self.native))
        self.selection = {"kind": "unaltraweb.practice-artifact-storage", "schema_version": 4,
                          "consumer_repository": {"remote": "origin", "host": "github.com", "repository": "example/tigit"},
                          "publication": {"kind": "gacontext.publication-policy", "schema_version": 1, "project_id": "teaching",
                                          "default_target": "s4", "targets": {"s4": {
                                              "driver": "s3", "endpoint": "https://s3.example.invalid", "region": "example-1",
                                              "bucket": "tigit", "prefix": "manuals/20261204", "visibility": "private",
                                              "audiences": ["private"], "auth_ref": "manual-s4"}}},
                          "artifacts": {"manual-ca": {"source_kind": "manual-pdf-v1", "target": "s4", "audience": "private",
                                                     "receipt": "tmp/manual-pdf/ca/manifest.json",
                                                     "receipt_sha256": artifacts.digest(artifacts.canonical(self.native)),
                                                     "format": "pdf", "storage_profile": "authenticated-private-v1",
                                                     "delivery_layout": "files-v1"}}}
        self.client = MemoryS3()
        self.reader = PublicReader(self.client)
        self.configure()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def configure(self):
        self.write(artifacts.CONFIG, artifacts.canonical(self.selection))
        subprocess.run(["git", "-C", str(self.root), "add", ".gitignore", "_config.yml", artifacts.CONFIG], check=True)
        self.sha = artifacts.digest(artifacts.canonical(self.selection))

    def plan(self):
        return artifacts.plan(self.root, artifacts.CONFIG, self.sha, "manual-ca")

    def publish(self, *, public=False):
        if public:
            target = self.selection["publication"]["targets"]["s4"]
            target.update(visibility="public", audiences=["public"])
            self.selection["artifacts"]["manual-ca"].update(
                audience="public", storage_profile="anonymous-delivery-v1", delivery_layout="named-v1")
            self.client.get_bucket_policy = lambda **kwargs: {"Policy": json.dumps({"Statement": [{
                "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject",
                "Resource": "arn:aws:s3:::tigit/manuals/20261204/*"}]})}
            self.configure()
        staged = artifacts.stage(self.root, artifacts.CONFIG, self.sha, "manual-ca", "sandbox/artifacts/manual-ca/new")
        target = staged["publication"]["destination"]
        store = transports.S3(target, self.client, anonymous=self.reader,
                              profile=staged["publication"]["storage_profile"], layout=staged["publication"]["delivery_layout"])
        receipt = artifacts.transfer(self.root, artifacts.CONFIG, self.sha, "manual-ca", staged["stage"],
                                     staged["manifest_sha256"], connector=lambda *args: store)
        self.write("sandbox/manual-receipt.json", artifacts.canonical(receipt))
        retained = artifacts.plan(self.root, artifacts.CONFIG, self.sha, "manual-ca",
                                  staged=staged["stage"], manifest_sha256=staged["manifest_sha256"])
        entry = manual_downloads.site_entry(self.root, retained, "sandbox/manual-receipt.json",
                                           artifacts.digest(artifacts.canonical(receipt)))["entry"]
        return receipt, entry

    def catalogue(self, entry):
        self.config["unaltraweb"]["manual"]["pdf"]["delivery"] = "external"
        self.write("_config.yml", yaml.safe_dump(self.config).encode())
        self.write("_data/manual_downloads.json", artifacts.canonical({
            "kind": "unaltraweb.manual-downloads", "schema_version": 1, "languages": {"ca": entry}}))
        href = '<a class="manual-download" href="' + entry["url"] + '">PDF</a>' if "url" in entry else ""
        self.write("_site/ca/index.html", ('<!doctype html><article class="manual-home" data-lang="ca">' + href + "</article>").encode())

    def test_native_manifest_projects_one_pdf_without_practice_receipt_or_rebuild(self):
        before = (self.root / "tmp/manual-pdf/ca/manifest.json").read_bytes()
        with patch.object(transports, "connect", side_effect=AssertionError("No credentials in planning")):
            plan = self.plan()
        self.assertEqual(plan["manifest"]["native"]["format"], "unaltraweb-manual-pdf-v1")
        self.assertEqual([r["path"] for r in plan["manifest"]["files"] if r["role"] == "output"], ["manual-ca.pdf"])
        self.assertEqual(plan["delivery"]["remote_keys"], ["manuals/20261204/manual-ca.pdf"])
        self.assertFalse(json.loads(plan["metadata"])["freshness_revalidated"])
        self.assertEqual((self.root / "tmp/manual-pdf/ca/manifest.json").read_bytes(), before)
        self.assertFalse((self.root / "dist").exists())

    def test_wrong_bucket_kind_path_or_native_bytes_refuse_without_fallback(self):
        original = copy.deepcopy(self.selection)
        for field, value in (("bucket", "tig"), ("bucket", "geodisseny")):
            self.selection = copy.deepcopy(original)
            self.selection["publication"]["targets"]["s4"][field] = value
            self.configure()
            with self.subTest(value=value), self.assertRaises(artifacts.ArtifactPolicyError):
                self.plan()
        self.selection = copy.deepcopy(original)
        self.selection["artifacts"]["manual-ca"]["source_kind"] = "practice-edition-v1"
        self.configure()
        with self.assertRaisesRegex(ValueError, "native practice edition"):
            self.plan()
        self.selection = copy.deepcopy(original)
        self.configure()
        self.write("tmp/manual-pdf/ca/manual-ca.pdf", self.pdf + b"changed")
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            self.plan()

    def test_private_files_use_original_transport_authenticated_readback_and_no_remote_json(self):
        receipt, entry = self.publish()
        self.assertEqual(receipt["kind"], "unaltraweb.manual-pdf-artifact-receipt")
        self.assertEqual(set(self.client.objects), {"manuals/20261204/manual-ca.pdf"})
        self.assertEqual(self.client.objects["manuals/20261204/manual-ca.pdf"]["Body"], self.pdf)
        self.assertEqual(self.reader.calls, [])
        self.assertNotIn("url", entry)
        self.assertTrue(receipt["files"][0]["access"]["authenticated_read_verified"])
        self.catalogue(entry)
        result = manual_downloads.check(self.root, output="_site", verify_public=True, expected_mode="external", session=self.reader)
        self.assertEqual(result["public_fetches"], 0)
        self.assertEqual(result["rendered_home_pages"], {"ca": 1})
        self.assertEqual(self.reader.calls, [])

    def test_public_receipt_exact_url_bytes_headers_and_rendered_button_are_bound(self):
        receipt, entry = self.publish(public=True)
        self.assertIn("/tigit/manuals/20261204/named/v1/teaching/manual-ca/", entry["url"])
        self.assertTrue(receipt["files"][0]["access"]["anonymous_read_verified"])
        self.catalogue(entry)
        result = manual_downloads.check(self.root, output="_site", verify_public=True, expected_mode="external", session=self.reader)
        self.assertEqual(result["public_fetches"], 1)
        self.write("_site/ca/index.html", b'<article class="manual-home" data-lang="ca"></article>')
        with self.assertRaisesRegex(ValueError, "download is missing"):
            manual_downloads.check(self.root, output="_site")

    def test_private_link_credentials_mismatched_receipt_and_heavy_copy_are_refused(self):
        receipt, entry = self.publish()
        self.catalogue(entry)
        bad = {**entry, "url": "https://example.invalid/private.pdf"}
        with self.assertRaisesRegex(ValueError, "Unknown manual link fields"):
            manual_downloads.validate_entry(bad)
        for url in ("https://user:secret@example.invalid/manual.pdf", "https://example.invalid/manual.pdf?token=secret"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "credential-free"):
                manual_downloads.validate_entry({**entry, "visibility": "public", "url": url})
        self.write("_site/assets/pdf/manual-ca.pdf", self.pdf)
        with self.assertRaisesRegex(ValueError, "must not be copied"):
            manual_downloads.check(self.root, output="_site")
        receipt["manifest_sha256"] = "f" * 64
        self.write("sandbox/manual-receipt.json", artifacts.canonical(receipt))
        with self.assertRaisesRegex(ValueError, "reviewed bytes"):
            manual_downloads.site_entry(self.root, self.plan(), "sandbox/manual-receipt.json", "0" * 64)

    def test_unknown_prepared_layout_refuses_before_receipt_or_provider_access(self):
        prepared = self.plan()
        for layout in ("scoped-files-v1", "unknown", "", None, False, ["files-v1"]):
            with self.subTest(layout=layout):
                selected = copy.deepcopy(prepared)
                selected["publication"]["delivery_layout"] = layout
                with patch.object(manual_downloads.h, "Workspace", side_effect=AssertionError("No receipt read")), \
                     patch.object(transports, "connect", side_effect=AssertionError("No provider")):
                    with self.assertRaisesRegex(ValueError, "Unsupported manual receipt delivery layout"):
                        manual_downloads.site_entry(self.root, selected, "sandbox/absent.json", "0" * 64)
        self.assertFalse((self.root / "sandbox").exists())
        self.assertEqual(self.client.objects, {})

    def test_receipt_layout_alias_conflicts_are_refused_without_catalogue(self):
        original, _ = self.publish()
        prepared = self.plan()
        before = copy.deepcopy(self.client.objects)
        puts = list(self.client.puts)
        for field in ("layout", "delivery_layout"):
            for value in ("scoped-files-v1", "named-v1", None):
                with self.subTest(field=field, value=value):
                    # A tampered HOST legacy result, not a common/native proof.
                    receipt = copy.deepcopy(original)
                    receipt[field] = value
                    raw = artifacts.canonical(receipt)
                    self.write("sandbox/conflicting-receipt.json", raw)
                    with self.assertRaisesRegex(ValueError, "conflicting delivery layout"):
                        manual_downloads.site_entry(self.root, prepared, "sandbox/conflicting-receipt.json",
                                                    artifacts.digest(raw))
        self.assertEqual(self.client.objects, before)
        self.assertEqual(self.client.puts, puts)
        self.assertFalse((self.root / manual_downloads.CATALOGUE).exists())

    def test_common_store_and_fetch_kinds_cannot_be_relabelled_as_legacy_success(self):
        original, _ = self.publish()
        prepared = self.plan()
        for kind in ("gacontext.scoped-file-store-receipt", "gacontext.scoped-product-fetch-receipt"):
            with self.subTest(kind=kind):
                receipt = {**original, "kind": kind}
                raw = artifacts.canonical(receipt)
                self.write("sandbox/different-kind.json", raw)
                with self.assertRaisesRegex(ValueError, "verified native manual transport receipt"):
                    manual_downloads.site_entry(self.root, prepared, "sandbox/different-kind.json",
                                                artifacts.digest(raw))
        self.assertFalse((self.root / manual_downloads.CATALOGUE).exists())

    def test_source_availability_does_not_enable_scoped_routing_or_access_overrides(self):
        original = copy.deepcopy(self.selection)
        for fields, diagnostic in (
            ({"delivery_layout": "scoped-files-v1"}, "Unknown explicit delivery layout"),
            ({"access": "sandbox/access.json"}, "Unknown artifact routing fields"),
            ({"access_sha256": "a" * 64}, "Unknown artifact routing fields"),
        ):
            with self.subTest(fields=fields):
                self.selection = copy.deepcopy(original)
                self.selection["artifacts"]["manual-ca"].update(fields)
                self.configure()
                with patch.object(transports, "connect", side_effect=AssertionError("No provider")):
                    with self.assertRaisesRegex(ValueError, diagnostic):
                        self.plan()
        self.assertFalse((self.root / "sandbox").exists())
        self.assertEqual(self.client.objects, {})

    def test_existing_object_different_bytes_is_not_replaced_and_attempt_is_retained(self):
        self.client.objects["manuals/20261204/manual-ca.pdf"] = {
            "Body": b"different", "ContentType": "application/pdf", "ContentDisposition": "wrong"}
        from unaltraweb_mcp.artifact_attempts import TransferFailure
        with self.assertRaises(TransferFailure):
            self.publish()
        self.assertEqual(self.client.objects["manuals/20261204/manual-ca.pdf"]["Body"], b"different")
        self.assertEqual(self.client.puts, [])
        self.assertTrue(any((self.root / "sandbox").rglob("intent.json")))

    def test_normal_preview_controller_does_not_start_a_worker_for_external_delivery(self):
        from unaltraweb_mcp import site_tools, manual_pdf_preview
        _, entry = self.publish()
        self.catalogue(entry)
        with patch.object(site_tools, "manual_pdf_status", side_effect=AssertionError("No PDF worker status")), \
             patch.object(site_tools, "manual_pdf_build", side_effect=AssertionError("No PDF build")):
            result = site_tools.manual_pdf_preview_prepare(self.root, ROOT)
            self.assertTrue(result["ok"], result)
            self.assertTrue(result["skipped"])
            self.assertEqual(result["built_languages"], [])
            with patch.object(manual_pdf_preview, "receipt_present", return_value=True):
                refused = site_tools.manual_pdf_preview_prepare(self.root, ROOT)
                self.assertFalse(refused["ok"])
                self.assertIn("receipt-owned previews", refused["error"])

    def test_workflow_and_packaged_template_contract_are_complete_not_just_sync_false(self):
        errors = workflows.validate_workflows()
        self.assertEqual(errors, [], errors)
        text = (ROOT / ".github/workflows/site-deploy.yml").read_text()
        workflow = workflows.load_workflow_text(text)
        self.assertEqual(workflows.external_manual_delivery_errors(workflow), [])
        for old, new in (("--verify-public", ""), ('"$CHECK_MANUAL_PDF" != "false"', '"$CHECK_MANUAL_PDF" == "false"'),
                         ("--output-folder", "--not-an-output-folder")):
            with self.subTest(old=old):
                mutated = workflows.load_workflow_text(text.replace(old, new))
                self.assertTrue(workflows.external_manual_delivery_errors(mutated))
        template = (ROOT / "_layouts/manual-home.liquid").read_text()
        self.assertIn("manual_pdf_entry.visibility == 'public'", template)
        self.assertIn('href="{{ manual_pdf_url | escape }}"', template)
        self.assertIn("manual_pdf_available", template)
        self.assertIn("manual_downloads", (ROOT / "lib/unaltraweb.rb").read_text())


if __name__ == "__main__":
    unittest.main()
