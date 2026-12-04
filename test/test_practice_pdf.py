from __future__ import annotations

import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

from unaltraweb_mcp import cli, practice_pdf, site_tools

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "practiques/demo/ca/alumnat/LLEGIU-ME.md"
IMAGE_ID = "sha256:" + "a" * 64
IMAGE = "example/pdf@sha256:" + "b" * 64
QUOTED_EXPRESSIONS = (
    '"CODICOMAR" = \'36\'',
    '"CODIMUNI" = \'000001\'',
    '"indic_housing_non_main_pct" IS NULL',
)
CONFIG = {
    "title": "Test course", "lang": "ca", "languages": ["ca", "es", "en"],
    "exclude": ["practiques/", "sandbox/", "dist/"],
    "unaltraweb": {"site_profile": "unaltremanual", "manual": {
        "metadata": {"subject": "Test subject", "short_title": "TEST", "series": "Dos quarts de docs",
                     "academic_year": "2026/2027", "instructors": [{"name": "Test author"}],
                     "teaching_guides": [{"degree": "First degree", "subject_code": "12345"},
                                         {"degree": "Second degree", "subject_code": "67890"}]},
        "pdf": {"mark_drafts": True},
    }},
}


class PracticeTitleOnlyHostTests(unittest.TestCase):
    """Pure metadata/template contracts: no prepare, snapshot, Git or renderer."""

    def setUp(self):
        self.config = copy.deepcopy(CONFIG)
        self.front = {"title": "Llegiu-me", "short_title": "Llegiu-me", "lang": "ca"}
        self.shared_metadata = {
            "title": "Test course", "short-title": "TEST", "subject": "Test subject",
            "subject-code": "12345", "series": "Dos quarts de docs",
            "teaching-guides": [{"degree": "First degree", "subject-code": "12345"},
                                {"degree": "Second degree", "subject-code": "67890"}],
            "faculty": "Faculty", "institution": "University", "location": "Town",
            "author": "Test author", "draft": True, "draft-label": "ESBORRANY",
        }
        self.manual = SimpleNamespace(build_metadata=lambda *args: copy.deepcopy(self.shared_metadata))

    def metadata(self, *, audience="alumnat", **front):
        return practice_pdf.practice_metadata(
            self.manual, Path("/unused-host-fixture"), self.config,
            {**self.front, **front}, SOURCE, "ca", audience, "v1",
        )

    def test_absent_flag_keeps_legacy_metadata(self):
        metadata = self.metadata()
        self.assertNotIn("practice-title-only", metadata)
        self.assertEqual("Llegiu-me", metadata["title"])
        self.assertEqual("12345, 67890", metadata["subject-codes"])
        self.assertEqual("v1", metadata["practice-version"])

    def test_false_flag_is_identical_to_absent(self):
        self.assertEqual(self.metadata(), self.metadata(practice_title_only=False))

    def test_true_adds_only_the_per_document_layout_value(self):
        selected = self.metadata(practice_title_only=True)
        self.assertIs(selected.pop("practice-title-only"), True)
        self.assertEqual(self.metadata(), selected)

    def test_flag_requires_a_strict_boolean(self):
        for value in (None, 0, 1, "true", "false", "yes", [], {}, ()):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "practice_title_only must be a boolean"):
                self.metadata(practice_title_only=value)

    def test_source_and_global_metadata_are_not_mutated(self):
        before = copy.deepcopy((self.config, self.front, self.shared_metadata))
        self.metadata(practice_title_only=True)
        self.assertEqual(before, (self.config, self.front, self.shared_metadata))

    def test_a_global_flag_does_not_enable_the_document_layout(self):
        self.config["unaltraweb"]["manual"]["metadata"]["practice_title_only"] = True
        self.assertNotIn("practice-title-only", self.metadata())

    def test_both_recipients_retain_internal_course_metadata(self):
        for audience in ("alumnat", "docent"):
            with self.subTest(audience=audience):
                metadata = self.metadata(audience=audience, practice_title_only=True)
                for key in ("subject", "subject-code", "teaching-guides", "faculty", "institution", "location", "author"):
                    self.assertEqual(self.shared_metadata[key], metadata[key])
                self.assertEqual("12345, 67890", metadata["subject-codes"])

    def test_title_only_keeps_original_institutional_banner_and_running_headers(self):
        template = (ROOT / "scripts/manual/templates/practice.tex").read_text()
        page_styles = template.split(r"\titleformat{\section}", 1)[0]
        self.assertNotIn("$if(practice-title-only)$", page_styles)
        self.assertIn(r"\fancyhead[L]{\small\sffamily\color{ManualMuted}$course-short-title$}", page_styles)
        self.assertIn(r"\fancyhead[R]{\small\sffamily\color{ManualMuted}$short-title$}", page_styles)
        self.assertIn(r"\renewcommand{\headrulewidth}{0.2pt}", page_styles)
        opening = template.split("\\thispagestyle{practicefirst}\n", 1)[1]
        banner = opening.split("$if(practice-title-in-body)$\n", 1)[0]
        self.assertTrue(banner.startswith("{\\setlength{\\parskip}{0pt}%\n"))
        self.assertTrue(banner.endswith("\\vspace{4mm}\n"))
        self.assertNotIn("$if(practice-title-only)$", banner)
        for field in ("series", "audience-label", "subject", "subject-codes", "teaching-guides.degree",
                      "institution-line", "author", "practice-version", "series-logo", "cover-logo"):
            self.assertIn("$" + field + "$", banner)
        self.assertEqual(1, template.count("$title$"))
        self.assertEqual(1, template.count("$body$"))

    def test_first_page_only_clears_running_headers_not_original_footers(self):
        template = (ROOT / "scripts/manual/templates/practice.tex").read_text()
        first = next(line for line in template.splitlines() if line.startswith(r"\fancypagestyle{practicefirst}"))
        self.assertEqual(r"\fancypagestyle{practicefirst}{\fancyhead{}\renewcommand{\headrulewidth}{0pt}}", first)
        self.assertNotIn(r"\fancyfoot", first)
        self.assertEqual(1, template.count(r"\thispagestyle{practicefirst}"))
        self.assertLess(template.index(r"\thispagestyle{practicefirst}"), template.index("$series$"))

    def test_original_version_draft_and_pagination_footers_are_common(self):
        template = (ROOT / "scripts/manual/templates/practice.tex").read_text()
        common = template.split(r"\titleformat{\section}", 1)[0]
        self.assertNotIn("$if(practice-title-only)$", common)
        self.assertIn(r"\fancyfoot[L]{\footnotesize\sffamily\color{ManualMuted}v$practice-version$ · $lang$}", common)
        self.assertIn(r"\fancyfoot[C]{\footnotesize\sffamily\color{ManualMuted}$if(draft)$$draft-label$$endif$}", common)
        self.assertIn(r"\fancyfoot[R]{\footnotesize\sffamily\color{ManualMuted}\thepage/\pageref*{LastPage}}", common)

    def test_layout_metadata_changes_existing_fingerprint_input_without_prepare(self):
        controller = Path(practice_pdf.__file__).read_text()
        self.assertIn('files["metadata.yml"] = yaml.safe_dump(metadata', controller)
        self.assertIn('"prepared_inputs": {name: digest(content) for name, content in files.items()}', controller)

        def fingerprint(metadata):
            files = {"source.md": b"# Task\n", "metadata.yml": yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False).encode()}
            return practice_pdf.digest(practice_pdf.canonical({
                "schema_version": 1, "source": SOURCE, "version": "v1", "image_id": IMAGE_ID,
                "original_inputs": {}, "factory_inputs": {},
                "prepared_inputs": {name: practice_pdf.digest(content) for name, content in files.items()},
            }))

        default = fingerprint(self.metadata())
        self.assertEqual(default, fingerprint(self.metadata(practice_title_only=False)))
        self.assertNotEqual(default, fingerprint(self.metadata(practice_title_only=True)))

    def test_capability_declares_the_strict_document_flag(self):
        with patch.object(site_tools, "project_path", return_value=Path("/unused-host-fixture")), \
             patch.object(site_tools, "site_config", return_value=self.config), \
             patch.object(site_tools, "site_profile", return_value="unaltremanual"), \
             patch.object(site_tools, "feature_flags", return_value={"manual": True}), \
             patch.object(site_tools, "configured_languages", return_value=["ca"]):
            capabilities = site_tools.manual_authoring_capabilities(Path("/unused-host-fixture"))
        reading = next(row for row in capabilities["components"] if row["id"] == "private_practice_readings")
        self.assertIn("practice_title_only: true", reading["syntax"])
        self.assertIn("strict boolean", reading["guidance"])
        self.assertIn("shared course metadata remains unchanged", reading["guidance"])
        self.assertIn("original first-page institutional banner", reading["guidance"])
        self.assertIn("version/language footer", reading["guidance"])

    def test_reference_documents_the_selected_llegiu_me_title(self):
        guide = (ROOT / "docs/_documentation/en/47-private-practice-pdfs.md").read_text()
        self.assertIn("title: Llegiu-me\nshort_title: Llegiu-me\npractice_title_only: true", guide)
        self.assertIn("Absent or `false` preserves the default layout", guide)
        self.assertIn("shared course metadata remains unchanged internally", guide)
        self.assertIn("The original institutional block always appears on the first page.", guide)


