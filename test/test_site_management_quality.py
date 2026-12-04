from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from unaltraweb_mcp import site_tools
from unaltraweb_mcp.processes import run_process


class SiteManagementQualityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.project = self.root / "site"
        site_tools.new_web(self.project, site_profile_value="unaltreselfie", title="Quality site")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_site_source_allowed_path_matrix_and_content_validation(self) -> None:
        valid = {
            "_pages/new.md": "---\ntitle: New\n---\nText\n",
            "_documentation/guide.html": "<p>Guide</p>\n",
            "_data/items.yml": "items: []\n",
            "_data/items.json": '{"items": []}\n',
            "_data/items.csv": "name,value\na,1\n",
            "context/policy.markdown": "# Policy\n",
        }
        for path, content in valid.items():
            with self.subTest(path=path):
                result = site_tools.site_source_write(self.project, path, content, create_only=True)
                self.assertTrue(result["ok"])
                self.assertTrue(result["dry_run"])

        invalid = [
            "Makefile",
            "Gemfile",
            ".github/workflows/deploy.yml",
            "_layouts/page.html",
            "_plugins/unsafe.rb",
            "_sass/theme.scss",
            "_bibliography/references.bib",
            "assets/image.svg",
            "_site/index.html",
            "tmp/output.md",
            "_data/script.py",
            "context/settings.yml",
            "../outside.md",
            "/tmp/outside.md",
        ]
        for path in invalid:
            with self.subTest(path=path), self.assertRaises(ValueError):
                site_tools.site_source_write(self.project, path, "text", create_only=True)

        with self.assertRaises(ValueError):
            site_tools.site_source_write(self.project, "_data/bad.json", "{", create_only=True)
        with self.assertRaises(ValueError):
            site_tools.site_source_write(self.project, "_data/bad.yml", "key: [", create_only=True)
        with self.assertRaises(ValueError):
            site_tools.site_source_write(self.project, "_pages/nul.md", "bad\x00value", create_only=True)

    def test_site_source_dry_run_cas_apply_and_delete(self) -> None:
        path = "_pages/en/index.md"
        before = site_tools.site_source_read(self.project, path)
        proposed = before["content"] + "\nUpdated.\n"

        dry_run = site_tools.site_source_write(
            self.project,
            path,
            proposed,
            expected_sha256=before["sha256"],
        )
        self.assertTrue(dry_run["diff"]["text"])
        self.assertEqual(site_tools.site_source_read(self.project, path)["sha256"], before["sha256"])

        applied = site_tools.site_source_write(
            self.project,
            path,
            proposed,
            expected_sha256=before["sha256"],
            dry_run=False,
        )
        self.assertEqual(site_tools.site_source_read(self.project, path)["sha256"], applied["sha256"])
        with self.assertRaises(RuntimeError):
            site_tools.site_source_write(
                self.project,
                path,
                proposed + "again\n",
                expected_sha256=before["sha256"],
                dry_run=False,
            )

        created = site_tools.site_source_write(
            self.project,
            "_pages/en/delete-me.md",
            "---\ntitle: Delete me\n---\n",
            create_only=True,
            dry_run=False,
        )
        delete_dry_run = site_tools.site_source_delete(
            self.project,
            "_pages/en/delete-me.md",
            expected_sha256=created["sha256"],
        )
        self.assertTrue(delete_dry_run["dry_run"])
        with self.assertRaises(RuntimeError):
            site_tools.site_source_delete(
                self.project,
                "_pages/en/delete-me.md",
                expected_sha256=created["sha256"],
                dry_run=False,
            )
        site_tools.site_source_delete(
            self.project,
            "_pages/en/delete-me.md",
            expected_sha256=created["sha256"],
            dry_run=False,
            confirm_delete=True,
        )
        self.assertFalse((self.project / "_pages/en/delete-me.md").exists())
        config_hash = site_tools.site_source_read(self.project, "_config.yml")["sha256"]
        with self.assertRaises(ValueError):
            site_tools.site_source_delete(self.project, "_config.yml", expected_sha256=config_hash)

    def test_site_source_rejects_symlinks_and_raced_updates(self) -> None:
        outside = self.root / "outside.md"
        outside.write_text("outside\n", encoding="utf-8")
        (self.project / "_pages/link.md").symlink_to(outside)
        with self.assertRaises(RuntimeError):
            site_tools.site_source_read(self.project, "_pages/link.md")

        path = "_pages/en/index.md"
        before = site_tools.site_source_read(self.project, path)
        original = site_tools._atomic_site_source_write

        def race(root_fd, relative, content, *, create_only, expected_sha256):
            (self.project / relative).write_text("raced\n", encoding="utf-8")
            return original(
                root_fd,
                relative,
                content,
                create_only=create_only,
                expected_sha256=expected_sha256,
            )

        with patch("unaltraweb_mcp.site_tools._atomic_site_source_write", side_effect=race):
            with self.assertRaisesRegex(RuntimeError, "changed after preflight"):
                site_tools.site_source_write(
                    self.project,
                    path,
                    before["content"] + "new\n",
                    expected_sha256=before["sha256"],
                    dry_run=False,
                )
        self.assertEqual((self.project / path).read_text(encoding="utf-8"), "raced\n")
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside\n")

    def test_site_source_write_rolls_back_directory_fsync_failures(self) -> None:
        path = "_pages/en/index.md"
        before = site_tools.site_source_read(self.project, path)
        original_fsync = os.fsync

        def fail_directory_fsync(file_descriptor):
            if stat.S_ISDIR(os.fstat(file_descriptor).st_mode):
                raise OSError("simulated directory fsync failure")
            return original_fsync(file_descriptor)

        with patch("unaltraweb_mcp.site_tools.os.fsync", side_effect=fail_directory_fsync):
            with self.assertRaisesRegex(OSError, "simulated directory fsync failure"):
                site_tools.site_source_write(
                    self.project,
                    path,
                    before["content"] + "changed\n",
                    expected_sha256=before["sha256"],
                    dry_run=False,
                )
        self.assertEqual(site_tools.site_source_read(self.project, path)["sha256"], before["sha256"])

        created_path = "_pages/en/fsync-failure.md"
        with patch("unaltraweb_mcp.site_tools.os.fsync", side_effect=fail_directory_fsync):
            with self.assertRaisesRegex(OSError, "simulated directory fsync failure"):
                site_tools.site_source_write(
                    self.project,
                    created_path,
                    "new source\n",
                    create_only=True,
                    dry_run=False,
                )
        self.assertFalse((self.project / created_path).exists())

    def test_site_source_detects_final_window_update_and_delete_edits(self) -> None:
        path = "_pages/en/index.md"
        before = site_tools.site_source_read(self.project, path)
        original_link = os.link
        update_raced = False

        def race_update(source, destination, *args, **kwargs):
            nonlocal update_raced
            if destination == "index.md" and not update_raced:
                update_raced = True
                backup = next((self.project / "_pages/en").glob(".unaltraweb-source-backup-*"))
                backup.write_text("final-window edit\n", encoding="utf-8")
            return original_link(source, destination, *args, **kwargs)

        with patch("unaltraweb_mcp.site_tools.os.link", side_effect=race_update):
            with self.assertRaisesRegex(RuntimeError, "final update window"):
                site_tools.site_source_write(
                    self.project,
                    path,
                    before["content"] + "proposed\n",
                    expected_sha256=before["sha256"],
                    dry_run=False,
                )
        self.assertEqual((self.project / path).read_text(encoding="utf-8"), "final-window edit\n")

        delete_path = "_pages/en/delete-race.md"
        created = site_tools.site_source_write(
            self.project,
            delete_path,
            "delete baseline\n",
            create_only=True,
            dry_run=False,
        )
        delete_raced = False

        def race_delete(source, destination, *args, **kwargs):
            nonlocal delete_raced
            if str(destination).endswith("-audit") and not delete_raced:
                delete_raced = True
                tombstone = next((self.project / "_pages/en").glob(".unaltraweb-source-delete-*"))
                tombstone.write_text("delete-window edit\n", encoding="utf-8")
            return original_link(source, destination, *args, **kwargs)

        with patch("unaltraweb_mcp.site_tools.os.link", side_effect=race_delete):
            with self.assertRaisesRegex(RuntimeError, "final delete window"):
                site_tools.site_source_delete(
                    self.project,
                    delete_path,
                    expected_sha256=created["sha256"],
                    dry_run=False,
                    confirm_delete=True,
                )
        self.assertEqual((self.project / delete_path).read_text(encoding="utf-8"), "delete-window edit\n")

    def test_site_source_rejects_special_oversize_and_non_strict_data(self) -> None:
        fifo = self.project / "_pages/fifo.md"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(ValueError, "regular file"):
            site_tools.site_source_read(self.project, "_pages/fifo.md")

        oversize = self.project / "_pages/oversize.md"
        with oversize.open("wb") as stream:
            stream.truncate(site_tools.SITE_SOURCE_MAX_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "byte limit"):
            site_tools.site_source_read(self.project, "_pages/oversize.md")

        with self.assertRaisesRegex(ValueError, "non-finite"):
            site_tools.site_source_write(self.project, "_data/nonfinite.json", '{"value": NaN}\n', create_only=True)
        with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
            site_tools.site_source_write(self.project, "_data/duplicate.yml", "value: one\nvalue: two\n", create_only=True)
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            site_tools.site_source_write(self.project, "_data/duplicate.json", '{"value": 1, "value": 2}\n', create_only=True)

    def test_profile_prune_empty_directory_cleanup_never_follows_symlinks(self) -> None:
        project = self.root / "prune-site"
        outside = self.root / "outside-content"
        (outside / "empty").mkdir(parents=True)
        project.mkdir()
        (project / "_pages").symlink_to(outside, target_is_directory=True)
        (project / "_posts").mkdir()
        (project / "_posts/outside").symlink_to(outside, target_is_directory=True)
        (project / "_chapters/empty/deep").mkdir(parents=True)
        (project / "_config.yml").write_text(
            "theme: unaltraweb\nunaltraweb:\n  site_profile: unaltreselfie\n",
            encoding="utf-8",
        )

        result = site_tools.profile_prune(project, dry_run=False, confirm_prune=True)

        self.assertTrue(result["ok"])
        self.assertEqual(set(result["empty_dirs_removed"]), {"_chapters/empty/deep", "_chapters/empty"})
        self.assertTrue((project / "_pages").is_symlink())
        self.assertTrue((project / "_posts/outside").is_symlink())
        self.assertTrue((outside / "empty").is_dir())

        protected = outside / "protected.md"
        protected.write_text("---\nprofiles: [unaltremanual]\n---\nProtected\n", encoding="utf-8")
        raced_plan = {
            "project": str(project),
            "site_profile": "unaltreselfie",
            "candidate_count": 1,
            "candidates": [{"path": "_posts/outside/protected.md", "profiles": ["unaltremanual"], "title": ""}],
            "kept_profiled_count": 0,
            "kept_profiled_sample": [],
            "unprofiled_count": 0,
            "unprofiled_sample": [],
            "rule": "test plan",
        }
        with patch("unaltraweb_mcp.site_tools.profile_prune_plan", return_value=raced_plan):
            confined = site_tools.profile_prune(project, dry_run=False, confirm_prune=True)
        self.assertEqual(confined["deleted"], [])
        self.assertEqual(confined["skipped"][0]["path"], "_posts/outside/protected.md")
        self.assertTrue(protected.is_file())

    def test_scaffold_sync_updates_baseline_files_and_never_overwrites_conflicts(self) -> None:
        original_payloads = site_tools._managed_scaffold_payloads(self.project)
        updated_payloads = dict(original_payloads)
        updated_payloads[Path("Makefile")] += b"\n# package update\n"

        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated_payloads):
            dry_run = site_tools.scaffold_sync(self.project)
            self.assertEqual([item["path"] for item in dry_run["updates"]], ["Makefile"])
            self.assertFalse(dry_run["applied"])
            applied = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)
            self.assertTrue(applied["applied"])
        self.assertTrue((self.project / "Makefile").read_bytes().endswith(b"# package update\n"))

        conflict_site = self.root / "conflict"
        site_tools.new_web(conflict_site)
        (conflict_site / "Makefile").write_text("locally edited\n", encoding="utf-8")
        gemfile_before = (conflict_site / "Gemfile").read_bytes()
        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated_payloads):
            conflict = site_tools.scaffold_sync(conflict_site, dry_run=False, confirm_sync=True)
        self.assertFalse(conflict["ok"])
        self.assertFalse(conflict["applied"])
        self.assertEqual((conflict_site / "Makefile").read_text(encoding="utf-8"), "locally edited\n")
        self.assertEqual((conflict_site / "Gemfile").read_bytes(), gemfile_before)

    def prepare_reviewed_workflow_hotfix(self):
        # This is the exact historical caller, not today's scaffold with old pins.
        old = (Path(__file__).parent / "fixtures/deploy-provenance-86-before.yml").read_bytes()
        self.assertEqual(hashlib.sha256(old).hexdigest(), "a789870542614d5817d30ea4328c7d1ad38d27443c009c68a48ad5aaa3106b8e")
        changed = old.replace(b"02af70001bf8085af860fd57f8d7e75ec96a89c7", b"0845277b9ddd7c7b5bdcf5d6459846a1958970f3")
        self.assertEqual(hashlib.sha256(changed).hexdigest(), "c632a548d0782867be20a2a52fe03469cf63066b7364bace77fd54a226cb3b18")
        target = self.project / ".github/workflows/deploy.yml"
        target.write_bytes(changed)
        manifest_path = self.project / site_tools.SCAFFOLD_MANIFEST_PATH
        manifest = json.loads(manifest_path.read_text())
        manifest["files"][".github/workflows/deploy.yml"] = hashlib.sha256(old).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        return target

    def test_scaffold_sync_migrates_only_the_exact_reviewed_hotfix(self) -> None:
        target = self.prepare_reviewed_workflow_hotfix()
        author = self.project / "author-note.md"
        author.write_text("Retain this authored text.\n")
        plan = site_tools.scaffold_sync(self.project)
        self.assertTrue(plan["ok"], plan["conflicts"])
        self.assertEqual([row["id"] for row in plan["migrations"]], ["deploy-provenance-86"])
        self.assertEqual([row["path"] for row in plan["updates"]], [".github/workflows/deploy.yml"])
        result = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True, expected_plan_sha256=plan["plan_sha256"])
        self.assertTrue(result["applied"])
        self.assertEqual(target.read_bytes(), site_tools._managed_scaffold_payloads(self.project)[Path(".github/workflows/deploy.yml")])
        self.assertEqual(author.read_text(), "Retain this authored text.\n")

    def test_workflow_hotfix_with_additional_edits_remains_a_conflict(self) -> None:
        target = self.prepare_reviewed_workflow_hotfix()
        target.write_bytes(target.read_bytes() + b"\n# author customization\n")
        before = target.read_bytes()
        result = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)
        self.assertFalse(result["ok"])
        self.assertFalse(result["applied"])
        self.assertEqual(result["migrations"], [])
        self.assertEqual(target.read_bytes(), before)

    def test_migration_authority_is_bound_to_the_reviewed_plan(self) -> None:
        self.prepare_reviewed_workflow_hotfix()
        reviewed = site_tools.scaffold_sync(self.project)
        with patch("unaltraweb_mcp.distribution.deployment_contract", return_value={"caller_migrations": []}):
            withdrawn = site_tools.scaffold_sync(self.project)
        self.assertNotEqual(reviewed["plan_sha256"], withdrawn["plan_sha256"])
        self.assertFalse(withdrawn["ok"])

    def test_historical_hotfix_fixture_does_not_render_the_current_scaffold(self) -> None:
        fixture = Path(__file__).parent / "fixtures/deploy-provenance-86-before.yml"
        original = fixture.read_bytes()
        with patch("unaltraweb_mcp.site_tools._render_scaffold_template",
                   side_effect=AssertionError("Do not reconstruct history from the current scaffold")):
            target = self.prepare_reviewed_workflow_hotfix()
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(),
                         "c632a548d0782867be20a2a52fe03469cf63066b7364bace77fd54a226cb3b18")
        self.assertEqual(fixture.read_bytes(), original)
        manifest = json.loads((self.project / site_tools.SCAFFOLD_MANIFEST_PATH).read_text())
        self.assertEqual(manifest["files"][".github/workflows/deploy.yml"],
                         "a789870542614d5817d30ea4328c7d1ad38d27443c009c68a48ad5aaa3106b8e")

    def test_historical_hotfix_fixture_tampering_refuses_before_mutation(self) -> None:
        fixture = Path(__file__).parent / "fixtures/deploy-provenance-86-before.yml"
        target = self.project / ".github/workflows/deploy.yml"
        manifest = self.project / site_tools.SCAFFOLD_MANIFEST_PATH
        before = (target.read_bytes(), manifest.read_bytes())
        original_read = Path.read_bytes

        def altered(path):
            value = original_read(path)
            return value + b"# not the historical caller\n" if path == fixture else value

        with patch.object(Path, "read_bytes", altered):
            with self.assertRaises(AssertionError):
                self.prepare_reviewed_workflow_hotfix()
        self.assertEqual((target.read_bytes(), manifest.read_bytes()), before)

    def test_scaffold_sync_rejects_manual_output_config_races_before_any_managed_write(self) -> None:
        replacements = [
            ("output: assets/pdf/manual-{lang}.pdf", "output: downloads/raced-{lang}.pdf"),
            ("cover_output: assets/img/manual-cover-{lang}.png", "cover_output: covers/raced-{lang}.png"),
        ]
        for index, (original, replacement) in enumerate(replacements):
            with self.subTest(config_key=original.split(":", 1)[0]):
                project = self.root / f"config-lock-race-{index}"
                site_tools.new_web(project, site_profile_value="unaltremanual")
                managed_paths = [*site_tools.SCAFFOLD_MANAGED_PATHS, site_tools.SCAFFOLD_MANIFEST_PATH]
                managed_before = {path: (project / path).read_bytes() for path in managed_paths}
                config_path = project / "_config.yml"
                original_flock = site_tools.fcntl.flock
                raced = False

                def race_before_lock(file_descriptor, operation):
                    nonlocal raced
                    if operation == site_tools.fcntl.LOCK_EX and not raced:
                        text = config_path.read_text(encoding="utf-8")
                        self.assertIn(original, text)
                        config_path.write_text(text.replace(original, replacement), encoding="utf-8")
                        raced = True
                    return original_flock(file_descriptor, operation)

                with patch("unaltraweb_mcp.site_tools.fcntl.flock", side_effect=race_before_lock):
                    with self.assertRaisesRegex(RuntimeError, "_config.yml changed after scaffold_sync preflight"):
                        site_tools.scaffold_sync(project, dry_run=False, confirm_sync=True)

                self.assertTrue(raced)
                self.assertIn(replacement, config_path.read_text(encoding="utf-8"))
                self.assertEqual({path: (project / path).read_bytes() for path in managed_paths}, managed_before)
                self.assertFalse(list(project.rglob(".unaltraweb-scaffold-*")))

    def test_scaffold_sync_rolls_back_if_cover_config_changes_before_manifest_commit(self) -> None:
        project = self.root / "config-manifest-race"
        site_tools.new_web(project, site_profile_value="unaltremanual")
        managed_paths = [*site_tools.SCAFFOLD_MANAGED_PATHS, site_tools.SCAFFOLD_MANIFEST_PATH]
        managed_before = {path: (project / path).read_bytes() for path in managed_paths}
        payloads = site_tools._managed_scaffold_payloads(project)
        updated = dict(payloads)
        updated[Path("Makefile")] += b"\n# package transaction\n"
        config_path = project / "_config.yml"
        original_verify = site_tools._verify_applied_managed_transaction
        raced = False

        def race_before_manifest(applied):
            nonlocal raced
            original_verify(applied)
            if not raced:
                text = config_path.read_text(encoding="utf-8")
                original = "cover_output: assets/img/manual-cover-{lang}.png"
                replacement = "cover_output: covers/raced-{lang}.png"
                self.assertIn(original, text)
                config_path.write_text(text.replace(original, replacement), encoding="utf-8")
                raced = True

        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated), patch(
            "unaltraweb_mcp.site_tools._verify_applied_managed_transaction",
            side_effect=race_before_manifest,
        ):
            with self.assertRaisesRegex(RuntimeError, "_config.yml changed before scaffold_sync manifest commit"):
                site_tools.scaffold_sync(project, dry_run=False, confirm_sync=True)

        self.assertTrue(raced)
        self.assertIn("cover_output: covers/raced-{lang}.png", config_path.read_text(encoding="utf-8"))
        self.assertEqual({path: (project / path).read_bytes() for path in managed_paths}, managed_before)
        self.assertFalse(list(project.rglob(".unaltraweb-scaffold-*")))

    def test_scaffold_sync_creates_only_new_missing_managed_paths(self) -> None:
        manifest_path = self.project / ".unaltraweb/scaffold.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        missing_paths = [
            ".gitignore",
            ".github/CONTRIBUTING.md",
            ".github/dependabot.yml",
            ".github/pull_request_template.md",
        ]
        for path in missing_paths:
            manifest["files"].pop(path)
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        for path in missing_paths:
            (self.project / path).unlink()

        result = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        self.assertTrue(result["applied"])
        self.assertEqual(
            [item["path"] for item in result["creates"]],
            missing_paths,
        )
        payloads = site_tools._managed_scaffold_payloads(self.project)
        for path in missing_paths:
            self.assertEqual((self.project / path).read_bytes(), payloads[Path(path)])

    def test_scaffold_sync_adopts_exact_new_package_bytes_over_an_old_baseline(self) -> None:
        target = Path("Gemfile")
        target_path = self.project / target
        before = target_path.read_bytes()
        before_inode = target_path.stat().st_ino
        manifest_path = self.project / site_tools.SCAFFOLD_MANIFEST_PATH
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"][target.as_posix()] = hashlib.sha256(b"old package bytes\n").hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        dry_run = site_tools.scaffold_sync(self.project)

        self.assertTrue(dry_run["ok"], dry_run["conflicts"])
        self.assertIn(target.as_posix(), dry_run["adopted"])
        self.assertEqual(dry_run["updates"], [])
        applied = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)
        self.assertTrue(applied["applied"])
        self.assertEqual(target_path.read_bytes(), before)
        self.assertEqual(target_path.stat().st_ino, before_inode)
        updated_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(updated_manifest["files"][target.as_posix()], hashlib.sha256(before).hexdigest())

    def test_scaffold_sync_migrates_the_previous_managed_set_atomically(self) -> None:
        manifest_path = self.project / site_tools.SCAFFOLD_MANIFEST_PATH
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        new_paths = [".github/CONTRIBUTING.md", ".github/dependabot.yml"]
        for path in new_paths:
            manifest["files"].pop(path)
            (self.project / path).unlink()
        changed_paths = ["Gemfile", "Gemfile.lock", ".github/pull_request_template.md", ".github/workflows/deploy.yml"]
        for path in changed_paths:
            previous = f"previous package payload for {path}\n".encode()
            (self.project / path).write_bytes(previous)
            manifest["files"][path] = hashlib.sha256(previous).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        dry_run = site_tools.scaffold_sync(self.project)

        self.assertTrue(dry_run["ok"], dry_run["conflicts"])
        self.assertEqual([item["path"] for item in dry_run["creates"]], new_paths)
        self.assertEqual([item["path"] for item in dry_run["updates"]], changed_paths)
        applied = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)
        self.assertTrue(applied["applied"])
        payloads = site_tools._managed_scaffold_payloads(self.project)
        for path, payload in payloads.items():
            self.assertEqual((self.project / path).read_bytes(), payload)

    def test_scaffold_sync_rejects_a_project_owned_new_managed_path(self) -> None:
        path = ".github/CONTRIBUTING.md"
        manifest_path = self.project / site_tools.SCAFFOLD_MANIFEST_PATH
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"].pop(path)
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (self.project / path).write_text("project-owned collaboration policy\n", encoding="utf-8")

        result = site_tools.scaffold_sync(self.project)

        self.assertFalse(result["ok"])
        self.assertEqual([item["path"] for item in result["conflicts"]], [path])

    def test_scaffold_sync_retires_paths_that_are_no_longer_package_managed(self) -> None:
        manifest_path = self.project / ".unaltraweb/scaffold.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"]["project-owned.txt"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        result = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        self.assertEqual(result["retired"], ["project-owned.txt"])
        updated = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertNotIn("project-owned.txt", updated["files"])

    def test_scaffold_sync_retires_an_edited_legacy_file_without_touching_it(self) -> None:
        retired_relative = ".unaltraweb/legacy-runtime.sh"
        retired_path = self.project / retired_relative
        original = b"package-owned legacy runtime\n"
        edited = original + b"\n# project-owned customization\n"
        retired_path.write_bytes(edited)
        manifest_path = self.project / ".unaltraweb/scaffold.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"][retired_relative] = hashlib.sha256(original).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        result = site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        self.assertTrue(result["applied"])
        self.assertEqual(result["retired"], [retired_relative])
        self.assertEqual(retired_path.read_bytes(), edited)
        updated = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertNotIn(retired_relative, updated["files"])

    def test_scaffold_sync_rechecks_every_target_before_applying(self) -> None:
        payloads = site_tools._managed_scaffold_payloads(self.project)
        updated = dict(payloads)
        updated[Path("Makefile")] += b"\n# update one\n"
        updated[Path("Gemfile")] += b"\n# update two\n"
        gemfile_before = (self.project / "Gemfile").read_bytes()
        original_recheck = site_tools._recheck_scaffold_sync

        def race(root_fd, plan):
            (self.project / "Makefile").write_text("raced local edit\n", encoding="utf-8")
            return original_recheck(root_fd, plan)

        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated), patch(
            "unaltraweb_mcp.site_tools._recheck_scaffold_sync",
            side_effect=race,
        ):
            with self.assertRaisesRegex(RuntimeError, "changed after scaffold_sync preflight"):
                site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        self.assertEqual((self.project / "Makefile").read_text(encoding="utf-8"), "raced local edit\n")
        self.assertEqual((self.project / "Gemfile").read_bytes(), gemfile_before)

    def test_scaffold_sync_rolls_back_all_files_and_manifest_on_apply_failure(self) -> None:
        payloads = site_tools._managed_scaffold_payloads(self.project)
        updated = dict(payloads)
        updated[Path("Makefile")] += b"\n# transaction one\n"
        updated[Path("Gemfile")] += b"\n# transaction two\n"
        before = {
            path: (self.project / path).read_bytes()
            for path in [Path("Makefile"), Path("Gemfile"), site_tools.SCAFFOLD_MANIFEST_PATH]
        }
        original_commit = site_tools._commit_staged_managed_write

        def fail_second(staged, *, expected_sha256=""):
            if staged["relative"] == Path("Gemfile"):
                raise RuntimeError("injected second-file failure")
            return original_commit(staged, expected_sha256=expected_sha256)

        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated), patch(
            "unaltraweb_mcp.site_tools._commit_staged_managed_write",
            side_effect=fail_second,
        ):
            with self.assertRaisesRegex(RuntimeError, "injected second-file failure"):
                site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        for path, content in before.items():
            self.assertEqual((self.project / path).read_bytes(), content)
        self.assertFalse(list(self.project.rglob(".unaltraweb-scaffold-*")))

    def test_scaffold_sync_preserves_a_final_window_local_edit(self) -> None:
        payloads = site_tools._managed_scaffold_payloads(self.project)
        updated = dict(payloads)
        updated[Path("Makefile")] += b"\n# proposed package update\n"
        manifest_before = (self.project / site_tools.SCAFFOLD_MANIFEST_PATH).read_bytes()
        original_link = os.link
        raced = False

        def race_managed_update(source, destination, *args, **kwargs):
            nonlocal raced
            if destination == "Makefile" and not raced:
                raced = True
                backup = next(self.project.glob(".unaltraweb-scaffold-backup-*"))
                backup.write_text("final managed edit\n", encoding="utf-8")
            return original_link(source, destination, *args, **kwargs)

        with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated), patch(
            "unaltraweb_mcp.site_tools.os.link",
            side_effect=race_managed_update,
        ):
            with self.assertRaisesRegex(RuntimeError, "final scaffold_sync window"):
                site_tools.scaffold_sync(self.project, dry_run=False, confirm_sync=True)

        self.assertEqual((self.project / "Makefile").read_text(encoding="utf-8"), "final managed edit\n")
        self.assertEqual((self.project / site_tools.SCAFFOLD_MANIFEST_PATH).read_bytes(), manifest_before)

    def test_scaffold_sync_rechecks_unchanged_and_adopted_files_before_manifest_commit(self) -> None:
        for state, target_name in [("unchanged", "Gemfile"), ("adopted", ".gitignore")]:
            with self.subTest(state=state):
                project = self.root / f"final-recheck-{state}"
                site_tools.new_web(project)
                manifest_path = project / site_tools.SCAFFOLD_MANIFEST_PATH
                if state == "adopted":
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest["files"].pop(target_name)
                    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                manifest_before = manifest_path.read_bytes()
                makefile_before = (project / "Makefile").read_bytes()
                payloads = site_tools._managed_scaffold_payloads(project)
                updated = dict(payloads)
                updated[Path("Makefile")] += b"\n# package transaction\n"
                original_verify = site_tools._verify_applied_managed_transaction
                raced = False

                def race_before_manifest(applied):
                    nonlocal raced
                    original_verify(applied)
                    if not raced:
                        raced = True
                        (project / target_name).write_text(f"raced {state}\n", encoding="utf-8")

                with patch("unaltraweb_mcp.site_tools._managed_scaffold_payloads", return_value=updated), patch(
                    "unaltraweb_mcp.site_tools._verify_applied_managed_transaction",
                    side_effect=race_before_manifest,
                ):
                    with self.assertRaisesRegex(RuntimeError, "before scaffold_sync manifest commit"):
                        site_tools.scaffold_sync(project, dry_run=False, confirm_sync=True)

                self.assertEqual((project / target_name).read_text(encoding="utf-8"), f"raced {state}\n")
                self.assertEqual((project / "Makefile").read_bytes(), makefile_before)
                self.assertEqual(manifest_path.read_bytes(), manifest_before)

    def test_new_web_publishes_scaffold_manifest_last(self) -> None:
        project = self.root / "manifest-last"
        created: list[Path] = []
        original_create = site_tools._create_scaffold_file

        def record(root_fd, relative, content):
            created.append(relative)
            return original_create(root_fd, relative, content)

        with patch("unaltraweb_mcp.site_tools._create_scaffold_file", side_effect=record):
            site_tools.new_web(project)

        self.assertEqual(created[-1], site_tools.SCAFFOLD_MANIFEST_PATH)

    def test_site_doctor_is_strict_offline_and_inventories_overrides(self) -> None:
        (self.project / "_layouts").mkdir()
        (self.project / "_layouts/custom.html").write_text("custom\n", encoding="utf-8")

        result = site_tools.site_doctor(self.project)

        self.assertTrue(result["ok"], result["findings"])
        self.assertTrue(result["offline"])
        self.assertTrue(result["read_only"])
        self.assertIn("_layouts/custom.html", result["checks"]["core_overrides"]["files"])
        self.assertIn("UW-SITE-SCAFFOLD-DRIFT", {item["code"] for item in result["findings"]})

        (self.project / "_config.yml").write_text("title: one\ntitle: two\n", encoding="utf-8")
        invalid = site_tools.site_doctor(self.project)
        self.assertFalse(invalid["ok"])
        parse = next(item for item in invalid["findings"] if item["code"] == "UW-SITE-CONFIG-PARSE")
        self.assertEqual(parse["severity"], "error")

    def test_companion_gate_requires_a_verifiable_provider_receipt(self) -> None:
        source = self.project / "charts/example.vl.json"
        output = self.project / "assets/charts/example.svg"
        data = self.project / "assets/charts/example.csv"
        extra = self.project / "assets/charts/extra.csv"
        source.parent.mkdir(parents=True)
        output.parent.mkdir(parents=True)
        source.write_text('{"data": {"url": "assets/charts/example.csv"}, "mark": "bar"}\n', encoding="utf-8")
        output.write_text("<svg/>\n", encoding="utf-8")
        data.write_text("value\n1\n", encoding="utf-8")
        extra.write_text("label\na\n", encoding="utf-8")
        (self.project / ".vegavisuals.yml").write_text(
            "inputs:\n  - assets/charts/extra.csv\nvisualizations:\n  - source: charts/example.vl.json\n    output: assets/charts/example.svg\n",
            encoding="utf-8",
        )

        missing = site_tools.visualization_status(self.project, self.root)
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["receipt"]["state"], "missing")

        inputs = site_tools._companion_input_paths(self.project, "vegavisuals")
        self.assertIn(source, inputs)
        selected = site_tools.component("vegavisuals")
        receipt = {
            "schema_version": 1,
            "provider": "vegavisuals",
            "provider_version": selected["version"],
            "release": selected["release"],
            "request_sha256": site_tools._companion_request_sha256(self.project, "vegavisuals", inputs),
            "ok": True,
            "inputs": [{"path": "assets/charts/extra.csv", "sha256": site_tools._source_hash(extra.read_bytes())}],
            "artifacts": [{"path": "assets/charts/example.svg", "sha256": site_tools._source_hash(output.read_bytes())}],
        }
        receipt_path = self.project / ".unaltraweb/receipts/vegavisuals.json"
        receipt_path.parent.mkdir(parents=True)
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        omitted = site_tools.visualization_status(self.project, self.root)
        self.assertFalse(omitted["ok"])
        self.assertEqual(omitted["receipt"]["state"], "mismatch")
        receipt["inputs"].append({"path": "assets/charts/example.csv", "sha256": site_tools._source_hash(data.read_bytes())})
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        self.assertTrue(site_tools.visualization_status(self.project, self.root)["ok"])

        data.write_text("value\n2\n", encoding="utf-8")
        stale_data = site_tools.visualization_status(self.project, self.root)
        self.assertFalse(stale_data["ok"])
        self.assertEqual(stale_data["receipt"]["state"], "invalid")
        data.write_text("value\n1\n", encoding="utf-8")

        source.write_text('{"mark": "line"}\n', encoding="utf-8")
        stale = site_tools.visualization_status(self.project, self.root)
        self.assertFalse(stale["ok"])
        self.assertEqual(stale["receipt"]["state"], "mismatch")
        with patch("unaltraweb_mcp.site_tools.run_make") as run_make:
            blocked = site_tools.build_site(self.project, self.root)
        self.assertFalse(blocked["ok"])
        run_make.assert_not_called()

    def test_vegavisuals_dependency_discovery_rejects_unverifiable_urls_and_deep_specs(self) -> None:
        source = self.project / "assets/charts/unsafe.vl.json"
        source.parent.mkdir(parents=True)
        (self.project / ".vegavisuals.yml").write_text(
            "visualizations:\n  - source: assets/charts/unsafe.vl.json\n    output: assets/charts/unsafe.svg\n",
            encoding="utf-8",
        )
        cases = {
            "remote": {"data": {"url": "https://example.org/data.csv"}, "mark": "bar"},
            "dynamic": {"data": {"url": {"signal": "dataset"}}, "mark": "bar"},
            "escaping": {"data": {"url": "../outside.csv"}, "mark": "bar"},
        }
        for name, specification in cases.items():
            with self.subTest(name=name):
                source.write_text(json.dumps(specification), encoding="utf-8")
                status = site_tools.visualization_status(self.project, self.root)
                self.assertFalse(status["ok"])
                self.assertEqual(status["receipt"]["state"], "invalid")

        specification: dict[str, object] = {"data": {"url": "assets/charts/data.csv"}}
        for _ in range(site_tools.COMPANION_JSON_MAX_DEPTH + 1):
            specification = {"layer": [specification]}
        source.write_text(json.dumps(specification), encoding="utf-8")
        deep = site_tools.visualization_status(self.project, self.root)
        self.assertFalse(deep["ok"])
        self.assertIn("inspection limit", deep["receipt"]["error"])

    def test_site_check_requires_fresh_diagrams_and_exact_diavisuals_receipt(self) -> None:
        source = self.project / "assets/diagrams/flow.mmd"
        output = Path(str(source) + ".svg")
        source.parent.mkdir(parents=True)
        source.write_text("flowchart LR\n  A --> B\n", encoding="utf-8")
        output.write_text("<svg/>\n", encoding="utf-8")

        with patch("unaltraweb_mcp.site_tools.manual_computation_status", return_value={"ok": True}), patch(
            "unaltraweb_mcp.site_tools.web_capture_status", return_value={"ok": True}
        ):
            missing = site_tools.site_check(self.project, self.root)
        self.assertFalse(missing["ok"])
        self.assertFalse(missing["diagrams"]["ok"])
        self.assertEqual(missing["diagrams"]["receipt"]["state"], "missing")

        sources = site_tools._companion_input_paths(self.project, "diavisuals")
        selected = site_tools.component("diavisuals")
        receipt = {
            "schema_version": 1,
            "provider": "diavisuals",
            "provider_version": selected["version"],
            "release": selected["release"],
            "request_sha256": site_tools._companion_request_sha256(self.project, "diavisuals", sources),
            "ok": True,
            "inputs": [],
            "artifacts": [{"path": "assets/diagrams/flow.mmd.svg", "sha256": site_tools._source_hash(output.read_bytes())}],
        }
        receipt_path = self.project / ".unaltraweb/receipts/diavisuals.json"
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        with patch("unaltraweb_mcp.site_tools.manual_computation_status", return_value={"ok": True}), patch(
            "unaltraweb_mcp.site_tools.web_capture_status", return_value={"ok": True}
        ):
            verified = site_tools.site_check(self.project, self.root)
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["diagrams"]["ok"])

        output_mtime = output.stat().st_mtime_ns
        os.utime(source, ns=(output_mtime + 1_000_000, output_mtime + 1_000_000))
        with patch("unaltraweb_mcp.site_tools.manual_computation_status", return_value={"ok": True}), patch(
            "unaltraweb_mcp.site_tools.web_capture_status", return_value={"ok": True}
        ):
            stale = site_tools.site_check(self.project, self.root)
        self.assertFalse(stale["ok"])
        self.assertTrue(stale["diagrams"]["receipt"]["ok"])
        self.assertEqual(stale["diagrams"]["sources"][0]["state"], "stale")
        source_mtime = source.stat().st_mtime_ns
        os.utime(output, ns=(source_mtime + 1_000_000, source_mtime + 1_000_000))

        receipt["inputs"] = [{"path": "assets/diagrams/flow.mmd", "sha256": site_tools._source_hash(source.read_bytes())}]
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        with patch("unaltraweb_mcp.site_tools.manual_computation_status", return_value={"ok": True}), patch(
            "unaltraweb_mcp.site_tools.web_capture_status", return_value={"ok": True}
        ):
            extra_input = site_tools.site_check(self.project, self.root)
        self.assertFalse(extra_input["ok"])
        self.assertEqual(extra_input["diagrams"]["receipt"]["state"], "mismatch")

    def test_html_audit_covers_local_quality_without_fetching_external_links(self) -> None:
        site = self.project / "_site"
        (site / "about").mkdir(parents=True)
        (site / "assets").mkdir()
        (site / "assets/app.js").write_text("", encoding="utf-8")
        (site / "index.html").write_text(
            '<!doctype html><html lang="en"><head><title>Home</title><script src="/assets/app.js"></script></head>'
            '<body><a href="/about/#team">About</a><a href="https://example.com/x">External</a>'
            '<img src="/assets/app.js" alt=""></body></html>',
            encoding="utf-8",
        )
        (site / "about/index.html").write_text(
            '<!doctype html><html lang="en"><head><title>About</title></head><body><h1 id="team">Team</h1></body></html>',
            encoding="utf-8",
        )

        clean = site_tools.html_audit(self.project)
        self.assertTrue(clean["ok"], clean["findings"])
        self.assertEqual(clean["external_fetches"], 0)
        self.assertEqual(clean["external_links"][0]["url"], "https://example.com/x")

        (site / "index.html").write_text(
            '<html><head><title></title></head><body><div id="same"></div><div id="same"></div>'
            '<img src="/missing.png"><a href="/about/#missing">Bad</a>{{ unresolved }}</body></html>',
            encoding="utf-8",
        )
        broken = site_tools.html_audit(self.project)
        codes = {finding["code"] for finding in broken["findings"]}
        self.assertFalse(broken["ok"])
        self.assertTrue({"UW-HTML-DUPLICATE-ID", "UW-HTML-UNRESOLVED-LIQUID", "UW-HTML-IMG-ALT", "UW-HTML-TITLE", "UW-HTML-LANG", "UW-HTML-INTERNAL-TARGET", "UW-HTML-FRAGMENT"}.issubset(codes))
        doctor = site_tools.site_doctor(self.project)
        self.assertFalse(doctor["ok"])
        self.assertIn("UW-SITE-HTML-AUDIT", {finding["code"] for finding in doctor["findings"]})

    def test_html_audit_and_doctor_fail_explicitly_for_missing_or_unknown_required_state(self) -> None:
        missing = site_tools.html_audit(self.project)
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["findings"][0]["code"], "UW-HTML-SITE-MISSING")

        source = self.project / "_chapters/example.py"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("print('example')\n", encoding="utf-8")
        doctor = site_tools.site_doctor(self.project)
        self.assertFalse(doctor["ok"])
        freshness = next(finding for finding in doctor["findings"] if finding["code"] == "UW-SITE-COMPUTATIONS-FRESHNESS")
        self.assertEqual(freshness["severity"], "error")

    def test_bounded_process_runner_times_out_process_group_and_caps_output(self) -> None:
        timed = run_process(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout_seconds=0.1,
        )
        self.assertTrue(timed.timed_out)
        self.assertEqual(timed.returncode, 124)

        output = run_process(
            [sys.executable, "-c", "import sys; sys.stdout.write('x' * 10000); sys.stderr.write('y' * 10000)"],
            timeout_seconds=2,
            output_limit=128,
        )
        self.assertEqual(output.returncode, 0)
        self.assertEqual(len(output.stdout.encode()), 128)
        self.assertEqual(len(output.stderr.encode()), 128)
        self.assertTrue(output.stdout_truncated)
        self.assertTrue(output.stderr_truncated)

    def test_timed_out_worker_cleanup_is_scoped_to_invocation_labels(self) -> None:
        timed_out = site_tools.ProcessResult(
            args=["make"], returncode=124, stdout="", stderr="timeout", timed_out=True,
            stdout_truncated=False, stderr_truncated=False,
        )
        listed = site_tools.ProcessResult(
            args=["docker"], returncode=0, stdout="a" * 64 + "\n", stderr="", timed_out=False,
            stdout_truncated=False, stderr_truncated=False,
        )
        removed = site_tools.ProcessResult(
            args=["docker"], returncode=0, stdout="", stderr="", timed_out=False,
            stdout_truncated=False, stderr_truncated=False,
        )
        observed = []
        def inspect_owned(cid):
            if observed:
                return None
            observed.append(cid)
            env = run.call_args_list[0].kwargs["env"]
            return {"id": cid, "factory": "unaltraweb", "role": env["UNALTRAWEB_WORKER_ROLE"],
                    "project_id": env["UNALTRAWEB_WORKER_PROJECT"], "worker_token": env["UNALTRAWEB_WORKER_TOKEN"]}
        with patch("unaltraweb_mcp.site_tools.run_process", side_effect=[timed_out, listed, removed, removed]) as run, patch(
            "unaltraweb_mcp.runtime_lifecycle.inspect_container", side_effect=inspect_owned,
        ):
            result = site_tools.run_factory_make(
                self.root / "factory",
                self.project,
                "manual-compute-render",
                timeout_seconds=0.1,
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["worker_cleanup"]["removed"], ["a" * 64])
        self.assertTrue(result["worker_cleanup"]["resources_released"])
        make_env = run.call_args_list[0].kwargs["env"]
        self.assertEqual(make_env["UNALTRAWEB_WORKER_ROLE"], "computation")
        list_command = run.call_args_list[1].args[0]
        self.assertEqual(list_command[:3], ["docker", "ps", "-aq"])
        for label in [
            site_tools.WORKER_FACTORY_LABEL,
            site_tools.WORKER_ROLE_LABEL,
            site_tools.WORKER_PROJECT_LABEL,
            site_tools.WORKER_TOKEN_LABEL,
        ]:
            self.assertTrue(any(label in value for value in list_command))
        self.assertEqual(run.call_args_list[2].args[0], ["docker", "rm", "-f", "a" * 64])

    def test_worker_disappearing_after_inventory_is_not_an_unverified_removal_target(self) -> None:
        def result(stdout):
            return site_tools.ProcessResult(args=["docker"], returncode=0, stdout=stdout, stderr="", timed_out=False,
                                            stdout_truncated=False, stderr_truncated=False)
        with patch("unaltraweb_mcp.site_tools.run_process", side_effect=[result("a" * 64), result("")]) as run, \
                patch("unaltraweb_mcp.runtime_lifecycle.inspect_container", return_value=None), \
                patch("unaltraweb_mcp.runtime_identity.active_runtime", return_value=None):
            cleanup = site_tools._cleanup_timed_out_workers(role="practice-verifier", project_id="b" * 16, token="c" * 32,
                                                           expected_image_id="sha256:" + "d" * 64, session_id="")
        self.assertTrue(cleanup["ok"] and cleanup["resources_released"])
        self.assertEqual(cleanup["removed"], [])
        self.assertEqual([call.args[0][:3] for call in run.call_args_list], [["docker", "ps", "-aq"], ["docker", "ps", "-aq"]])

    def test_http_check_uses_only_owned_preview_origin_and_rejects_hostile_scope(self) -> None:
        _, project_id, _ = site_tools._preview_identity(self.project)
        info = {
            "Config": {"Labels": {
                site_tools.PREVIEW_FACTORY_LABEL: "unaltraweb",
                site_tools.PREVIEW_ROLE_LABEL: "preview",
                site_tools.PREVIEW_PROJECT_LABEL: project_id,
                site_tools.PREVIEW_PORT_LABEL: "4000",
                site_tools.PREVIEW_PROFILE_LABEL: "",
                site_tools.PREVIEW_PATH_LABEL: "/base/en/",
            }},
            "State": {"Running": True, "Status": "running", "ExitCode": 0},
            "NetworkSettings": {"Networks": {"bridge": {"IPAddress": "172.17.0.9"}}},
        }
        with patch("unaltraweb_mcp.site_tools._preview_inspect", return_value=info), patch(
            "unaltraweb_mcp.site_tools._http_probe",
            return_value={"origin": "http://172.17.0.9:4000", "ok": True, "checks": [], "redirects_followed": 0},
        ) as probe:
            result = site_tools.http_check(self.project, paths=["/base/en/", "/assets/app.css"], timeout_seconds=1)
        self.assertTrue(result["owned"])
        probe.assert_called_once_with(
            "http://172.17.0.9:4000",
            ["/base/en/", "/assets/app.css"],
            timeout_seconds=1,
        )

        for hostile in ["https://example.com/", "//example.com/x", "/../secret", "/%2e%2e/secret", "/safe#fragment"]:
            with self.subTest(path=hostile), self.assertRaises(ValueError):
                site_tools.http_check(self.project, paths=[hostile])
        with self.assertRaises(ValueError):
            site_tools.http_check(self.project, paths=[f"/{index}" for index in range(21)])
        with self.assertRaises(ValueError):
            site_tools.http_check(self.project, paths=["/"], timeout_seconds=10)

    def test_private_http_probe_disables_proxies_and_bounds_response_reads(self) -> None:
        class Response:
            status = 200
            reason = "OK"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, size):
                self.requested = size
                return b"x" * size

        response = Response()

        class Opener:
            def open(self, url, timeout):
                self.url = url
                self.timeout = timeout
                return response

        opener = Opener()
        with patch("unaltraweb_mcp.site_tools.urllib.request.build_opener", return_value=opener) as build_opener:
            result = site_tools._http_probe("http://127.0.0.1:4000", ["/health"], timeout_seconds=1)

        self.assertTrue(result["ok"])
        self.assertEqual(response.requested, site_tools.HTTP_RESPONSE_MAX_BYTES + 1)
        self.assertTrue(result["checks"][0]["response_truncated"])
        self.assertEqual(build_opener.call_args.args[0].proxies, {})

    @patch("unaltraweb_mcp.site_tools.run_make", return_value={"ok": True, "returncode": 0, "stdout": "", "stderr": ""})
    def test_build_site_includes_html_audit_after_success(self, _run_make) -> None:
        site = self.project / "_site"
        site.mkdir()
        (site / "index.html").write_text(
            '<!doctype html><html lang="en"><head><title>Built</title></head><body></body></html>',
            encoding="utf-8",
        )

        result = site_tools.build_site(self.project, Path("/opt/unaltraweb"))

        self.assertTrue(result["ok"])
        self.assertTrue(result["html_audit"]["ok"])


if __name__ == "__main__":
    unittest.main()
