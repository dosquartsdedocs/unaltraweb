"""English source-root compatibility; no live renderer, GIS or storage provider."""
from __future__ import annotations

import copy
from contextlib import closing
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import yaml

from unaltraweb_mcp import (artifact_handoff_v1, editorial, editorial_sources,
                           input_preparation, manual_context, manual_release,
                           original_archive, practice_editions, practice_pdf,
                           site_tools, source_checks)
from unaltraweb_mcp.editorial_sources import digest
import original_archive_fixtures
import test_input_preparation as input_fixtures
import test_practice_pdf as pdf_fixtures
import test_practice_tabular as tabular_fixtures
import test_retained_intake as retained_fixtures


ROOT = Path(__file__).resolve().parents[1]


class CanonicalPracticeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = copy.deepcopy(pdf_fixtures.CONFIG)
        self.config["exclude"].extend(["practices/", "_practices/"])
        self.write("_config.yml", json.dumps(self.config))

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value.encode() if isinstance(value, str) else value)
        return path

    def reading(self, root="practices", language="ca", recipient="alumnat"):
        basename = editorial_sources.PRACTICE_NAMES[language]
        path = f"{root}/demo/{language}/{recipient}/{basename}.md"
        self.write(path, f"---\ntitle: Private example\nlang: {language}\ncontent_status: draft\npublished: false\n---\n\nCompare the two routes.\n")
        return path

    def test_canonical_and_compatible_identity_cover_languages_and_recipients(self):
        for root in ("practices", "practiques"):
            for language, basename in editorial_sources.PRACTICE_NAMES.items():
                for recipient in ("alumnat", "docent"):
                    source = f"{root}/demo/{language}/{recipient}/{basename}.md"
                    with self.subTest(source=source):
                        self.assertEqual(practice_pdf.validate_request(source, "r1"), ("demo", language, recipient, basename))
                        self.assertEqual(editorial_sources.private_practice_identity({}, source),
                                         {"source": source, "slug": "demo", "lang": language, "recipient": recipient})

    def test_legacy_underscore_still_requires_explicit_mapping(self):
        source = self.reading("_practices")
        self.assertIsNone(editorial_sources.private_practice_identity({}, source))
        with self.assertRaises(ValueError):
            practice_pdf.validate_request(source, "r1")
        row = {"source": source, "slug": "demo", "lang": "ca", "recipient": "alumnat"}
        self.config["unaltraweb"]["practices"] = {"readings": [row]}
        self.write("_config.yml", json.dumps(self.config))
        self.assertEqual(practice_pdf.validate_source_request(self.root, source, "r1"), ("demo", "ca", "alumnat", "LLEGIU-ME"))

    def test_language_alias_escape_and_cross_recipient_mapping_still_refuse(self):
        for source in ("practices/demo/es/alumnat/README.md", "practices/../demo/ca/alumnat/LLEGIU-ME.md",
                       "/practices/demo/ca/alumnat/LLEGIU-ME.md", "practices/demo/ca/teacher/LLEGIU-ME.md"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                practice_pdf.validate_request(source, "r1")
        source = "practices/demo/ca/alumnat/LLEGIU-ME.md"
        row = {"source": source, "slug": "demo", "lang": "ca", "recipient": "docent"}
        with self.assertRaises(editorial_sources.EditorialError):
            editorial_sources.private_practice_readings({"unaltraweb": {"practices": {"readings": [row]}}})

    def test_explicit_canonical_editorial_selection_is_private_not_default_corpus(self):
        source = self.reading()
        result = editorial.prose_check(self.root, source)
        self.assertTrue(result["ok"], result)
        prepared = editorial.editorial_review_prepare(self.root, source, "line")
        self.assertEqual(prepared["sources"][0]["scope"], "private-practice")
        self.assertNotIn(source, editorial.prose_check(self.root).get("sources", []))
        self.assertFalse(editorial.prose_check(self.root, "practices")["ok"])
        self.assertFalse(editorial.prose_check(self.root, "practices/unknown.md")["ok"])

    def test_native_pdf_preparation_accepts_canonical_without_changing_job_namespace(self):
        for recipient in ("alumnat", "docent"):
            source = self.reading(recipient=recipient)
            before = (self.root / source).read_bytes()
            plan = practice_pdf.prepare(self.root, ROOT, source, "r1", pdf_fixtures.IMAGE_ID, run="canonical")
            self.assertEqual(plan["source"], source)
            self.assertTrue(plan["job"].startswith("sandbox/practiques/demo/"))
            self.assertEqual(plan["files"]["original.md"], before)
            self.assertEqual((self.root / source).read_bytes(), before)
            self.assertFalse((self.root / "sandbox").exists())

    def test_new_root_exclusion_is_not_imposed_on_unchanged_legacy_site(self):
        legacy = copy.deepcopy(pdf_fixtures.CONFIG)
        self.assertEqual(practice_pdf.private_path_issues(legacy, project=self.root), [])
        self.reading()
        self.assertIn("Add practices/ to _config.yml exclude", practice_pdf.private_path_issues(legacy, project=self.root))
        self.assertIn("Add practices/ to _config.yml exclude",
                      practice_pdf.private_path_issues(legacy, source="practices/demo/ca/alumnat/LLEGIU-ME.md"))

    def test_conflicting_includes_refuse_canonical_root_patterns_and_symlinks(self):
        source = self.reading()
        for include in ("practices", "practices/**", "practices/demo", "**/*.md", "**/*.pdf"):
            with self.subTest(include=include):
                config = {**self.config, "include": [include]}
                self.assertTrue(practice_pdf.private_path_issues(config, source=source, project=self.root))
        other = self.root / "other"
        other.mkdir()
        (self.root / "alias").symlink_to(other, target_is_directory=True)
        with self.assertRaises(editorial_sources.EditorialError):
            with editorial_sources.Reader(self.root) as reader:
                reader.read("alias/reading.md")

    def test_profile_check_detects_canonical_private_root_without_a_mapping(self):
        self.reading()
        self.config["exclude"].remove("practices/")
        self.write("_config.yml", json.dumps(self.config))
        checked = site_tools.profile_check(self.root)
        self.assertFalse(checked["ok"])
        self.assertTrue(any(row.get("code") == "private-practice-exclusion" and "practices/" in row["message"] for row in checked["issues"]))

    def canonical_tabular_fixture(self):
        root, spec, labels = tabular_fixtures.TabularEditionTests.fixture(self, "ca")
        (root / "practiques").rename(root / "practices")
        config = json.loads((root / "_config.yml").read_bytes())
        config["exclude"].append("practices/")
        (root / "_config.yml").write_text(json.dumps(config))
        for reading in spec["readings"].values():
            reading["source"] = reading["source"].replace("practiques/", "practices/", 1)
        row = spec["materials"][0]
        raw = (root / row["path"]).read_bytes()
        row["path"] = "practices/table-demo/data/initial.csv"
        (root / row["path"]).parent.mkdir(parents=True)
        (root / row["path"]).write_bytes(raw)
        (root / "edition.json").write_text(json.dumps(spec))
        subprocess.run(["git", "-C", str(root), "add", "--all"], check=True)
        return root, spec, labels

    def test_canonical_tabular_edition_preserves_delivery_names_and_recipient_guards(self):
        root, spec, _ = self.canonical_tabular_fixture()
        renderer = tabular_fixtures.TabularEditionTests.renderer(self, root)
        with patch.object(practice_editions, "provider_command", side_effect=AssertionError("No GIS")), \
                patch.object(practice_pdf, "build", side_effect=renderer):
            result = practice_editions.compose(root, ROOT, "edition.json")
        self.assertEqual(result["path"], "dist/practiques/table-demo/r1/ca")
        self.assertFalse(result["publishes"])
        for who, packet in result["packages"].items():
            expected = "table-demo" + ("-docent" if who == "docent" else "") + "-r1-ca.zip"
            self.assertEqual(packet["path"], expected)
            with zipfile.ZipFile(root / result["path"] / packet["path"]) as archive:
                self.assertIn("LLEGIU-ME.pdf", archive.namelist())
                self.assertEqual("resources/resolved.xlsx" in archive.namelist(), who == "docent")
        self.assertFalse((root / "dist/practices").exists())

    def test_canonical_editions_still_reject_teacher_selection_before_render(self):
        root, spec, _ = self.canonical_tabular_fixture()
        spec["selection"]["alumnat"].append("resolved")
        (root / "edition.json").write_text(json.dumps(spec))
        with patch.object(practice_pdf, "build") as renderer, self.assertRaises(ValueError):
            practice_editions.compose(root, ROOT, "edition.json", dry_run=True)
        renderer.assert_not_called()

    def test_canonical_author_resource_uses_original_hash_and_destination_rules(self):
        raw = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'
        path = "practices/demo/poster.svg"
        self.write(path, raw)
        row = {"path": path, "sha256": digest(raw), "destination": "resources/poster.svg",
               "role": "editable-infographic", "recipients": ["alumnat"], "dependencies": []}
        with closing(artifact_handoff_v1.Workspace(str(self.root))) as workspace:
            result = practice_editions.author_resources(workspace, [row])
        self.assertEqual(result["alumnat"][0]["sha256"], digest(raw))
        self.assertEqual(result["docent"], [])
        self.assertEqual((self.root / path).read_bytes(), raw)

    def test_canonical_preparation_manifest_load_preserves_existing_snapshot_contract(self):
        helper = input_fixtures.InputPreparationTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        helper.manifest_path = "practices/demo/recursos.yml"
        helper.site["exclude"].append("practices/")
        helper.write_sources()
        with patch.object(input_preparation, "fetch", side_effect=AssertionError("No network")):
            resources = input_preparation.load(helper.root, helper.config_path, helper.sha)
        self.assertEqual(resources[0]["inventory"]["snapshot"], "sandbox/practiques/demo/recursos/2026-10-14")
        helper.site["exclude"].remove("practices/")
        helper.write_sources()
        with self.assertRaises(ValueError):
            input_preparation.load(helper.root, helper.config_path, helper.sha)

    def test_retained_source_alias_keeps_original_worker_receipts_and_ZIPs_exact(self):
        helper = retained_fixtures.RetainedIntakeTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        before = {row["pdf_receipt"]["path"]: (helper.root / row["pdf_receipt"]["path"]).read_bytes()
                  for row in helper.request["packages"]}
        archives = {row["archive"]["path"]: (helper.root / row["archive"]["path"]).read_bytes()
                    for row in helper.request["packages"]}
        old = helper.request["sources"][0]["path"]
        new = old.replace("practiques/", "practices/", 1)
        helper.write(new, (helper.root / old).read_bytes())
        helper.request["sources"].append(helper.pin(new))
        config = json.loads((helper.root / "_config.yml").read_bytes())
        config["exclude"].append("practices/")
        helper.write("_config.yml", json.dumps(config).encode())
        helper.save_request()
        subprocess.run(["git", "-C", str(helper.root), "add", "practices"], check=True)
        planned = helper.plan()
        self.assertIn(helper.pin(new), planned["plan"]["source_pins"])
        self.assertFalse(planned["publishes"] or planned["network"] or planned["credentials_resolved"])
        for path, raw in {**before, **archives}.items():
            self.assertEqual((helper.root / path).read_bytes(), raw)

    def test_original_archive_admission_refuses_an_unexcluded_canonical_source_tree(self):
        fixture = original_archive_fixtures.ArchiveFixture(self)
        fixture.write("practices/demo/ca/docent/LLEGIU-ME.md", b"Private source sentinel")
        with self.assertRaises(ValueError) as error:
            original_archive.plan(fixture.root, fixture.control, fixture.sha)
        self.assertEqual(error.exception.code, "original-archive-privacy")
        self.assertFalse((fixture.root / fixture.request["snapshot"]).exists())

    def test_source_policies_cannot_waive_the_canonical_root_or_grandfather_renames(self):
        policy = source_checks.default_policy("unaltremanual")
        policy["practice_roots"] = []
        effective = source_checks.effective_policy(policy)
        self.assertEqual(set(effective["practice_roots"]), set(editorial_sources.PRACTICE_ROOTS))
        row = {"kind": "blob", "mode": "100644", "object": "a" * 40}
        base = {"practiques/demo/data.gpkg": row}
        head = {"practices/demo/data.gpkg": row}
        result = source_checks.conservation_inventory(base, head, effective)
        self.assertEqual(result["state"], "fail")
        self.assertEqual(result["violations"][0]["path"], "practices/demo/data.gpkg")

    def test_context_inputs_remain_check_only_and_private_visuals_are_refused(self):
        snapshot = manual_context.Snapshot(None, self.root)
        for root in editorial_sources.PRACTICE_ROOTS:
            with self.subTest(root=root):
                with self.assertRaises(ValueError):
                    snapshot.public(root + "/demo/image.svg")
                self.assertEqual(snapshot.computation_input(root + "/demo/data.csv"), root + "/demo/data.csv")
        for path in ("practices", "practices/demo", "practices/demo/.secret"):
            with self.assertRaises(ValueError):
                snapshot.computation_input(path)

    def test_site_snapshot_rejects_canonical_private_leak_case_insensitively(self):
        self.write("_site/index.html", "<p>Public synthetic fixture</p>")
        self.assertTrue(manual_release.site_snapshot(self.root)["files"])
        self.write("_site/Practices/demo/private.md", "PRIVATE_CANONICAL_PRACTICE_SENTINEL")
        with self.assertRaisesRegex(manual_release.ManualReleaseError, "release-forbidden"):
            manual_release.site_snapshot(self.root)

    def test_scaffold_and_manifest_protect_all_source_roots_without_renaming_outputs(self):
        site = self.root / "new-manual"
        result = site_tools.new_web(site, site_profile_value="unaltremanual", title="Synthetic manual",
                                    default_lang="en", languages=["en"])
        self.assertTrue(result["ok"])
        config = yaml.safe_load((site / "_config.yml").read_bytes())
        self.assertTrue(set(editorial_sources.PRACTICE_ROOTS) <= {path.rstrip("/") for path in config["exclude"]})
        manifest = yaml.safe_load((ROOT / "mcp-factory.yml").read_bytes())["workspace_rule"]
        policies = {row["path"]: row for row in manifest["path_policies"]}
        for root in editorial_sources.PRACTICE_ROOTS:
            self.assertIn(root, manifest["source_paths"])
            self.assertEqual((policies[root]["git"], policies[root]["cleanup"]), ("versioned", "never"))
        self.assertIn("sandbox/practiques", manifest["generated_paths"])
        self.assertIn("dist/practiques", manifest["generated_paths"])
        self.assertNotIn("dist/practices", manifest["generated_paths"])
