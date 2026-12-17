"""Practice team instructions: shared guidance, explicit review, no grammar gate."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from unaltraweb_mcp import editorial, editorial_sources, mcp_server, site_tools


ROOT = Path(__file__).resolve().parents[1]


class PracticeEditorialConventionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)

    def write(self, path, text):
        target = self.project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def configure(self, profile="unaltremanual", readings=()):
        self.write("_config.yml", json.dumps({
            "lang": "ca", "languages": ["ca", "es", "en"],
            "exclude": ["practices/", "practiques/", "_practices/", "sandbox/", "dist/", "context/"],
            "unaltraweb": {"site_profile": profile, "practices": {"readings": list(readings)}},
        }))

    def assert_convention(self, policy):
        guidance = " ".join(policy["guidance"])
        self.assertIn("second-person plural", guidance)
        self.assertIn("all private practice readings", guidance)
        self.assertIn("existing and new", guidance)
        self.assertIn("descriptive prose", guidance)
        self.assertIn("attributed quotations", guidance)
        self.assertIn("instructor coordination", guidance)
        self.assertIn("mechanical diagnostics do not certify", guidance)
        self.assertEqual(policy["voice"], "impersonal")

    def test_existing_readings_receive_guidance_without_profile_replacement_or_writes(self):
        for root in editorial_sources.PRACTICE_ROOTS:
            for language, basename in editorial_sources.PRACTICE_NAMES.items():
                for recipient in ("alumnat", "docent"):
                    source = f"{root}/example/{language}/{recipient}/{basename}.md"
                    rows = [{"source": source, "slug": "example", "lang": language,
                             "recipient": recipient}] if root == "_practices" else []
                    self.configure(readings=rows)
                    self.write(source, f"---\ntitle: Private reading\nlang: {language}\n"
                               "content_status: draft\npublished: false\n---\n\n"
                               "Compare the two routes with your team.\n")
                    before = {path: path.read_bytes() for path in self.project.rglob("*") if path.is_file()}
                    with self.subTest(root=root, language=language, recipient=recipient):
                        checked = editorial.prose_check(self.project, source)
                        self.assertTrue(checked["ok"], checked)
                        self.assertEqual(checked["sources"], [source])
                        self.assert_convention(checked["policy"])
                        for kind in ("line", "copy"):
                            packet = editorial.editorial_review_prepare(self.project, source, kind)
                            self.assert_convention(packet["policy"])
                            self.assertEqual(packet["sources"][0]["scope"], "private-practice")
                            self.assertEqual(packet["sources"][0]["reading"]["recipient"], recipient)
                            self.assertTrue(all(unit["genre"] == "procedure" for unit in packet["fragments"]))
                            self.assertEqual(packet["revision"], 0)
                        self.assertNotIn(source, editorial.prose_check(self.project)["sources"])
                        self.assertNotIn(source, site_tools.manual_editorial_quality_check(self.project)["sources"])
                        self.assertEqual(before, {path: path.read_bytes()
                                                for path in self.project.rglob("*") if path.is_file()})
                        self.assertFalse((self.project / "context").exists())
                        self.assertFalse((self.project / "sandbox").exists())

    def test_new_manual_scaffold_and_all_guidance_surfaces_expose_the_convention(self):
        result = site_tools.new_web(self.project, site_profile_value="unaltremanual",
                                    title="Synthetic manual", default_lang="ca", languages=["ca"])
        self.assertTrue(result["ok"], result)
        policy = editorial.editorial_policy(self.project)
        self.assert_convention(policy)
        writing = (self.project / "context/writing-profile.md").read_text()
        self.assertEqual(policy["writing_profile"]["text"], writing)
        self.assertIn("second-person plural", writing)
        self.assertIn("descriptive prose", writing)
        self.assertIn("prose_check(target=source)", writing)
        components = site_tools.manual_authoring_capabilities(self.project)["components"]
        private = next(item for item in components if item["id"] == "private_practice_readings")
        self.assertIn("second-person plural", private["guidance"])
        self.assertIn("editorial_review_prepare(target=source", private["guidance"])
        guidance = mcp_server._manual_writing_guidance(self.project, ROOT)
        self.assertIn("second-person plural", guidance)
        self.assertIn("Project-specific writing profile:\n\n" + writing, guidance)

    def test_existing_local_profile_is_preserved_and_included_in_each_packet(self):
        self.configure()
        source = "practices/example/ca/alumnat/LLEGIU-ME.md"
        self.write(source, "---\ntitle: Lectura\nlang: ca\n---\n\nSeleccioneu la capa.\n")
        local = "# Local decisions\n\nPreserve the course terminology. Earlier example: selecciona.\n"
        path = self.write("context/writing-profile.md", local)
        packet = editorial.editorial_review_prepare(self.project, source)
        self.assert_convention(packet["policy"])
        self.assertEqual(packet["policy"]["writing_profile"]["text"], local)
        self.assertEqual(path.read_text(), local)
        self.assertEqual(packet["revision"], 0)

    def test_anchored_step_review_preserves_description_quotation_and_code(self):
        self.configure()
        source = "practices/example/ca/alumnat/LLEGIU-ME.md"
        singular = "Selecciona la capa i comprova el CRS."
        plural = "Seleccioneu la capa i comproveu el CRS."
        original = ("---\ntitle: Lectura\nlang: ca\ncontent_status: draft\n---\n\n"
                    "La capa representa els municipis.\n\n" + singular + "\n\n"
                    "> Selecciona la capa i comprova el CRS.\n\n"
                    "```text\nSelecciona la capa i comprova el CRS.\n```\n")
        path = self.write(source, original)
        checked = editorial.prose_check(self.project, source)
        self.assertTrue(checked["ok"], checked)  # No morphology detector is claimed.
        packet = editorial.editorial_review_prepare(self.project, source, "line")
        step = next(unit for unit in packet["fragments"] if unit["text"] == singular and unit["genre"] == "procedure")
        self.assertTrue(any(unit["genre"] == "quote" for unit in packet["fragments"]))
        report = {"id": "practice-team-line-1", "target": source, "kind": "line",
                  "source_digest": packet["source_digest"], "reviewer": "Test editor", "reviewer_kind": "agent",
                  "findings": [{"id": "team-addressee", "anchor": step["id"], "quote": singular,
                                "severity": "preference", "reason": "The step addresses a learner team.",
                                "suggestion": plural}]}
        recorded = editorial.editorial_review_record(self.project, report, packet["revision"])
        self.assertFalse(recorded["approves_content"])
        self.assertEqual(path.read_text(), original)
        revised = original.replace("\n" + singular + "\n", "\n" + plural + "\n", 1)
        path.write_text(revised, encoding="utf-8")
        status = editorial.editorial_status(self.project)
        self.assertTrue(status["reviews"]["practice-team-line-1"]["stale"])
        self.assertEqual(status["reviews"]["practice-team-line-1"]["findings"][0]["status"], "pending")
        copy = editorial.editorial_review_prepare(self.project, source, "copy")
        self.assertNotEqual(copy["source_digest"], packet["source_digest"])
        self.assertIn("La capa representa els municipis.", path.read_text())
        self.assertIn("> " + singular, path.read_text())
        self.assertIn("```text\n" + singular + "\n```", path.read_text())
        self.assertIn("content_status: draft", path.read_text())

    def test_profile_voices_and_grammatical_configuration_contract_do_not_change(self):
        for profile, voice in (("unaltreselfie", "personal"), ("unaltreprojecte", "institutional"),
                               ("unaltremanual", "impersonal"), ("unaltredocs", "impersonal")):
            self.configure(profile)
            policy = editorial.editorial_policy(self.project)
            self.assertEqual(policy["voice"], voice)
            self.assertEqual(policy["genres"], {})
            if profile != "unaltremanual":
                self.assertNotIn("second-person plural", " ".join(policy["guidance"]))
        self.configure()
        self.write("_chapters/ca/example.md", "---\ntitle: Concepte\nlang: ca\n---\n\n"
                   "La capa representa els municipis. Selecciona la capa.\n")
        self.assertTrue(editorial.prose_check(self.project)["ok"])
        for policy in ({"instruction_person": "second-person-plural"},
                       {"genres": {"procedure": {"voice": "second-person-plural"}}}):
            self.write("context/editorial-policy.json", json.dumps({"schema_version": 1, **policy}))
            self.assertFalse(editorial.prose_check(self.project)["ok"])

    def test_creation_and_review_sources_document_private_target_and_scope(self):
        paths = (
            "docs/agents/action-prompts/20-manual-teaching-materials.txt",
            "docs/agents/action-prompts/22-manual-style-audit.txt",
            "plugins/unaltraweb-site/skills/manual-pedagogical-writing/SKILL.md",
            "plugins/unaltraweb-site/agents/unaltraweb-manual-teacher.agent.md",
            "plugins/unaltraweb-site/agents/unaltraweb-manual-style-reviewer.agent.md",
        )
        for path in paths:
            with self.subTest(path=path):
                text = (ROOT / path).read_text()
                for required in ("second-person plural", "descriptive prose", "attributed quotations",
                                 "prose_check(target=source)", "editorial_review_prepare(target=source",
                                 "private", "grammatical person or number"):
                    self.assertIn(required, text)
        guide = (ROOT / "docs/_documentation/en/47-private-practice-pdfs.md").read_text()
        for required in ("all existing and future", "second-person plural", "attributed",
                         "Review each private source", 'target="practices/accessibility/ca/alumnat/LLEGIU-ME.md"',
                         "new retained run", "never replace the whole"):
            self.assertIn(required, guide)


if __name__ == "__main__":
    unittest.main()
