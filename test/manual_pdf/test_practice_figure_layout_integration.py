"""Runs in the existing protected manual-PDF integration job, without Docker."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "test"))

from unaltraweb_mcp import practice_pdf
from practice_figure_layout_smoke import MM, measure, write_png


@unittest.skipUnless(all(shutil.which(name) for name in ("pandoc", "xelatex", "pdftotext")),
                     "The native PDF worker supplies Pandoc, XeLaTeX and Poppler")
class PracticeFigureLayoutIntegrationTests(unittest.TestCase):
    def prepare(self, root, *, attributes="", multiline=False, large=False, opening=False):
        source = "practices/geometry/ca/alumnat/LLEGIU-ME.md"
        path = root / source
        path.parent.mkdir(parents=True)
        write_png(path.parent / "image.png", *( (1600, 2400) if large else (393, 122) ))
        caption = "CAPTIONA " + ("A measured multiline caption with several words. " * 22 if multiline else "A caption. ") + "ENDCAPTIONA"
        body = "" if opening else "PREVEND previous paragraph with descenders gypq.\n\n"
        path.write_text('---\ntitle: Geometry fixture\nlang: ca\npractice_title_only: true\n---\n\n'
                        + body + f'![Image description](image.png "{caption}"){attributes}\n')
        (root / "_config.yml").write_text(json.dumps({
            "title": "Synthetic course", "lang": "ca", "languages": ["ca"],
            "exclude": ["practices/", "practiques/", "sandbox/", "dist/"],
            "unaltraweb": {"site_profile": "unaltremanual", "manual": {"metadata": {"subject": "Geometry"}}}}))
        plan = practice_pdf.prepare(root, ROOT, source, "layout-v1", "native-test")
        snapshot = root / "snapshot"
        snapshot.mkdir()
        for name, raw in plan["files"].items():
            target = snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        metadata = yaml.safe_load((snapshot / "metadata.yml").read_text())
        metadata["practice-assets"] = {key: value.replace("/source/", str(snapshot) + "/")
                                       for key, value in metadata["practice-assets"].items()}
        (snapshot / "metadata.yml").write_text(yaml.safe_dump(metadata, allow_unicode=True))
        command = ["pandoc", str(snapshot / "source.md"),
                   "--from=markdown+fenced_divs+pipe_tables+link_attributes-raw_tex-raw_html",
                   "--standalone", "--number-sections", "--metadata-file=" + str(snapshot / "metadata.yml"),
                   "--template=" + str(snapshot / "practice.tex"), "-t", "latex", "-o", str(root / "figure.tex")]
        command.extend("--lua-filter=" + str(snapshot / name) for name in practice_pdf.FILTERS)
        return command

    def render(self, root, **options):
        command = self.prepare(root, **options)
        subprocess.run(command, cwd=root, check=True, capture_output=True)
        for _ in range(3):
            completed = subprocess.run(["xelatex", "-no-shell-escape", "-interaction=nonstopmode",
                                        "-halt-on-error", "figure.tex"], cwd=root, capture_output=True)
            self.assertEqual(completed.returncode, 0, completed.stdout.decode()[-6000:])
        return measure(root / "figure.pdf", None, "A", not options.get("opening", False))

    def test_caption_clearance_and_author_width_with_wrapped_caption(self):
        for multiline in (False, True):
            with self.subTest(multiline=multiline), tempfile.TemporaryDirectory() as directory:
                row = self.render(Path(directory), attributes="{width=45%}", multiline=multiline)
                self.assertGreater(row["preceding_clearance_bp"], 5.5)
                self.assertGreater(row["caption_image_clearance_bp"], 13)
                self.assertLess(row["caption_image_clearance_bp"], 20)
                self.assertAlmostEqual(row["image"]["width"], .45 * 257 * MM, delta=.1)
                self.assertAlmostEqual(row["image"]["width"] / row["image"]["height"], 393 / 122, delta=.001)
                if multiline:
                    self.assertGreaterEqual(row["caption_lines"], 3)

    def test_height_cap_page_break_and_discarded_top_clearance(self):
        for attributes, multiline in (("", False), ("{width=45% height=500mm}", False),
                                      ("{width=45% height=500mm}", True)):
            with self.subTest(attributes=attributes, multiline=multiline), tempfile.TemporaryDirectory() as directory:
                row = self.render(Path(directory), attributes=attributes, large=True, opening=True, multiline=multiline)
                self.assertEqual(row["pages"], 2, row)
                self.assertEqual(row["caption_page"], 1)
                self.assertLess(row["caption_top"], 20 * MM + 5)
                self.assertLessEqual(row["image"]["bottom"], 190 * MM + .1)
                self.assertLess(row["image"]["width"], .45 * 257 * MM)
                self.assertAlmostEqual(row["image"]["width"] / row["image"]["height"], 2 / 3, delta=.001)
                if multiline:
                    self.assertGreaterEqual(row["caption_lines"], 3)

    def test_invalid_widths_fail_and_internal_attribute_is_not_trusted(self):
        for width in ("0%", "-1%", "45evil", "nan%", "45%;write18"):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                command = self.prepare(root, attributes=f'{{width="{width}"}}')
                completed = subprocess.run(command, cwd=root, capture_output=True)
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn(b"Practice figure width", completed.stderr)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = self.prepare(root, attributes='{data-practice-max-width="UNTRUSTED"}')
            subprocess.run(command, cwd=root, check=True, capture_output=True)
            self.assertNotIn("UNTRUSTED", (root / "figure.tex").read_text())


if __name__ == "__main__":
    unittest.main()