class PracticeTitleRepresentationHostTests(unittest.TestCase):
    """Pure Markdown classification and template contracts, never a PDF render."""

    def setUp(self):
        self.metadata = {"title": "Llegiu-me", "practice-title-only": True}

    def owns_title(self, markdown, **metadata):
        return practice_pdf.practice_title_in_body(markdown, {**self.metadata, **metadata})

    def test_plain_opening_h1_owns_the_title(self):
        self.assertTrue(self.owns_title("# Llegiu-me\n\n## Obrir el projecte\n\nPrimer pas.\n"))

    def test_setext_h1_owns_the_title(self):
        self.assertTrue(self.owns_title("Llegiu-me\n=========\n\n## Obrir el projecte\n"))

    def test_blank_lines_CRLF_and_closing_hashes_are_preserved(self):
        for text in ("\n\n# Llegiu-me\n", "# Llegiu-me\r\n\r\nText.\r\n", "# Llegiu-me ###\n"):
            with self.subTest(text=text):
                self.assertTrue(self.owns_title(text))

    def test_front_matter_title_without_body_h1_uses_the_wrapper(self):
        for text in ("", "Primer pas.\n", "## Obrir el projecte\n\nText.\n"):
            with self.subTest(text=text):
                self.assertFalse(self.owns_title(text))

    def test_classifier_never_rewrites_body_or_metadata(self):
        text = "# Llegiu-me\n\n## Dades\n\n[Inici](#llegiu-me)\n\nCrèdits: Equip docent.\n"
        before = copy.deepcopy(self.metadata)
        self.assertTrue(practice_pdf.practice_title_in_body(text, self.metadata))
        self.assertEqual(before, self.metadata)
        self.assertEqual("# Llegiu-me\n\n## Dades\n\n[Inici](#llegiu-me)\n\nCrèdits: Equip docent.\n", text)

    def test_different_opening_h1_is_refused(self):
        with self.assertRaisesRegex(ValueError, "one plain opening H1 matching title"):
            self.owns_title("# Guia docent\n\nText.\n")

    def test_repeated_h1_is_refused(self):
        for text in ("# Llegiu-me\n\n# Llegiu-me\n", "# Llegiu-me\n\n# Obrir el projecte\n"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "H2 or deeper"):
                self.owns_title(text)

    def test_nonopening_h1_is_refused(self):
        for text in ("Una introducció.\n\n# Llegiu-me\n", "<!-- Nota -->\n\n# Llegiu-me\n"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "opening H1"):
                self.owns_title(text)

    def test_formatted_h1_is_not_silently_reinterpreted(self):
        for text in ("# **Llegiu-me**\n", "# `Llegiu-me`\n", "# [Llegiu-me](https://example.org)\n",
                     "# Llegiu-me {#inici}\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.owns_title(text)

    def test_fenced_code_is_not_a_body_title(self):
        text = "```markdown\n# Llegiu-me\n```\n\n## Exemple\n"
        self.assertFalse(self.owns_title(text))

    def test_quoted_example_heading_is_not_a_document_title(self):
        self.assertFalse(self.owns_title("> # Llegiu-me\n\n## Exemple\n"))

    def test_legacy_mode_does_not_parse_or_restrict_h1(self):
        for metadata in ({}, {"practice-title-only": False}):
            with self.subTest(metadata=metadata), patch.object(practice_pdf, "MarkdownIt", side_effect=AssertionError("No new legacy parsing")):
                self.assertFalse(practice_pdf.practice_title_in_body("# Un altre títol\n\n# Secció\n", metadata))

    def test_template_has_one_wrapper_title_gate_and_body(self):
        template = (ROOT / "scripts/manual/templates/practice.tex").read_text()
        gate = "$if(practice-title-in-body)$\n$else$\n"
        self.assertEqual(1, template.count(gate))
        title_branch = template.split(gate, 1)[1].split("$endif$", 1)[0]
        self.assertIn("$title$", title_branch)
        self.assertIn("$endif$\n$body$", template)
        self.assertEqual(1, template.count("$title$"))
        self.assertEqual(1, template.count("$body$"))

    def test_title_only_has_no_numeric_heading_prefix_but_legacy_keeps_numbering(self):
        template = (ROOT / "scripts/manual/templates/practice.tex").read_text()
        self.assertIn("$if(practice-title-only)$\n\\setcounter{secnumdepth}{0}\n$else$\n\\setcounter{secnumdepth}{2}\n$endif$", template)

    def test_existing_controller_connects_classifier_before_serializing_unchanged_body(self):
        controller = Path(practice_pdf.__file__).read_text()
        classifier = 'if practice_title_in_body(markdown, metadata):\n            metadata["practice-title-in-body"] = True'
        self.assertIn(classifier, controller)
        self.assertLess(controller.index(classifier), controller.index('files["source.md"] = markdown.encode()'))
        self.assertLess(controller.index(classifier), controller.index('files["metadata.yml"] = yaml.safe_dump(metadata'))
        self.assertIn('files["original.md"] = text.encode()', controller)

    def test_body_title_choice_is_an_existing_fingerprint_input(self):
        selected = {**self.metadata, "practice-title-in-body": True}
        one = practice_pdf.digest(yaml.safe_dump(self.metadata, sort_keys=False).encode())
        two = practice_pdf.digest(yaml.safe_dump(selected, sort_keys=False).encode())
        self.assertNotEqual(one, two)
        self.assertIn('"prepared_inputs": {name: digest(content) for name, content in files.items()}', Path(practice_pdf.__file__).read_text())

    def test_reference_and_capability_describe_body_title_contract(self):
        guide = (ROOT / "docs/_documentation/en/47-private-practice-pdfs.md").read_text()
        capability_source = Path(site_tools.__file__).read_text()
        for phrase in ("# Llegiu-me", "H2 or deeper", "unnumbered", "attribution"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, guide)
                self.assertIn(phrase, capability_source)


class PracticeRenderLinksHostTests(unittest.TestCase):
    """Exercise the actual AST lookup without Pandoc, TeX, Docker or a build."""

    ENCODED = "../../../tigit-04-qgis-mapes/ca/alumnat/LLEGIU-ME.md#depend%C3%A8ncies-i-reobertura"
    UNICODE = "../../../tigit-04-qgis-mapes/ca/alumnat/LLEGIU-ME.md#dependències-i-reobertura"
    TARGET = "practiques/tigit-04-qgis-mapes/ca/alumnat/LLEGIU-ME.md#depend%C3%A8ncies-i-reobertura"

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "practice_renderer_link_fixture", ROOT / "scripts/manual/render_practice.py"
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        self.renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.renderer)

    def rewrite(self, href, rows):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source", root / "output"
            source.mkdir()
            output.mkdir()
            context = {
                "schema_version": 1, "kind": "unaltraweb-practice-reading-links",
                "links": rows,
            }
            original = json.dumps(context, ensure_ascii=False).encode()
            (source / "portable-links.json").write_bytes(original)
            document = {"blocks": [{
                "t": "Para", "c": [{
                    "t": "Link", "c": [["", [], []], [{"t": "Str", "c": "Read"}], [href, ""]],
                }],
            }]}

            def fake_run(command, log):
                if "--to=json" in command:
                    (output / "source.parsed.json").write_text(
                        json.dumps(document, ensure_ascii=False), encoding="utf-8"
                    )
                elif "--to=markdown" in command:
                    (output / "source.effective.md").write_text("Effective fixture\n")
                else:
                    self.fail("Unexpected process in the pure HOST link test")

            with patch.object(self.renderer, "SOURCE", source), \
                 patch.object(self.renderer, "OUTPUT", output), \
                 patch.object(self.renderer, "run", side_effect=fake_run):
                _, applied = self.renderer.effective_source(
                    {"portable_links": "portable-links.json"}, None
                )
            effective = json.loads((output / "source.effective.json").read_bytes())
            parsed = json.loads((output / "source.parsed.json").read_bytes())
            self.assertEqual((source / "portable-links.json").read_bytes(), original)
            self.assertEqual(parsed, document)
            return effective["blocks"][0]["c"][0]["c"][-1][0], applied

    def test_percent_encoded_fragment_matches_the_observed_unicode_AST(self):
        target, applied = self.rewrite(
            self.UNICODE, [{"href": self.ENCODED, "target": self.TARGET}]
        )
        self.assertEqual(target, self.TARGET)
        self.assertEqual(applied, [{"source_href": self.UNICODE, "target_href": self.TARGET}])

    def test_unicode_context_and_percent_encoded_AST_match(self):
        target, _ = self.rewrite(
            self.ENCODED, [{"href": self.UNICODE, "target": self.TARGET}]
        )
        self.assertEqual(target, self.TARGET)

    def test_equivalent_duplicate_with_the_same_target_is_unambiguous(self):
        rows = [{"href": href, "target": self.TARGET}
                for href in (self.ENCODED, self.UNICODE)]
        self.assertEqual(self.rewrite(self.UNICODE, rows)[0], self.TARGET)

    def test_equivalent_keys_with_different_targets_are_refused(self):
        rows = [{"href": self.ENCODED, "target": self.TARGET},
                {"href": self.UNICODE, "target": "other/guide.md#different"}]
        with self.assertRaisesRegex(ValueError, "conflicting authorised targets"):
            self.rewrite(self.UNICODE, rows)

    def test_other_resources_and_fragments_remain_unmapped(self):
        rows = [{"href": self.ENCODED, "target": self.TARGET}]
        for href in (
            self.UNICODE.replace("tigit-04-qgis-mapes", "tigit-03-grafics-territorials"),
            self.UNICODE.replace("LLEGIU-ME.md", "LLEGIU-ME%2Emd"),
            self.UNICODE.replace("dependències-i-reobertura", "another-fragment"),
            self.ENCODED.replace("%C3%A8", "%25C3%25A8"),
            "/etc/passwd",
            "%2fetc/passwd",
        ):
            with self.subTest(href=href), self.assertRaisesRegex(ValueError, "without an authorised portable mapping"):
                self.rewrite(href, rows)

    def test_invalid_utf8_or_control_fragments_are_refused(self):
        base = self.ENCODED.partition("#")[0]
        rows = [{"href": self.ENCODED, "target": self.TARGET}]
        for fragment in ("%FF", "%00", "%09", "\n"):
            with self.subTest(fragment=fragment), self.assertRaises(ValueError):
                self.rewrite(base + "#" + fragment, rows)

    def test_fragment_decoding_is_single_pass_and_resource_bytes_do_not_change(self):
        key = self.renderer.reading_link_key
        self.assertNotEqual(key("guide.md#%25C3%25A8"), key("guide.md#è"))
        self.assertNotEqual(key("guide%2Emd#è"), key("guide.md#è"))
        self.assertNotEqual(key("../guide.md#è"), key("guide.md#è"))

    def test_existing_web_and_internal_anchor_behavior_is_preserved(self):
        for href in ("https://example.org/a?q=1#fragment", "mailto:teacher@example.org", "#section"):
            with self.subTest(href=href):
                target, applied = self.rewrite(href, [])
                self.assertEqual(target, href)
                self.assertEqual(applied, [])


class PracticePdfFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.project = Path(self.temporary.name)
        subprocess.run(["git", "init", "--quiet", str(self.project)], check=True)
        (self.project / ".gitignore").write_text("sandbox/\n")
        self.config = copy.deepcopy(CONFIG)
        self.write_config()
        self.source = self.project / SOURCE
        self.source.parent.mkdir(parents=True)
        self.source.write_text("---\ntitle: Test activity\nlang: ca\ncontent_status: draft\n---\n# Begin\n\nFirst step.\n")
        self.image = patch.object(practice_pdf, "inspect_image", return_value={"state": "matched", "observed_image_id": IMAGE_ID})
        self.image.start()
        self.addCleanup(self.image.stop)

    def write_config(self):
        (self.project / "_config.yml").write_text(yaml.safe_dump(self.config))

    def plan(self, **changes):
        arguments = {"source": SOURCE, "version": "v1", "image_id": IMAGE_ID}
        arguments.update(changes)
        return practice_pdf.prepare(self.project, ROOT, **arguments)

    def build(self, **changes):
        arguments = {"source": SOURCE, "version": "v1", "image": IMAGE}
        arguments.update(changes)
        return practice_pdf.build(self.project, ROOT, **arguments)

    def fake_render(self, command, **kwargs):
        # The unit test only exercises controller ownership, reuse and receipts;
        # the real Docker test below verifies the actual PDF bytes and layout.
        job = self.project / self.plan()["job"]
        (job / "outputs/LLEGIU-ME.pdf").write_bytes(b"%PDF-1.7\nunit-test-output")
        (job / "outputs/preview.png").write_bytes(b"unit-test-preview")
        (job / "outputs/render-report.json").write_text('{"pages": 1, "publishes": false}')
        (job / "outputs/source.effective.md").write_text("Effective unit fixture\n")
        (job / "outputs/source.effective.json").write_text('{"blocks": []}')
        return SimpleNamespace(returncode=0, timed_out=False, stdout="", stderr="")


class PracticePdfTests(PracticePdfFixture):
    def test_build_returns_pdf_and_receipt_seals_for_new_and_reused_outputs(self):
        with patch.object(practice_pdf, "run_process", side_effect=self.fake_render):
            built = self.build()
        self.assertEqual(built["pdf_sha256"], practice_pdf.digest((self.project/built["pdf"]).read_bytes()))
        self.assertEqual(built["receipt_sha256"], practice_pdf.digest((self.project/built["receipt"]).read_bytes()))
        with patch.object(practice_pdf, "run_process", side_effect=AssertionError("No second render")):
            reused = self.build()
        self.assertEqual(reused["state"], "current")
        self.assertEqual(reused["pdf_sha256"], built["pdf_sha256"])
        self.assertEqual(reused["receipt_sha256"], built["receipt_sha256"])

    def test_review_p2_mapped_private_root_requires_exclusion_and_refuses_include(self):
        source = "_practices/demo/ca/docent/LLEGIU-ME.md"
        path = self.project/source
        path.parent.mkdir(parents=True)
        path.write_bytes(self.source.read_bytes())
        shutil.rmtree(self.project/"practiques")  # Exercise a legacy-root-only project.
        self.config["unaltraweb"]["practices"] = {"readings": [{"source": source, "slug": "demo", "lang": "ca", "recipient": "docent"}]}
        for excluded, included in ((False, []), (False, ["_practices"]), (True, ["_practices"]), (True, ["_practices/**"])):
            with self.subTest(excluded=excluded, included=included):
                self.config["exclude"] = [*CONFIG["exclude"], *(["_practices/"] if excluded else [])]
                self.config["include"] = included
                self.write_config()
                with self.assertRaisesRegex(ValueError, "_practices|private practice"):
                    self.plan(source=source)
                self.assertFalse(site_tools.profile_check(self.project)["ok"])
        self.config["exclude"] = [*CONFIG["exclude"], "_practices/"]
        self.config["include"] = []
        self.write_config()
        self.assertEqual(self.plan(source=source)["audience"], "docent")

    def test_portable_links_resolve_against_original_source_and_bind_destination(self):
        source = "_practices/tigit-projecte-territorial/readings/ca/LLEGIU-ME-estudiant.md"
        selected = {"_practices/tigit-projecte-territorial/templates/infografia-a3.svg": {
            "destination": "resources/figures/plantilla.svg", "sha256": "a"*64, "bytes": 200}}
        text = "[Plantilla](../../templates/infografia-a3.svg#panel) [Teoria](https://example.org/a?q=1#b) [Secció](#apartat)"
        plan = practice_pdf.reading_links(text, source, selected)
        self.assertEqual(len(plan["links"]), 1)
        self.assertEqual(plan["links"][0]["target"], "resources/figures/plantilla.svg#panel")
        self.assertEqual(plan["links"][0]["sha256"], "a"*64)
        for bad in ("../../../../../../secret.svg", "/etc/passwd", "%2fetc/passwd", "../../templates/private.svg"):
            with self.subTest(link=bad), self.assertRaises(ValueError):
                practice_pdf.reading_links(f"[Resource]({bad})", source, selected)

    def test_standalone_local_links_fail_but_https_and_anchors_are_valid(self):
        with self.assertRaisesRegex(ValueError, "Standalone"):
            practice_pdf.reading_links("[Local](guide.pdf)", SOURCE)
        plan = practice_pdf.reading_links("[Web](https://example.org) [Here](#here)", SOURCE)
        self.assertEqual(plan["links"], [])

    def test_one_binding_resolves_logical_capture_from_retained_run(self):
        capture = self.project / "sandbox/practiques/demo/run-old/captures/inici.png"
        capture.parent.mkdir(parents=True)
        capture.write_bytes(b"declared captured pixels")
        binding = {"reference": "captures/inici.png", "path": capture.relative_to(self.project).as_posix(),
                   "sha256": practice_pdf.digest(capture.read_bytes()), "destination": "resources/captures/inici.png"}
        self.config["unaltraweb"]["practices"] = {"readings": [{"source": SOURCE, "slug": "demo", "lang": "ca", "recipient": "alumnat", "bindings": [binding]}]}
        self.write_config()
        self.source.write_text(self.source.read_text() + "\n![Capture](captures/inici.png)\n\n[Download](captures/inici.png)\n")
        plan = self.plan(portable_targets={})
        self.assertEqual(plan["portable_links"]["links"][0]["target"], binding["destination"])
        self.assertEqual(plan["portable_links"]["bindings"], [binding])
        self.assertIn(binding["path"], plan["original_inputs"])
        self.assertIn(b"declared captured pixels", plan["files"].values())
        capture.write_bytes(b"changed pixels")
        with self.assertRaisesRegex(ValueError, "binding hash"):
            self.plan(portable_targets={})

    def test_product_binding_cannot_cross_recipient_selection(self):
        self.source.write_text(self.source.read_text()+"\n![Capture](captures/inici.png)\n")
        binding = {"reference": "captures/inici.png", "product": "teacher-capture", "sha256": "a"*64}
        with self.assertRaisesRegex(ValueError, "not selected"):
            self.plan(portable_targets={}, bindings=[binding], products={})

    def test_link_mapping_changes_fingerprint_without_rewriting_original(self):
        self.source.write_text(self.source.read_text()+"\n[Template](template.svg)\n")
        original = self.source.read_bytes()
        path = str(Path(SOURCE).parent / "template.svg")
        one = self.plan(portable_targets={path: {"destination": "resources/one.svg", "sha256": "a"*64, "bytes": 20}})
        two = self.plan(portable_targets={path: {"destination": "resources/two.svg", "sha256": "a"*64, "bytes": 20}})
        self.assertNotEqual(one["fingerprint"], two["fingerprint"])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(one["files"]["original.md"], original)

    def test_metadata_and_layout_use_course_codes_and_practice_version(self):
        plan = self.plan()
        metadata = plan["metadata"]
        self.assertEqual("12345, 67890", metadata["subject-codes"])
        self.assertEqual("dosquartsdedocs", metadata["series"])
        self.assertEqual("v1", metadata["practice-version"])
        self.assertEqual("Test activity", metadata["title"])
        self.assertTrue(metadata["draft"])
        template = plan["files"]["practice.tex"].decode()
        self.assertNotIn("$academic-year$", template)
        self.assertNotIn(r"\frontmatter", template)
        self.assertNotIn(r"\begin{titlepage}", template)
        self.assertIn("($subject-codes$)", template)
        self.assertIn("width=58mm,height=26mm", template)

    def test_catalan_inline_code_snapshot_disables_shorthands_without_rewriting_source(self):
        authored = self.source.read_text() + "\n" + "\n\n".join(
            f"`{expression}`" for expression in QUOTED_EXPRESSIONS
        ) + "\n"
        self.source.write_text(authored)
        with patch.object(practice_pdf, "run_process", side_effect=AssertionError("No renderer")):
            plan = self.plan()

        self.assertEqual(authored.encode(), plan["files"]["original.md"])
        self.assertEqual(authored, self.source.read_text())
        for expression in QUOTED_EXPRESSIONS:
            self.assertIn(f"`{expression}`".encode(), plan["files"]["source.md"])
        self.assertIn(
            rb"\usepackage[shorthands=off,$babel-lang$]{babel}",
            plan["files"]["practice.tex"],
        )
        self.assertEqual("catalan", plan["metadata"]["babel-lang"])
        self.assertEqual("12345, 67890", plan["metadata"]["subject-codes"])
        self.assertEqual(IMAGE_ID, plan["image_id"])
        self.assertEqual(
            practice_pdf.digest((ROOT / "scripts/manual/templates/manual.tex").read_bytes()),
            plan["factory_inputs"]["scripts/manual/templates/manual.tex"],
        )

    def test_template_only_change_gets_new_fingerprint_with_the_same_worker_image(self):
        factory = self.project / "factory"
        shutil.copytree(ROOT / "scripts/manual", factory / "scripts/manual")
        controller = factory / "src/unaltraweb_mcp/practice_pdf.py"
        controller.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "src/unaltraweb_mcp/practice_pdf.py", controller)
        with patch.object(practice_pdf, "run_process", side_effect=AssertionError("No renderer")):
            first = practice_pdf.prepare(self.project, factory, SOURCE, "v1", IMAGE_ID)
            template = factory / "scripts/manual/templates/manual.tex"
            template.write_bytes(template.read_bytes() + b"\n% Changed template input.\n")
            second = practice_pdf.prepare(self.project, factory, SOURCE, "v1", IMAGE_ID)

        self.assertEqual(IMAGE_ID, first["image_id"])
        self.assertEqual(first["image_id"], second["image_id"])
        self.assertEqual(first["original_inputs"], second["original_inputs"])
        self.assertNotEqual(first["fingerprint"], second["fingerprint"])
        self.assertNotEqual(first["job"], second["job"])
        self.assertNotEqual(
            first["factory_inputs"]["scripts/manual/templates/manual.tex"],
            second["factory_inputs"]["scripts/manual/templates/manual.tex"],
        )

    def test_language_and_audience_names_are_explicit(self):
        for language, basename in practice_pdf.BASENAMES.items():
            for audience in ("alumnat", "docent"):
                with self.subTest(language=language, audience=audience):
                    source = f"practiques/demo/{language}/{audience}/{basename}.md"
                    self.assertEqual(("demo", language, audience, basename), practice_pdf.validate_request(source, "2026-10-r2"))
        with self.assertRaises(ValueError):
            practice_pdf.validate_request("practiques/demo/es/alumnat/README.md", "v1")

    def test_rejects_unsafe_selectors_before_dispatch(self):
        for value in ("../escape", "x/../../escape", "$(shell touch marker)", "x\nnew", ""):
            with self.subTest(version=value), self.assertRaises(ValueError):
                practice_pdf.validate_request(SOURCE, value)
        with patch.object(site_tools, "run_factory_make") as dispatch:
            with self.assertRaises(ValueError):
                site_tools.manual_practice_pdf_build(self.project, ROOT, "../../secret.md", "v1")
            dispatch.assert_not_called()

    def test_requires_private_jekyll_exclusions(self):
        self.config["exclude"].remove("practiques/")
        self.write_config()
        with self.assertRaisesRegex(ValueError, "Add practiques/"):
            self.plan()
        result = site_tools.profile_check(self.project)
        self.assertFalse(result["ok"])
        self.assertTrue(any(issue.get("code") == "private-practice-exclusion" for issue in result["issues"]))

    def test_jekyll_include_cannot_override_private_exclusions(self):
        for pattern in ("practiques/demo", "**/*.md", "**/*.pdf"):
            self.config["include"] = [pattern]
            self.write_config()
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, "must not expose"):
                self.plan()

    def test_only_declared_images_are_snapshotted(self):
        (self.project / "assets").mkdir()
        (self.project / "assets/figure.png").write_bytes(b"selected-image")
        (self.project / "assets/private.png").write_bytes(b"unselected-image")
        self.source.write_text(self.source.read_text() + "\n![Caption](assets/figure.png)\n")
        plan = self.plan()
        self.assertIn("assets/figure.png", plan["original_inputs"])
        self.assertNotIn("assets/private.png", plan["original_inputs"])
        self.assertNotIn(b"unselected-image", plan["files"].values())
        self.assertEqual(1, len(plan["metadata"]["practice-assets"]))

    def test_reference_images_and_source_relative_images_are_captured(self):
        (self.source.parent / "figure.png").write_bytes(b"image")
        self.source.write_text(self.source.read_text() + "\n![Caption][picture]\n\n[picture]: figure.png\n")
        plan = self.plan()
        self.assertIn("figure.png", plan["metadata"]["practice-assets"])
        self.assertIn("practiques/demo/ca/alumnat/figure.png", plan["original_inputs"])

    def test_remote_traversing_and_symlinked_images_fail(self):
        original = self.source.read_text()
        for raw in ("https://example.org/image.png", "../../outside.png", "/etc/secret.png", "assets/source.qmd"):
            with self.subTest(image=raw):
                self.source.write_text(original + f"\n![Caption]({raw})\n")
                with self.assertRaises(ValueError):
                    self.plan()
        (self.source.parent / "link.png").symlink_to(self.source)
        self.source.write_text(original + "\n![Caption](link.png)\n")
        with self.assertRaises(ValueError):
            self.plan()

    def test_unresolved_liquid_is_not_rendered_as_reader_text(self):
        original = self.source.read_text()
        self.source.write_text(original + "\n{% include arbitrary.html %}\n")
        with self.assertRaisesRegex(ValueError, "unresolved Liquid"):
            self.plan()
        self.source.write_text(original + "\n`{% include example.html %}`\n")
        self.assertIn(b"`{% include example.html %}`", self.plan()["files"]["source.md"])

    def test_dry_run_does_not_create_jobs(self):
        with patch.object(practice_pdf, "run_process") as renderer:
            result = self.build(dry_run=True)
        self.assertEqual("planned", result["state"])
        self.assertFalse(result["publishes"])
        self.assertFalse((self.project / "sandbox").exists())
        renderer.assert_not_called()

    def test_missing_image_never_pulls(self):
        with patch.object(practice_pdf, "inspect_image", return_value={"state": "missing"}), patch.object(practice_pdf, "run_process") as renderer:
            with self.assertRaisesRegex(ValueError, "Prepare"):
                self.build()
            renderer.assert_not_called()

    def test_job_requires_ignore_and_refuses_symlinked_ancestors(self):
        (self.project / ".gitignore").write_text("")
        with self.assertRaisesRegex(RuntimeError, "ignored"):
            self.build()
        (self.project / ".gitignore").write_text("sandbox/\n")
        target = self.project / "not-sandbox"
        target.mkdir()
        (self.project / "sandbox").symlink_to(target, target_is_directory=True)
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            self.build()
        self.assertEqual([], list(target.iterdir()))

    def test_sealed_job_is_reused_and_modified_output_is_preserved(self):
        with patch.object(practice_pdf, "run_process", side_effect=self.fake_render) as renderer:
            result = self.build()
            reused = self.build()
            self.assertEqual("built", result["state"])
            self.assertEqual("current", reused["state"])
            self.assertEqual(1, renderer.call_count)
            pdf = self.project / result["pdf"]
            pdf.write_bytes(b"author-edited")
            with self.assertRaisesRegex(ValueError, "modified"):
                self.build()
            self.assertEqual(b"author-edited", pdf.read_bytes())

    def test_invalid_receipt_cannot_bypass_verification(self):
        with patch.object(practice_pdf, "run_process", side_effect=self.fake_render):
            result = self.build()
        path = self.project / result["receipt"]
        receipt = json.loads(path.read_text())
        for case in ("missing-artifact", "boolean-schema"):
            changed = copy.deepcopy(receipt)
            if case == "missing-artifact":
                changed["artifacts"].pop("outputs/LLEGIU-ME.pdf")
            else:
                changed["schema_version"] = True
            path.write_text(json.dumps(changed))
            with self.subTest(case=case), self.assertRaisesRegex(ValueError, "inventory"):
                self.build()

    def test_unrecorded_files_change_the_retained_job(self):
        with patch.object(practice_pdf, "run_process", side_effect=self.fake_render):
            result = self.build()
        (self.project / result["job"] / "outputs/.unexpected").write_text("Retain this edit")
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.build()

    def test_ignore_change_during_render_cannot_seal_job(self):
        def mutate(command, **kwargs):
            result = self.fake_render(command, **kwargs)
            (self.project / ".gitignore").write_text("")
            return result
        job = self.project / self.plan()["job"]
        with patch.object(practice_pdf, "run_process", side_effect=mutate):
            with self.assertRaisesRegex(RuntimeError, "ignored"):
                self.build()
        self.assertFalse((job / "receipt.json").exists())

    def test_source_drift_during_render_cannot_seal_job(self):
        def mutate(command, **kwargs):
            result = self.fake_render(command, **kwargs)
            self.source.write_text(self.source.read_text() + "\nChanged\n")
            return result
        job = self.project / self.plan()["job"]
        with patch.object(practice_pdf, "run_process", side_effect=mutate):
            with self.assertRaisesRegex(ValueError, "changed during"):
                self.build()
        self.assertFalse((job / "receipt.json").exists())
        self.assertTrue((job / "outputs/LLEGIU-ME.pdf").exists())

    def test_dependency_change_gets_another_retained_job(self):
        first = self.plan()
        self.source.write_text(self.source.read_text() + "\nMore explanation\n")
        second = self.plan()
        self.assertNotEqual(first["job"], second["job"])
        self.assertNotEqual(first["fingerprint"], second["fingerprint"])

    def test_unsealed_job_is_a_collision_even_in_dry_run(self):
        job = self.project / self.plan()["job"]
        job.mkdir(parents=True)
        (job / "keep.txt").write_text("Retain failed build evidence")
        with self.assertRaisesRegex(ValueError, "unsealed"):
            self.build(dry_run=True)
        self.assertEqual("Retain failed build evidence", (job / "keep.txt").read_text())

    def test_factory_make_does_not_expand_untrusted_selectors(self):
        marker = self.project / "executed"
        environment = os.environ.copy()
        environment["MCP_CONSUMER_WORKSPACE"] = str(self.project)
        completed = subprocess.run(["make", "--silent", "--no-print-directory", "-C", str(ROOT),
                                    "manual-practice-pdf-build", f"PRACTICE_SOURCE=$(shell touch {marker})",
                                    "PRACTICE_VERSION=v1"], env=environment, text=True, capture_output=True)
        self.assertNotEqual(0, completed.returncode)
        self.assertFalse(marker.exists())
        self.assertFalse(json.loads(completed.stdout)["ok"])

    def test_worker_only_mounts_snapshot_and_outputs(self):
        command = practice_pdf.docker_command("/tmp/site, with spaces", self.plan(), "c" * 16, "d" * 16)
        mounts = [command[index+1] for index, value in enumerate(command) if value == "--mount"]
        self.assertEqual(2, len(mounts))
        self.assertTrue(mounts[0].endswith(",readonly"))
        self.assertIn('"target=/source"', mounts[0])
        self.assertIn('"target=/out"', mounts[1])
        self.assertIn("--read-only", command)
        self.assertIn("none", command)
        self.assertEqual(IMAGE_ID, command[-2])
        self.assertNotIn(str(ROOT), " ".join(mounts))

    def test_mcp_and_cli_dispatch_factory_target(self):
        with patch.object(site_tools, "run_factory_make", return_value={"ok": True}) as dispatch:
            site_tools.manual_practice_pdf_build(self.project, ROOT, SOURCE, "v1", run="review-2", dry_run=True)
        dispatch.assert_called_once_with(ROOT, self.project, "manual-practice-pdf-build", env={
            "PRACTICE_SOURCE": SOURCE, "PRACTICE_VERSION": "v1", "PRACTICE_RUN": "review-2", "PRACTICE_DRY_RUN": "1"})
        self.assertIn("manual-practice-pdf-build", cli.FACTORY_REQUIRED_MCP_COMMANDS)
        self.assertIn("manual_practice_pdf_build", site_tools.list_tools()["tools"])


@unittest.skipUnless(os.environ.get("UNALTRAWEB_PRACTICE_TEST_IMAGE") and shutil.which("docker"), "Explicitly prepared PDF Docker image required")
class PracticePdfIntegrationTests(PracticePdfFixture):
    def test_real_worker_renders_and_reuses_private_handout(self):
        self.image.stop()
        from PIL import Image
        from pypdf import PdfReader
        asset = self.source.parent / "figure.png"
        Image.new("RGB", (640, 400), "#eeeeee").save(asset)
        self.source.write_text(self.source.read_text() + '\n![Accessible image description](figure.png "A bounded figure.")\n\n| Field | Value |\n| --- | --- |\n| A | B |\n\nTable: A compact table.\n'
                               + "\n" + "\n\n".join(f"`{expression}`" for expression in QUOTED_EXPRESSIONS) + "\n")
        image = os.environ["UNALTRAWEB_PRACTICE_TEST_IMAGE"]
        result = self.build(image=image)
        pdf = self.project / result["pdf"]
        reader = PdfReader(pdf)
        text = " ".join(" ".join((page.extract_text() or "") for page in reader.pages).split())
        self.assertIn("12345, 67890", text)
        self.assertIn("A bounded figure.", text)
        for expression in QUOTED_EXPRESSIONS:
            self.assertIn(expression, text)
        self.assertNotIn("ÇODICOMAR", text)
        self.assertNotIn("ÇODIMUNI", text)
        self.assertNotIn("ïndic_housing_non_main_pct", text)
        self.assertNotIn("2026/2027", text)
        self.assertTrue(all(float(page.mediabox.width) > float(page.mediabox.height) for page in reader.pages))
        before = pdf.read_bytes()
        self.assertEqual("current", self.build(image=image)["state"])
        self.assertEqual(before, pdf.read_bytes())
