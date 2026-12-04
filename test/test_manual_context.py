from __future__ import annotations

from contextlib import contextmanager
import hashlib
import html
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from unaltraweb_mcp import manual_context as context
from unaltraweb_mcp import manual_context_sources as sources
from unaltraweb_mcp import site_tools, cli

FACTORY = Path(__file__).resolve().parents[1]


def write(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode())


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(root, paths, message="Fixture revision"):
    git(root, "add", "--", *paths)
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", message)


def fixture(root):
    config = {"theme": "unaltraweb", "title": "Manual de prova", "default_lang": "ca", "languages": ["ca", "en"],
              "exclude": ["tmp/"], "unaltraweb": {"site_profile": "unaltremanual", "manual": {"id": "fixture-manual-121", "collection": "chapters"}}}
    write(root, "_config.yml", yaml.safe_dump(config, allow_unicode=True))
    write(root, ".gitignore", "/tmp/\n")
    write(root, "_chapters/ca/first.md", '---\ntitle: Primer\nref: first\nlang: ca\nweight: 10\n---\nIntroducció exacta.\n\n## Mètode {#method}\n\nUn bloc de text.\n\n![Alt](assets/img/map.png "Mapa de prova"){: data-caption-source="Autoria sintètica"}\n\n### Detall {#detail}\n\nDescendent exacte.\n')
    image = io.BytesIO()
    Image.new("RGB", (12, 8), "navy").save(image, format="PNG")
    write(root, "assets/img/map.png", image.getvalue())
    git(root, "init", "-b", "fixture")
    commit(root, ["_config.yml", ".gitignore", "_chapters/ca/first.md", "assets/img/map.png"])


def unpack(result, root):
    package = root / result["path"]
    assert hashlib.sha256(package.read_bytes()).hexdigest() == result["sha256"]
    with tarfile.open(package) as archive:
        files = {member.name: archive.extractfile(member).read() for member in archive.getmembers()}
    manifest = json.loads(files.pop("manual-context.json"))
    return manifest, files


SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80"><rect width="120" height="80" fill="white"/><text x="10" y="40">Fixture</text></svg>'


def companion_receipt(root, owner):
    inputs = site_tools._companion_input_paths(root, owner)
    metadata = site_tools.component(owner)
    files = lambda paths: [{"path": path.relative_to(root).as_posix(), "sha256": context.digest(path.read_bytes())} for path in paths]
    receipt = {"schema_version": 1, "provider": owner, "provider_version": metadata["version"], "release": metadata["release"],
               "request_sha256": site_tools._companion_request_sha256(root, owner, inputs), "ok": True,
               "inputs": files(site_tools._companion_expected_inputs(root, owner, inputs)),
               "artifacts": files(site_tools._companion_expected_outputs(root, owner, inputs))}
    write(root, f".unaltraweb/receipts/{owner}.json", json.dumps(receipt))


def computation_fixture(root, *, chapter=False, inputs=None, engine_files=None):
    native = sources.module(FACTORY, "scripts/computations/render.py")
    config = {"version": 1, "source_roots": ["_chapters", "assets/compute"]}
    if engine_files:
        config["engines"] = {"python": {"fingerprint_paths": engine_files}}
    write(root, ".unaltraweb/computations.yml", yaml.safe_dump(config))
    source = "_chapters/ca/first.qmd" if chapter else "assets/compute/figure.qmd"
    metadata = {"engine": "python"} if chapter else {"engine": "python", "mode": "figure", "outputs": ["assets/img/figure.svg"]}
    if inputs is not None:
        metadata["inputs"] = inputs
    write(root, source, "---\n" + yaml.safe_dump({"title": "Fixture", "ref": "first" if chapter else "figure", "lang": "ca", "unaltraweb_compute": metadata}) + "---\nFixture executable source; no execution claimed.\n")
    if not chapter:
        write(root, "assets/img/figure.svg", SVG)
    config, path = native.load_config(root)
    record, = native.discover_sources(root, config)
    fingerprint, deps, image = native.fingerprint(root, config, path, record)
    saved = {"fingerprint": fingerprint, "dependencies": deps, "image": image, "image_identity": native.inspect_image(image["image"])}
    if chapter:
        saved.update(output={"path": record["output_path"], **native.file_signature(record["output"])}, assets=[])
    else:
        saved["outputs"] = [{"path": path, **native.file_signature(root / path)} for path in record["output_paths"]]
    write(root, ".unaltraweb/computations.lock.json", json.dumps({"version": 1, "records": {source: saved}}))
    return source


class ManualContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture(self.root)

    def export(self, name="first", **kwargs):
        return context.export(self.root, FACTORY, name, **kwargs)

    def reference(self, source):
        path = self.root / "_chapters/ca/first.md"
        write(self.root, "_chapters/ca/first.md", path.read_text().replace("assets/img/map.png", source))

    def test_actual_one_chapter_static_export_and_exact_closure(self):
        result = self.export()
        manifest, files = unpack(result, self.root)
        self.assertEqual(manifest["manual"]["id"], "fixture-manual-121")
        self.assertFalse(manifest["manual"]["dirty"])
        self.assertEqual([s["id"] for s in manifest["chapters"][0]["sections"]], ["first#intro", "first#method", "first#detail"])
        self.assertEqual(set(manifest["files"]), set(files))
        for name, data in files.items():
            self.assertEqual(manifest["files"][name], {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)})
        self.assertEqual(manifest["figures"][0]["credits"], "Autoria sintètica")
        texts = [files[s["path"]].decode() for s in manifest["chapters"][0]["sections"]]
        self.assertEqual(texts[0], "Introducció exacta.\n\n")
        self.assertNotIn("Descendent exacte", texts[1])
        self.assertEqual(texts[2].count("Descendent exacte"), 1)
        self.assertIn("(/figures/", texts[1])
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.export()

    def test_rejects_absent_external_and_symlink_figures(self):
        original = (self.root / "_chapters/ca/first.md").read_text()
        for value in ("https://example.org/p.png", "../secret.png", "assets/img/missing.png", "assets/img/map.png?x=1"):
            with self.subTest(value=value):
                write(self.root, "_chapters/ca/first.md", original.replace("assets/img/map.png", value))
                with self.assertRaises((ValueError, RuntimeError)):
                    self.export()
        write(self.root, "_chapters/ca/first.md", original)
        (self.root / "assets/img/map.png").rename(self.root / "assets/img/real.png")
        (self.root / "assets/img/map.png").symlink_to("real.png")
        with self.assertRaisesRegex(ValueError, "Unsafe|unreadable|Symlink"):
            self.export()

    def test_selection_and_dirty_revision(self):
        result = self.export(sections=["first#detail"])
        manifest, files = unpack(result, self.root)
        self.assertEqual(manifest["figures"], [])
        self.assertEqual(len(files), 1)
        write(self.root, "_chapters/ca/second.md", "---\ntitle: Segon\nref: second\nlang: ca\nweight: 1\npdf: false\n---\nUn altre text.\n")
        result2 = self.export("second", chapters=["first", "second"])
        next_manifest, _ = unpack(result2, self.root)
        self.assertEqual([c["ref"] for c in next_manifest["chapters"]], ["second", "first"])
        self.assertEqual(next_manifest["manual"]["id"], manifest["manual"]["id"])
        self.assertTrue(next_manifest["manual"]["dirty"])
        self.assertNotEqual(next_manifest["manual"]["source_sha256"], manifest["manual"]["source_sha256"])

    def test_receiver_incompatible_capture_svg_is_not_silently_replaced(self):
        text = (self.root / "_chapters/ca/first.md").read_text().replace("map.png", "capture.svg")
        write(self.root, "_chapters/ca/first.md", text)
        write(self.root, "assets/img/capture.svg", '<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/png;base64,AAAA"/></svg>')
        with self.assertRaisesRegex(ValueError, "Itemarium v1 cannot receive"):
            self.export()

    def test_new_source_during_export_refuses_seal(self):
        original = context.unchanged
        def concurrent(project, cache, walks):
            write(project, "_chapters/ca/added.md", "---\ntitle: Added\nref: added\nlang: ca\n---\nText.\n")
            return original(project, cache, walks)
        with patch.object(context, "unchanged", side_effect=concurrent):
            with self.assertRaisesRegex(ValueError, "inventory changed"):
                self.export()

    def test_language_variants_and_default_fallback(self):
        write(self.root, "_chapters/en/first.md", '---\ntitle: First\nref: first\nlang: en\n---\nText.\n\n![Alt](assets/img/map.png "Caption")\n')
        original = (self.root / "assets/img/map.png").read_bytes()
        write(self.root, "assets/img/map.en.png", original)
        manifest, _ = unpack(self.export(language="en"), self.root)
        self.assertEqual(manifest["figures"][0]["language"], "en")
        self.assertEqual(manifest["figures"][0]["source"]["path"], "assets/img/map.en.png")
        (self.root / "assets/img/map.en.png").unlink()
        fallback, _ = unpack(self.export("fallback", language="en"), self.root)
        self.assertEqual(fallback["figures"][0]["language"], "ca")
        with self.assertRaisesRegex(ValueError, "configured"):
            self.export("bad", language="fr")

    def test_components_includes_citations_and_literal_code(self):
        write(self.root, "_bibliography/manual.bib", '@book{fixture, title={A verified title}, author={Writer, A}, year={2026}, url={https://example.org/reference}}')
        write(self.root, "_data/i18n/ca.yml", 'callouts:\n  warning: AVÍS\n')
        write(self.root, "_includes/context.md", 'Definició\n: Explicació exacta.\n\n>>>> Una advertència.\n\n{% cite fixture %}\n\n::: table "Taula"\n| A | B |\n| --- | --- |\n| 1 | 2 |\n:::\n\n::: subfigures a "Grup"\n![El `codi`](assets/img/map.png "Peu `literal`")\n:::\n\n::: listing "Exemple"\n```python\nprint("{% include absent.md %}")\n```\n:::\n')
        write(self.root, "_chapters/ca/first.md", '---\ntitle: Primer\nref: first\nlang: ca\n---\n{% include context.md %}\n')
        manifest, files = unpack(self.export(), self.root)
        text = "".join(files[part["path"]].decode() for part in manifest["chapters"][0]["sections"])
        self.assertIn("Definició\n: Explicació exacta.", text)
        self.assertIn("**AVÍS**", text)
        self.assertIn("A verified title", text)
        self.assertIn('print("{% include absent.md %}")', text)
        self.assertNotIn("::: table", text)
        self.assertEqual(manifest["figures"][0]["caption"], "Peu `literal`")

    def test_edited_diagram_receipt_and_source_staleness(self):
        write(self.root, "assets/diagrams/a.mmd", "flowchart LR\n A-->B\n")
        write(self.root, "assets/diagrams/a.mmd.svg", SVG)
        write(self.root, "assets/diagrams/a.mmd.edited.svg", SVG.replace("Fixture", "Edited"))
        companion_receipt(self.root, "diavisuals")
        self.reference("assets/diagrams/a.mmd")
        manifest, files = unpack(self.export(), self.root)
        figure = manifest["figures"][0]
        self.assertEqual(figure["resolution"]["kind"], "diagram")
        self.assertTrue(figure["resolution"]["edited"])
        self.assertIn(b"Edited", files[figure["path"]])
        receipt = json.loads((self.root / "tmp/manual-context/first/receipt.json").read_text())
        evidence = receipt["resolution_evidence"][figure["resolution"]["receipt_sha256"]]
        self.assertEqual(evidence["effective_sha256"], context.digest(files[figure["path"]]))
        write(self.root, "assets/diagrams/a.mmd.edited.svg", SVG.replace("Fixture", "Changed"))
        with self.assertRaisesRegex(ValueError, "Diagram receipt"):
            self.export("changed")

    def test_computation_outputs_edits_and_stale_sources(self):
        source = computation_fixture(self.root)
        write(self.root, "assets/img/figure.edited.svg", SVG.replace("Fixture", "Edited"))
        self.reference(source)
        manifest, files = unpack(self.export(), self.root)
        self.assertTrue(manifest["figures"][0]["resolution"]["edited"])
        self.assertEqual(manifest["figures"][0]["resolution"]["kind"], "computation")
        self.assertFalse(any(path.endswith(".qmd") for path in files))
        write(self.root, source, (self.root / source).read_text() + "Changed source\n")
        with self.assertRaisesRegex(ValueError, "source_or_environment_changed"):
            self.export("stale")

    def test_computation_modified_unmanaged_and_old_edited_refusals(self):
        source = computation_fixture(self.root)
        self.reference(source)
        write(self.root, "assets/img/figure.edited.svg", SVG)
        base_time = (self.root / "assets/img/figure.svg").stat().st_mtime_ns
        os.utime(self.root / "assets/img/figure.edited.svg", ns=(base_time-100000, base_time-100000))
        with self.assertRaisesRegex(ValueError, "predates"):
            self.export()
        (self.root / "assets/img/figure.edited.svg").unlink()
        write(self.root, "assets/img/figure.svg", SVG.replace("Fixture", "Modified"))
        with self.assertRaisesRegex(ValueError, "output_modified"):
            self.export()
        (self.root / ".unaltraweb/computations.lock.json").unlink()
        with self.assertRaisesRegex(ValueError, "present_unmanaged"):
            self.export()

    def test_generated_chapter_is_checked_and_exports_only_effective_markdown(self):
        source = computation_fixture(self.root, chapter=True)
        manifest, files = unpack(self.export(), self.root)
        self.assertTrue(any(b"Descendent exacte" in data for data in files.values()))
        write(self.root, source, (self.root / source).read_text() + "Changed\n")
        with self.assertRaisesRegex(ValueError, "source_or_environment_changed"):
            self.export("stale")

    def test_vega_uses_exact_manifest_output_and_checks_local_data(self):
        write(self.root, "assets/charts/bars.vl.json", json.dumps({"data": {"url": "assets/charts/data.csv"}, "mark": "bar"}))
        write(self.root, "assets/charts/data.csv", "x,y\n1,2\n")
        write(self.root, "assets/charts/bars.edited.svg", SVG)
        write(self.root, ".vegavisuals.yml", yaml.safe_dump({"version": 1, "profile": "default", "family": "default", "visualizations": [
            {"name": "bars", "source": "assets/charts/bars.vl.json", "output": "assets/charts/bars.edited.svg"}]}))
        companion_receipt(self.root, "vegavisuals")
        self.reference("assets/charts/bars.vl.json")
        manifest, _ = unpack(self.export(), self.root)
        self.assertEqual(manifest["figures"][0]["resolution"]["kind"], "vega")
        self.assertTrue(manifest["figures"][0]["resolution"]["edited"])
        write(self.root, "assets/charts/data.csv", "x,y\n1,3\n")
        with self.assertRaisesRegex(ValueError, "Vega receipt"):
            self.export("changed")

    def test_missing_capture_receipt_and_qgis_provenance_fail_explicitly(self):
        write(self.root, "assets/captures/site.capture.yml", "version: 1\npath: /ca/\n")
        self.reference("assets/captures/site.capture.yml")
        with self.assertRaisesRegex(ValueError, "Web captures are not current"):
            self.export()
        (self.root / "assets/captures/site.capture.yml").unlink()
        write(self.root, "assets/img/qgis.svg", SVG.replace("<rect", '<metadata>unaltracaptura-qgis</metadata><rect'))
        path = self.root / "_chapters/ca/first.md"
        write(self.root, "_chapters/ca/first.md", path.read_text().replace("assets/captures/site.capture.yml", "assets/img/qgis.svg"))
        with self.assertRaisesRegex(ValueError, "QGIS capture handoff is not supported"):
            self.export()

    def test_html_image_and_active_html_refusal(self):
        write(self.root, "_chapters/ca/first.md", '---\ntitle: Primer\nref: first\nlang: ca\n---\nText\n<img src="assets/img/map.png" alt="Alt" title="Peu">\n')
        manifest, files = unpack(self.export(), self.root)
        self.assertEqual(manifest["figures"][0]["caption"], "Peu")
        self.assertIn(b'<img src="/figures/', next(data for path, data in files.items() if path.endswith(".md")))
        write(self.root, "_chapters/ca/first.md", (self.root / "_chapters/ca/first.md").read_text() + "<iframe src='https://example.org/'></iframe>")
        with self.assertRaisesRegex(ValueError, "Unsupported active"):
            self.export("active")

    def test_no_binding_override_private_paths_and_invalid_selection(self):
        write(self.root, "practiques/private.png", (self.root / "assets/img/map.png").read_bytes())
        self.reference("practiques/private.png")
        result = site_tools.manual_context_export(self.root, FACTORY, "private")
        self.assertFalse(result["ok"])
        self.assertIn("public manual", result["error"])
        with patch.object(context, "active_runtime") as active:
            active.return_value.project = Path("/another-workspace")
            with self.assertRaisesRegex(ValueError, "bound"):
                self.export()
        with self.assertRaisesRegex(ValueError, "bounded list"):
            self.export(chapters="first")
        args = cli.build_parser().parse_args(["--project", str(self.root), "mcp", "manual-context-export", "--name", "cli", "--chapter", "first"])
        self.assertEqual(args.chapter, ["first"])

    def test_schema_contract_and_exact_blocks_ignore_code_headings(self):
        schema = json.loads((FACTORY / "src/unaltraweb_mcp/manual-context-v1.schema.json").read_text())
        manifest, _ = unpack(self.export(), self.root)
        import jsonschema
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(manifest)
        text = "Introduction.\n\n```md\n## Literal heading\n```\n\n## Heading {#stable}\nText.\n\n### Child {#child}\nChild.\n"
        parts = context.split_sections(text, "chapter", "Title")
        self.assertEqual([row[0]["id"] for row in parts], ["chapter#intro", "chapter#stable", "chapter#child"])
        self.assertEqual("".join(block for _, block in parts), text)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            context.split_sections("## A {#same}\nA.\n## B {#same}\nB.\n", "chapter", "Title")

    def test_complete_capture_check_and_current_edited_byte_evidence(self):
        native = sources.module(FACTORY, "scripts/web_captures/render.py")
        native.factory_root = lambda: FACTORY
        source = "assets/captures/site.capture.yml"
        write(self.root, source, "version: 1\npath: /ca/\n")
        record, = native.discover(self.root)
        write(self.root, "assets/captures/site.capture.png", (self.root / "assets/img/map.png").read_bytes())
        write(self.root, "assets/captures/site.capture.svg", SVG)
        fingerprint, dependencies, image = native.fingerprint(self.root, record)
        saved = {"fingerprint": fingerprint, "image_identity": {key: value for key, value in image.items() if key != "image"},
                 "dependencies": dependencies, "png": native.file_signature(record["png"]), "svg": native.file_signature(record["svg"])}
        write(self.root, ".unaltraweb/web-captures.lock.json", json.dumps({"version": 1, "records": {source: saved}}))
        self.reference(source)
        manifest, _ = unpack(self.export(), self.root)
        self.assertEqual(manifest["figures"][0]["resolution"]["kind"], "web-capture")
        # A native edited capture keeps the producer's PNG/fingerprint metadata.
        metadata = {"png_sha256": saved["png"]["sha256"], "fingerprint": fingerprint}
        import html
        edited = SVG.replace("<rect", '<metadata id="unaltraweb-capture">' + html.escape(json.dumps(metadata)) + '</metadata><rect')
        self.assertIsNotNone(native.SVG_METADATA_RE.search(edited))
        write(self.root, "assets/captures/site.capture.edited.svg", edited)
        newer, _ = unpack(self.export("edited"), self.root)
        self.assertTrue(newer["figures"][0]["resolution"]["edited"])
        write(self.root, source, "version: 1\npath: /changed/\n")
        with self.assertRaisesRegex(ValueError, "Web captures are not current"):
            self.export("stale")

    def test_translated_diagram_uses_complete_suffix_and_fallback(self):
        write(self.root, "_chapters/en/first.md", '---\ntitle: First\nref: first\nlang: en\n---\n![A](assets/diagrams/a.mmd "Caption")\n')
        for language in ("", ".en"):
            write(self.root, f"assets/diagrams/a{language}.mmd", "flowchart LR\n A-->B\n")
            write(self.root, f"assets/diagrams/a{language}.mmd.svg", SVG)
        companion_receipt(self.root, "diavisuals")
        manifest, _ = unpack(self.export(language="en"), self.root)
        self.assertEqual(manifest["figures"][0]["source"]["path"], "assets/diagrams/a.en.mmd")
        self.assertEqual(manifest["figures"][0]["language"], "en")

    def test_svg_external_style_data_and_entities_rejected(self):
        self.reference("assets/img/a.svg")
        for value in ('<svg xmlns="http://www.w3.org/2000/svg"><style>@import "https://bad/";</style></svg>',
                      '<svg xmlns="http://www.w3.org/2000/svg"><rect style="fill:url(https://bad/)"/></svg>',
                      '<!DOCTYPE svg [<!ENTITY x "data">]><svg xmlns="http://www.w3.org/2000/svg">&x;</svg>',
                      '<svg xmlns="http://www.w3.org/2000/svg"><use href="/etc/passwd"/></svg>'):
            write(self.root, "assets/img/a.svg", value)
            with self.assertRaises(ValueError):
                self.export()

    def test_literal_unclosed_and_indented_code_are_not_executed_or_resolved(self):
        body = 'Introduction.\n\n    {% include missing.md %}\n\n```md\n![Example](https://example.org/no.png)\n{% include absent.md %}\n'
        write(self.root, "_chapters/ca/first.md", '---\ntitle: First\nref: first\nlang: ca\n---\n' + body)
        manifest, files = unpack(self.export(), self.root)
        self.assertEqual(files[manifest["chapters"][0]["sections"][0]["path"]].decode(), body)
        self.assertEqual(manifest["figures"], [])

    def test_unexpected_retained_file_prevents_seal(self):
        original = context._write
        injected = False
        def write_extra(fd, path, content):
            nonlocal injected
            original(fd, path, content)
            if not injected:
                injected = True
                original(fd, "unexpected.txt", b"Concurrent unknown file")
        with patch.object(context, "_write", side_effect=write_extra):
            with self.assertRaisesRegex(ValueError, "unexpected files"):
                self.export()
        self.assertFalse((self.root / "tmp/manual-context/first/receipt.json").exists())
        self.assertTrue((self.root / "tmp/manual-context/first/unexpected.txt").is_file())

    def test_private_declared_computation_input_is_checked_not_transported(self):
        path = "_practices/course/data/input.csv"
        sentinel = b"PRIVATE_INPUT_SENTINEL,123\n"
        write(self.root, path, sentinel)
        source = computation_fixture(self.root, inputs=[path])
        self.reference(source)
        result = self.export()
        manifest, files = unpack(result, self.root)
        receipt = json.loads((self.root / result["receipt"]).read_bytes())
        self.assertEqual(receipt["inputs"][path], context.digest(sentinel))
        transported = json.dumps(manifest).encode() + b"".join(files.values())
        self.assertNotIn(sentinel, transported)
        self.assertNotIn(path.encode(), transported)
        self.assertEqual(set(files), set(manifest["files"]))
        write(self.root, "_chapters/ca/other.md", "---\ntitle: Other\nref: other\nlang: ca\n---\nNo computed figure here.\n")
        other, _ = unpack(self.export("other", chapters=["other"]), self.root)
        self.assertEqual(other["figures"], [])
        # Chapter selection must not hide a changed dependency elsewhere.
        write(self.root, path, sentinel + b"changed\n")
        with self.assertRaisesRegex(ValueError, "source_or_environment_changed"):
            self.export("changed", chapters=["other"])
        (self.root / path).unlink()
        with self.assertRaisesRegex(ValueError, "Missing declared dependency"):
            self.export("missing")

    def test_yaml_computation_data_is_opaque_and_still_fingerprinted(self):
        path = "_practices/course/data/parameters.yml"
        data = b"defaults: &defaults {value: PRIVATE_YAML_SENTINEL}\nselected: *defaults\n"
        write(self.root, path, data)
        source = computation_fixture(self.root, inputs=[path])
        self.reference(source)
        result = self.export()
        manifest, files = unpack(result, self.root)
        receipt = json.loads((self.root / result["receipt"]).read_bytes())
        self.assertEqual(receipt["inputs"][path], context.digest(data))
        transported = json.dumps(manifest).encode() + b"".join(files.values())
        self.assertNotIn(b"PRIVATE_YAML_SENTINEL", transported)
        self.assertNotIn(path.encode(), transported)
        write(self.root, path, data + b"changed: true\n")
        with self.assertRaisesRegex(ValueError, "source_or_environment_changed"):
            self.export("changed-yaml")

    def test_configuration_yaml_aliases_remain_refused_after_opaque_copy(self):
        path = "assets/data/settings.yaml"
        data = b"defaults: &defaults {value: 1}\nselected: *defaults\n"
        write(self.root, path, data)
        with context.Reader(self.root) as reader, tempfile.TemporaryDirectory() as temp:
            snapshot = context.Snapshot(reader, Path(temp))
            self.assertEqual(snapshot.copy(path, opaque=True), data)
            with self.assertRaisesRegex(ValueError, "aliases/anchors"):
                snapshot.copy(path)
        with (self.root / "_config.yml").open("ab") as stream:
            stream.write(data)
        with self.assertRaisesRegex(ValueError, "aliases/anchors"):
            self.export("invalid-config")

    def test_private_dependency_does_not_authorize_image_or_include(self):
        path = "_practices/course/data/private.svg"
        write(self.root, path, SVG)
        computation_fixture(self.root, inputs=[path])
        self.reference(path)
        with self.assertRaisesRegex(ValueError, "public manual source roots"):
            self.export()
        write(self.root, "_chapters/ca/first.md", '---\ntitle: First\nref: first\nlang: ca\n---\n{% include_relative ../../_practices/course/data/private.svg %}\n')
        with self.assertRaises(ValueError):
            self.export()

    def test_private_dependency_symlink_and_traversal_are_refused(self):
        path = "_practices/course/data/input.csv"
        write(self.root, path, "value\n1\n")
        computation_fixture(self.root, inputs=[path])
        (self.root / path).unlink()
        (self.root / path).symlink_to(self.root / "_config.yml")
        with self.assertRaises(ValueError):
            self.export()
        with context.Reader(self.root) as reader, tempfile.TemporaryDirectory() as temp:
            snapshot = context.Snapshot(reader, Path(temp))
            for value in ("_practices", "_practices/course", "_practices/course/../secret", "_practices/course/.env", "../input", ".git/config"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    snapshot.computation_input(value)

    def test_declared_root_environment_inputs_remain_check_only(self):
        write(self.root, "Dockerfile.compute-python", "# fixture environment\n")
        write(self.root, "requirements-compute.txt", "fixture-environment-pin\n")
        computation_fixture(self.root, engine_files=["Dockerfile.compute-python", "requirements-compute.txt"])
        result = self.export()
        manifest, files = unpack(result, self.root)
        receipt = json.loads((self.root / result["receipt"]).read_bytes())
        self.assertIn("Dockerfile.compute-python", receipt["inputs"])
        self.assertNotIn(b"fixture-environment-pin", b"".join(files.values()) + json.dumps(manifest).encode())
        write(self.root, "requirements-compute.txt", "changed-environment\n")
        with self.assertRaisesRegex(ValueError, "source_or_environment_changed"):
            self.export("changed")

    def test_private_root_cannot_be_promoted_through_collection_setting(self):
        config = yaml.safe_load((self.root / "_config.yml").read_text())
        config["unaltraweb"]["manual"]["collection"] = "practices"
        write(self.root, "_config.yml", yaml.safe_dump(config))
        with self.assertRaisesRegex(ValueError, "public manual source roots"):
            self.export()

    def test_private_dependency_retains_the_existing_reader_size_bound(self):
        path = "_practices/course/data/input.bin"
        write(self.root, path, b"x" * (context.MAX_FILE + 1))
        computation_fixture(self.root, inputs=[path])
        with self.assertRaisesRegex(ValueError, "bounded regular file: _practices"):
            self.export()

    def test_malformed_computation_declarations_have_typed_refusals(self):
        write(self.root, ".unaltraweb/computations.yml", "version: 1\nsource_roots: [assets/compute]\n")
        write(self.root, "assets/compute/a.qmd", "---\ntitle: Fixture\nlang: ca\nref: fixture\nunaltraweb_compute:\n  engine: python\n  inputs: _practices/course/data.csv\n---\nText\n")
        result = site_tools.manual_context_export(self.root, FACTORY, "malformed")
        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "UW-MANUAL-CONTEXT")
        self.assertIn("list of non-empty literal paths", result["error"])

    def test_html_inline_code_metadata_and_identity_are_restored(self):
        front = '---\ntitle: First\nref: first\nlang: ca\n---\n'
        body = '<img src="assets/img/map.png" alt="Alt `code`" title="Caption `literal`" data-caption-source="Credit `name`">\n'
        write(self.root, "_chapters/ca/first.md", front + body)
        first, _ = unpack(self.export(), self.root)
        figure = first["figures"][0]
        self.assertEqual((figure["alt"], figure["caption"], figure["credits"]), ("Alt `code`", "Caption `literal`", "Credit `name`"))
        self.assertNotIn("UNALTRAWEBEXPORTPROTECTED", json.dumps(first))
        write(self.root, "_chapters/ca/first.md", front + '`Unrelated code`\n\n' + body)
        second, _ = unpack(self.export("second"), self.root)
        self.assertEqual(figure, second["figures"][0])

    def test_html_protected_entities_are_decoded_once(self):
        body = '<img src="assets/img/map.png" alt="Alt `a&quot;b` &amp;quot;" title="Caption `a&amp;lt;b`">\n'
        write(self.root, "_chapters/ca/first.md", '---\ntitle: First\nref: first\nlang: ca\n---\n' + body)
        manifest, _ = unpack(self.export(), self.root)
        self.assertEqual(manifest["figures"][0]["alt"], 'Alt `a"b` &quot;')
        self.assertEqual(manifest["figures"][0]["caption"], 'Caption `a&lt;b`')


# Synthetic data only: real bibtexparser semantics, not an external bibliography.
BIBLIOGRAPHY = r"""@string{institution = {Institut Àrea}}

@article{Standard2025,
  title = {Mesura i geografia},
  author = {Writer, Bea},
  journal = {Journal original},
  year = {2025},
  doi = {10.1234/fixture},
  url = {https://example.org/article}
}

@online{WebOnline2026,
  title = institution # { — {SIG} i caf{\'e}},
  author = {Garc{\'i}a, Ana},
  year = {2026},
  month = jan,
  url = {https://example.org/online?x=1&y=2},
  manual_url = {https://example.org/manual},
  website = {https://example.org/site},
  link = {https://example.org/not-an-alias}
}

@book{Book2024,
  title = {Llibre estàndard},
  author = {Rius, Joan},
  publisher = {Edició},
  year = {2024}
}

@legislation{Law2020,
  title = {Norma de prova},
  author = {{Autoritat}},
  year = {2020},
  url = {https://example.org/law}
}
"""


class ManualContextBibliographyTests(unittest.TestCase):
    """Use the real parser through Projection/export; no parser or resolver mock."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture(self.root)
        self.config = yaml.safe_load((self.root / "_config.yml").read_text())
        self.manual = context._manual_builder(FACTORY)
        write(self.root, "_bibliography/manual.bib", BIBLIOGRAPHY)

    @contextmanager
    def projection(self):
        with context.Reader(self.root, max_bytes=context.MAX_FILE, max_total_bytes=context.MAX_TOTAL) as reader, tempfile.TemporaryDirectory() as temporary:
            yield context.Projection(context.Snapshot(reader, Path(temporary)), self.manual, self.config, "ca", FACTORY)

    def chapter(self, body):
        write(self.root, "_chapters/ca/first.md", "---\ntitle: Primer\nref: first\nlang: ca\n---\n" + body)

    def export_text(self, name="bibliography"):
        result = context.export(self.root, FACTORY, name, language="ca")
        manifest, files = unpack(result, self.root)
        text = "".join(files[part["path"]].decode("utf-8") for part in manifest["chapters"][0]["sections"])
        return result, manifest, files, text

    def test_projection_preserves_keys_types_unicode_macros_fields_and_input_order(self):
        with self.projection() as projection:
            entries = projection.bibliography_entries()
            self.assertEqual(list(entries), ["Standard2025", "WebOnline2026", "Book2024", "Law2020"])
            self.assertEqual([row["ENTRYTYPE"] for row in entries.values()], ["article", "online", "book", "legislation"])
            self.assertEqual([row["ID"] for row in entries.values()], list(entries))
            online = entries["WebOnline2026"]
            self.assertEqual(online["title"], "Institut Àrea — SIG i café")
            self.assertEqual(online["author"], "García, Ana")
            self.assertEqual(online["month"], "January")
            self.assertEqual(online["url"], "https://example.org/online?x=1&y=2")
            self.assertEqual(online["manual_url"], "https://example.org/manual")
            self.assertEqual(online["website"], "https://example.org/site")
            self.assertEqual(online["link"], "https://example.org/not-an-alias")
            self.assertNotIn("journal", online)
            self.assertEqual(entries["Standard2025"]["journal"], "Journal original")
            self.assertEqual(entries["Book2024"]["publisher"], "Edició")
            self.assertIs(projection.bibliography_entries(), entries)
        self.assertEqual((self.root / "_bibliography/manual.bib").read_text(encoding="utf-8"), BIBLIOGRAPHY)

    def test_fixture_export_resolves_multiple_mixed_citations_and_references(self):
        self.chapter("Text català.\n\n{% cite @WebOnline2026 Standard2025 @WebOnline2026 Law2020 %}\n\n"
                     "Literal `{% cite genuinelyMissing %}`.\n\n```liquid\n{% cite alsoMissing %}\n```\n")
        result, manifest, files, text = self.export_text()
        self.assertEqual(result["state"], "sealed")
        self.assertFalse(result["publishes"])
        self.assertIn("[WebOnline2026; Standard2025; WebOnline2026; Law2020]", text)
        self.assertIn("`{% cite genuinelyMissing %}`", text)
        self.assertIn("{% cite alsoMissing %}", text)
        self.assertEqual(text.count("## References {#manual-context-references}"), 1)
        for key in ("Law2020", "Standard2025", "WebOnline2026"):
            self.assertEqual(text.count("- **" + key + "**:"), 1)
        self.assertLess(text.index("- **Law2020**:"), text.index("- **Standard2025**:"))
        self.assertLess(text.index("- **Standard2025**:"), text.index("- **WebOnline2026**:"))
        self.assertNotIn("- **Book2024**:", text)
        self.assertIn("Institut Àrea — SIG i café", text)
        self.assertIn("García, Ana", text)
        for link in ("[doi](<https://doi.org/10.1234/fixture>)", "[url](<https://example.org/online?x=1&y=2>)",
                     "[manual_url](<https://example.org/manual>)", "[website](<https://example.org/site>)"):
            self.assertIn(link, text)
        receipt = json.loads((self.root / result["receipt"]).read_bytes())
        self.assertEqual(receipt["inputs"]["_bibliography/manual.bib"], context.digest(BIBLIOGRAPHY.encode("utf-8")))
        self.assertNotIn("_bibliography/manual.bib", manifest["files"])
        self.assertEqual(set(files), set(manifest["files"]))

    def test_fixture_bibliography_include_projects_all_entry_types(self):
        self.chapter("{% include manual-bibliography.liquid %}\n")
        _, _, _, text = self.export_text()
        keys = ["Book2024", "Law2020", "Standard2025", "WebOnline2026"]
        positions = [text.index("- **" + key + "**:") for key in keys]
        self.assertEqual(positions, sorted(positions))
        for key in keys:
            self.assertEqual(text.count("- **" + key + "**:"), 1)
        self.assertIn("Llibre estàndard", text)
        self.assertIn("Norma de prova", text)
        self.assertNotIn("{% include", text)

    def test_genuinely_absent_citation_and_reference_keys_still_refuse(self):
        self.chapter("{% cite WebOnline2026 genuinelyMissing %}\n")
        with self.assertRaisesRegex(ValueError, "unknown manual citation key"):
            context.export(self.root, FACTORY, "absent", language="ca")
        self.assertFalse((self.root / "tmp/manual-context/absent").exists())
        with self.projection() as projection:
            self.assertIn("WebOnline2026", projection.bibliography_entries())
            with self.assertRaisesRegex(ValueError, "Unknown citation key genuinelyMissing"):
                projection.references(["genuinelyMissing"])

    def test_real_duplicate_online_mixed_and_standard_entries_still_refuse(self):
        self.chapter("{% cite WebOnline2026 %}\n")
        for index, (key, kind) in enumerate((("WebOnline2026", "online"), ("WebOnline2026", "book"), ("Book2024", "book"))):
            with self.subTest(key=key, kind=kind):
                write(self.root, "_bibliography/manual.bib", BIBLIOGRAPHY + "\n@" + kind + "{" + key + ", title={Duplicate}, year={2026}}\n")
                name = "duplicate-" + str(index)
                with self.assertRaisesRegex(ValueError, "duplicate keys or exceeds its bound"):
                    context.export(self.root, FACTORY, name, language="ca")
                self.assertFalse((self.root / ("tmp/manual-context/" + name)).exists())

    def test_missing_titles_and_unsafe_reference_urls_still_refuse(self):
        self.chapter("{% cite WebOnline2026 %}\n")
        cases = (("unsafe-url", "@online{WebOnline2026, title={Web}, url={file:///etc/passwd}}", "unsupported url URL"),
                 ("missing-title", "@online{WebOnline2026, author={Writer, A}, year={2026}}", "has no title"))
        for name, bibliography, error in cases:
            with self.subTest(name=name):
                write(self.root, "_bibliography/manual.bib", bibliography)
                with self.assertRaisesRegex(ValueError, error):
                    context.export(self.root, FACTORY, name, language="ca")
                self.assertFalse((self.root / ("tmp/manual-context/" + name)).exists())

    def test_real_online_entries_keep_the_5000_entry_bound(self):
        bibliography = "".join("@online{web" + str(index) + ", title={Resource}}\n" for index in range(5000))
        write(self.root, "_bibliography/manual.bib", bibliography)
        with self.projection() as projection:
            entries = projection.bibliography_entries()
            self.assertEqual(len(entries), 5000)
            self.assertEqual(list(entries)[-1], "web4999")
            self.assertTrue(all(row["ENTRYTYPE"] == "online" for row in entries.values()))
        write(self.root, "_bibliography/manual.bib", bibliography + "@online{web5000, title={Resource}}\n")
        with self.projection() as projection:
            with self.assertRaisesRegex(ValueError, "duplicate keys or exceeds its bound"):
                projection.bibliography_entries()


class ManualContextMarkdownHTMLTests(unittest.TestCase):
    """Real CommonMark/HTML boundary; no parser, HTML guard or exporter mock."""

    URL = "https://example.org/àrea/online?onload=one&onfocus=two&x=1"
    LINK = "[Consulta](<https://example.org/online?x=1&y=2>)"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture(self.root)
        self.config = yaml.safe_load((self.root / "_config.yml").read_text())
        self.manual = context._manual_builder(FACTORY)

    @contextmanager
    def projection(self):
        with context.Reader(self.root, max_bytes=context.MAX_FILE, max_total_bytes=context.MAX_TOTAL) as reader, tempfile.TemporaryDirectory() as temporary:
            yield context.Projection(context.Snapshot(reader, Path(temporary)), self.manual, self.config, "ca", FACTORY)

    def projected(self, body):
        with self.projection() as projection:
            text = projection.text(body, "_chapters/ca/first.md")
            return text, list(projection.figures.values()), dict(projection.files)

    def test_markdown_destinations_autolinks_and_safe_HTML_keep_exact_bytes(self):
        body = (self.LINK + '\n\n[Àrea](<' + self.URL + '>)\n\n<' + self.URL + '>\n\n'
                'Text URL: https://example.org/online?once=1&onload=2&x=3\n\n'
                '[Referència][ref]\n\n[ref]: <' + self.URL + '>\n\n'
                'Text <a href="' + self.URL + '">enllaç HTML real</a>.\n\n'
                '<div data-url="' + self.URL + '">Text & més text.</div>\n')
        for ending in ("LF", "CRLF"):
            with self.subTest(ending=ending):
                original = body if ending == "LF" else body.replace("\n", "\r\n")
                text, figures, files = self.projected(original)
                self.assertEqual(text.encode("utf-8"), original.encode("utf-8"))
                self.assertEqual(figures, [])
                self.assertEqual(files, {})

    def test_active_HTML_tags_remain_refused_beside_valid_links_inline_and_block(self):
        tags = ("script", "iframe", "object", "embed", "svg", "source", "video", "audio", "link", "style")
        for tag in tags:
            for kind in ("inline", "block"):
                with self.subTest(tag=tag, kind=kind):
                    html = "<" + tag + ">content</" + tag + ">"
                    body = self.LINK + " " + html + "\n" if kind == "inline" else self.LINK + "\n\n" + html + "\n"
                    with self.assertRaisesRegex(ValueError, "Unsupported active/external HTML component"):
                        self.projected(body)

    def test_HTML_attribute_guards_remain_refused_beside_valid_links(self):
        attributes = ('onclick="run()"', 'OnLoad="run()"', 'online="still-an-on-prefix"',
                      'srcset="assets/img/map.png 1x"', 'poster="assets/img/map.png"',
                      'style="background: url(https://example.org/image.png)"',
                      'style="background: URL(https://example.org/image.png)"')
        for attribute in attributes:
            for kind in ("inline", "block"):
                with self.subTest(attribute=attribute, kind=kind):
                    html = "<span " + attribute + ">text</span>"
                    body = self.LINK + " " + html + "\n" if kind == "inline" else self.LINK + "\n\n<div>\n" + html + "\n</div>\n"
                    with self.assertRaisesRegex(ValueError, "Unsupported active/external HTML component"):
                        self.projected(body)

    def test_incomplete_real_HTML_blocks_fail_closed_even_beside_a_valid_link(self):
        incomplete = ('<script', '<div>\n<img src="assets/img/map.png"\n',
                      '<div>\n<!-- unfinished', '<div>\n<span onclick="run()"')
        for html in incomplete:
            with self.subTest(html=html):
                with self.assertRaisesRegex(ValueError, "Malformed HTML component"):
                    self.projected(self.LINK + "\n\n" + html)

    def test_local_HTML_images_preserve_metadata_closure_and_real_fixture_receipt(self):
        inline = '<img src="assets/img/map.png" alt="Alt &amp; `a&quot;b`" title="Caption `a&amp;lt;b`" data-caption-source="Credit `c&amp;d`">'
        block = ('<div>\n<img\n src="assets/img/map.png"\n alt="Alt &amp; `a&quot;b`"\n'
                 ' title="Caption `a&amp;lt;b`"\n data-caption-source="Credit `c&amp;d`"\n>\n</div>')
        figure_ids = []
        for kind, html in (("inline", "Text " + inline), ("block", block)):
            with self.subTest(kind=kind):
                body = self.LINK + "\n\n" + html + "\n\n<" + self.URL + ">\n"
                write(self.root, "_chapters/ca/first.md", "---\ntitle: First\nref: first\nlang: ca\n---\n" + body)
                result = context.export(self.root, FACTORY, "image-" + kind, language="ca")
                manifest, files = unpack(result, self.root)
                text = "".join(files[part["path"]].decode("utf-8") for part in manifest["chapters"][0]["sections"])
                figure, = manifest["figures"]
                figure_ids.append(figure["id"])
                self.assertEqual((figure["alt"], figure["caption"], figure["credits"]),
                                 ('Alt & `a"b`', 'Caption `a&lt;b`', 'Credit `c&d`'))
                self.assertEqual(figure["source"], {"path": "assets/img/map.png", "sha256": context.digest((self.root / "assets/img/map.png").read_bytes())})
                self.assertEqual(figure["resolution"], {"kind": "static", "edited": False})
                self.assertEqual(files[figure["path"]], (self.root / "assets/img/map.png").read_bytes())
                self.assertIn(self.LINK, text)
                self.assertIn("<" + self.URL + ">", text)
                self.assertIn('<img src="/figures/', text)
                self.assertNotIn("UNALTRAWEBEXPORTPROTECTED", text)
                receipt_bytes = (self.root / result["receipt"]).read_bytes()
                self.assertEqual(context.digest(receipt_bytes), result["receipt_sha256"])
                self.assertEqual(json.loads(receipt_bytes)["files"], manifest["files"])
                self.assertFalse(result["publishes"])
        self.assertEqual(figure_ids[0], figure_ids[1])

    def test_HTML_image_unique_src_and_path_confinement_still_refuse(self):
        images = ('<img alt="Missing src">',
                  '<img src="assets/img/map.png" src="assets/img/map.png">',
                  '<img src="practiques/private.png">', '<img src="../outside.png">',
                  '<img src="https://example.org/online?x=1&y=2">', '<img src="assets/img/absent.png">')
        for image in images:
            with self.subTest(image=image):
                with self.assertRaises((ValueError, RuntimeError)):
                    self.projected(self.LINK + "\n\n" + image + "\n")
        (self.root / "assets/img/link.png").symlink_to(self.root / "assets/img/map.png")
        with self.assertRaises((ValueError, RuntimeError)):
            self.projected(self.LINK + '\n\n<img src="assets/img/link.png">\n')

    def test_inline_fenced_indented_and_unclosed_HTML_examples_remain_literal(self):
        image = '<img src="assets/img/map.png" alt="Literal">'
        body = ('`' + image + '`\n\n```html\n<script onclick="run()">literal</script>\n'
                + self.LINK + '\n```\n\n    <iframe src="https://example.org/"></iframe>\n'
                '    {% cite notAReference %}\n\n```html\n' + image + '\n'
                '<style>literal</style>\n' + self.LINK + '\n')
        text, figures, files = self.projected(body)
        self.assertEqual(text, body)
        self.assertEqual(figures, [])
        self.assertEqual(files, {})

    def test_real_image_does_not_replace_identical_inline_or_fenced_literals(self):
        image = '<img src="assets/img/map.png" alt="Alt" title="Caption">'
        body = self.LINK + "\n\n`" + image + "`\n\n" + image + "\n\n```html\n" + image + "\n```\n"
        text, figures, files = self.projected(body)
        self.assertEqual(text.count(image), 2)
        self.assertIn("`" + image + "`", text)
        self.assertIn("```html\n" + image + "\n```", text)
        self.assertIn(self.LINK, text)
        self.assertEqual(text.count('<img src="/figures/'), 1)
        self.assertEqual(len(figures), 1)
        self.assertEqual(len(files), 1)


    SPAN_ENDINGS = (("lf", ("\n",)), ("crlf", ("\r\n",)), ("cr", ("\r",)),
                    ("mixed", ("\r\n", "\n", "\r")))

    def span_endings(self, text, endings):
        parts = text.split("\n")
        rendered = "".join(part + (endings[index % len(endings)] if index < len(parts) - 1 else "")
                           for index, part in enumerate(parts))
        self.assert_span_lines(text, rendered)
        if len(endings) == 1:
            self.assertEqual(rendered, text.replace("\n", endings[0]))
        return rendered

    def assert_span_lines(self, template, actual):
        # Test oracle only: return/use the original generated bytes, never this
        # comparison view as input or as rewritten exporter output.
        self.assertNotIn("\r", template)
        logical = actual.replace("\r\n", "\n").replace("\r", "\n")
        self.assertEqual(logical, template)
        physical_breaks = actual.count("\r") + actual.count("\n") - actual.count("\r\n")
        self.assertEqual(physical_breaks, template.count("\n"))
        self.assertEqual([index for index, line in enumerate(logical.split("\n")) if not line],
                         [index for index, line in enumerate(template.split("\n")) if not line])

    def span_canonical_image(self, figure):
        return ('<img src="/' + figure["path"] + '" alt="' + html.escape(figure["alt"], quote=True)
                + '" title="' + html.escape(figure["caption"], quote=True) + '">')

    def span_include(self, body):
        raw = body.encode("utf-8")
        write(self.root, "_includes/spans.html", raw)
        result = self.projected("{% include spans.html %}")
        self.assertEqual((self.root / "_includes/spans.html").read_bytes(), raw)
        return result

    def test_include_multiline_image_endings_export_closure_and_receipt(self):
        template = ('<div>\n<img\n src="assets/img/map.png"\n'
                    ' alt="Àrea &amp; mapa"\n title="Peu de prova"\n>\n</div>\n')
        figure_ids = []
        for name, endings in self.SPAN_ENDINGS:
            with self.subTest(ending=name):
                source = self.span_endings(template, endings)
                raw = source.encode("utf-8")
                if name == "crlf":
                    self.assertEqual(context.digest(raw), "7e4d65ad9a124512e636fae6eb749a1df4d5ae5cecf7bcb2ee04c651b822e0ee")
                write(self.root, "_includes/multiline.html", raw)
                write(self.root, "_chapters/ca/first.md", "---\ntitle: First\nref: first\nlang: ca\n---\n{% include multiline.html %}\n")
                result = context.export(self.root, FACTORY, "spans-" + name, language="ca")
                manifest, files = unpack(result, self.root)
                text = "".join(files[part["path"]].decode("utf-8") for part in manifest["chapters"][0]["sections"])
                figure, = manifest["figures"]
                figure_ids.append(figure["id"])
                first, last = source.index("<img"), source.index(">", source.index("<img")) + 1
                self.assertEqual(text.encode("utf-8"), (source[:first] + self.span_canonical_image(figure) + source[last:] + "\n").encode("utf-8"))
                self.assertEqual((figure["alt"], figure["caption"], figure["credits"]), ("Àrea & mapa", "Peu de prova", ""))
                self.assertEqual((self.root / "_includes/multiline.html").read_bytes(), raw)
                self.assertEqual(files[figure["path"]], (self.root / "assets/img/map.png").read_bytes())
                self.assertEqual(set(files), set(manifest["files"]))
                for path, data in files.items():
                    self.assertEqual(manifest["files"][path], {"sha256": context.digest(data), "size_bytes": len(data)})
                receipt_raw = (self.root / result["receipt"]).read_bytes()
                receipt = json.loads(receipt_raw)
                self.assertEqual(context.digest(receipt_raw), result["receipt_sha256"])
                self.assertEqual(receipt["files"], manifest["files"])
                self.assertEqual(receipt["inputs"]["_includes/multiline.html"], context.digest(raw))
                self.assertFalse(result["publishes"])
        self.assertEqual(len(set(figure_ids)), 1)

    def test_repeated_tags_project_only_original_HTML_spans_not_literal_copies(self):
        short = '<img src="assets/img/map.png" alt="Alt" title="Peu">'
        multiline = '<img\n src="assets/img/map.png"\n alt="Alt"\n title="Peu"\n>'
        other = '<img src="assets/img/map.png" alt="Other" title="Other" />'
        chunks = [
            ("`" + multiline + "`\r\n\r\n", None),
            ("\\" + short + " beside ", None), (short, "Alt"), ("\n\n<div>\r\n", None),
            (multiline, "Alt"), ("\r\n", None), (multiline.replace("\n", "\r\n"), "Alt"),
            ("\r\n", None), (other, "Other"), ("\r\n</div>\n\n", None),
            ("```html\n" + short + "\n" + multiline + "\n```\n\n", None),
            ("    " + short + "\r\n\r\n", None),
            ("```html\r\n" + short + "\r\n" + multiline + "\r\n", None),
        ]
        body, spans = "", []
        for chunk, alt in chunks:
            if alt:
                spans.append((len(body), len(body) + len(chunk), alt))
            body += chunk
        with self.projection() as projection:
            text = projection.html_images(body)
            figures = list(projection.figures.values())
            self.assertEqual([figure["alt"] for figure in figures], ["Alt", "Other"])
            by_alt = {figure["alt"]: figure for figure in figures}
            expected = body
            for first, last, alt in reversed(spans):
                expected = expected[:first] + self.span_canonical_image(by_alt[alt]) + expected[last:]
            self.assertEqual(text.encode("utf-8"), expected.encode("utf-8"))
            self.assertEqual(len(projection.files), 2)
            self.assertEqual(text.count('<img src="/figures/'), 4)

    def test_include_code_and_markdown_bytes_survive_each_admitted_ending(self):
        image = '<img\n src="assets/img/map.png"\n alt="Àrea &amp; `code`"\n title="Peu `a&amp;lt;b`"\n>'
        short = '<img src="assets/img/map.png" alt="Literal">'
        prefix = ("Àrea exacta. " + self.LINK + "\n\n<" + self.URL + ">\n\n`" + short
                  + "` i `{% cite missing %}`.\n\n```html\n" + image + "\n```\n\n")
        suffix = ("\n\n    " + short + "\n    {% include absent.md %}\n\n```html\n" + image
                  + "\n<script onclick=\"run()\">literal</script>\n{% cite absent %}\n")
        for name, endings in self.SPAN_ENDINGS:
            with self.subTest(ending=name):
                before, tag, after = (self.span_endings(value, endings) for value in (prefix + "<div>\n", image, "\n</div>" + suffix))
                self.assert_span_lines(prefix + "<div>\n" + image + "\n</div>" + suffix, before + tag + after)
                text, figures, files = self.span_include(before + tag + after)
                figure, = figures
                expected = before + self.span_canonical_image(figure) + after
                self.assertEqual(text.encode("utf-8"), expected.encode("utf-8"))
                self.assertEqual((figure["alt"], figure["caption"]), ("Àrea & `code`", "Peu `a&lt;b`"))
                self.assertEqual(len(files), 1)

    def test_inline_HTML_spans_in_headings_quotes_lists_and_reference_labels(self):
        image = '<img src="assets/img/map.png" alt="Alt" title="Peu">'
        pieces = ["# Títol ", " final ###\r\n\r\n> Citació ", "\r\n\r\n- Element ",
                  "\r\n\r\n[", " label][ref]\n\n[ref]: <" + self.URL + ">\r\n\r\n" + self.LINK + "\n"]
        body = image.join(pieces)
        text, figures, files = self.projected(body)
        figure, = figures
        self.assertEqual(text.encode("utf-8"), self.span_canonical_image(figure).join(pieces).encode("utf-8"))
        self.assertEqual(len(files), 1)

    def test_active_mixed_and_incomplete_HTML_in_byte_includes_still_refuse(self):
        cases = [
            ('<div>\n<iframe src="https://example.org/"></iframe>\n</div>', "Unsupported active"),
            ('<div>\n<span\n onclick="run()">text</span>\n</div>', "Unsupported active"),
            ('<div>\n<img\n src="assets/img/map.png"\n srcset="assets/img/map.png 1x">\n</div>', "Unsupported active"),
            ('<div>\n<img\n src="assets/img/map.png"\n poster="assets/img/map.png">\n</div>', "Unsupported active"),
            ('<div>\n<span\n style="background:URL(https://example.org/image)">text</span>\n</div>', "Unsupported active"),
            ('<div>\n<img\n src="assets/img/map.png"\n src="assets/img/map.png">\n</div>', "exactly one literal src"),
            ('<div>\n<img\n src="assets/img/map.png"\n', "Malformed HTML"),
            ('<div>\n<span\n onload="run()"', "Malformed HTML"),
        ]
        for name, endings in self.SPAN_ENDINGS:
            for body, error in cases:
                with self.subTest(ending=name, html=body):
                    source = self.span_endings(self.LINK + "\n\n" + body, endings)
                    with self.assertRaisesRegex(ValueError, error):
                        self.span_include(source)

    def test_multiline_attribute_metadata_uses_original_endings_and_decodes_once(self):
        template = ('<div>\n<img\n src="assets/img/map.png"\n alt="Àrea &amp;\nsegon &amp;lt;"\n'
                    ' title="Peu `a&amp;lt;b`"\n data-caption-source="Crèdit &amp; `c&amp;d`"\n>\n</div>\n')
        for name, endings in self.SPAN_ENDINGS:
            with self.subTest(ending=name):
                source = self.span_endings(template, endings)
                text, figures, files = self.span_include(source)
                figure, = figures
                begin = source.index('alt="') + len('alt="')
                alt = html.unescape(source[begin:source.index('"', begin)])
                self.assertEqual((figure["alt"], figure["caption"], figure["credits"]),
                                 (alt, "Peu `a&lt;b`", "Crèdit & `c&d`"))
                key = context.digest(context.canonical(["assets/img/map.png", alt, "Peu `a&lt;b`", "Crèdit & `c&d`"]))
                self.assertEqual((figure["id"], figure["path"]), ("figure-" + key, "figures/" + key + ".png"))
                self.assertEqual(list(files), [figure["path"]])
                first, last = source.index("<img"), source.index(">", source.index("<img")) + 1
                self.assertEqual(text.encode("utf-8"), (source[:first] + self.span_canonical_image(figure) + source[last:]).encode("utf-8"))


    def test_bare_multiline_image_fixture_is_text_and_preserves_exact_bytes(self):
        image = '<img\n src="assets/img/map.png"\n alt="Àrea &amp; `code`"\n title="Peu `a&amp;lt;b`"\n>'
        short = '<img src="assets/img/map.png" alt="Literal">'
        prefix = ("Àrea exacta. " + self.LINK + "\n\n<" + self.URL + ">\n\n`" + short
                  + "` i `{% cite missing %}`.\n\n```html\n" + image + "\n```\n\n")
        suffix = ("\n\n    " + short + "\n    {% include absent.md %}\n\n```html\n" + image
                  + "\n<script onclick=\"run()\">literal</script>\n{% cite absent %}\n")
        for name, endings in self.SPAN_ENDINGS:
            with self.subTest(ending=name):
                before, tag, after = (self.span_endings(value, endings) for value in (prefix, image, suffix))
                body = before + tag + after
                self.assert_span_lines(prefix + image + suffix, body)
                if name == "lf":
                    self.assertEqual(context.digest(body.encode("utf-8")), "9ceb4e4becdacced7fb4804c71b1297764184bac747848752b74082a79d2774a")
                tokens = context.MarkdownIt("commonmark").parse(body)
                self.assertTrue(any(token.type == "blockquote_open" for token in tokens))
                self.assertFalse(any(token.type == "html_block" or
                                     any(child.type == "html_inline" for child in token.children or [])
                                     for token in tokens))
                text, figures, files = self.span_include(body)
                self.assertEqual(text.encode("utf-8"), body.encode("utf-8"))
                self.assertEqual(figures, [])
                self.assertEqual(files, {})


    def test_generated_endings_preserve_complete_text_and_fragment_join_lines(self):
        template = ('Àrea\n\n<div>\n<img\n src="assets/img/map.png" alt="Mapa"\n>\n</div>\n\n'
                    '    {% include absent.md %}\n\n```html\nLiteral\n```\n')
        image_start = template.index("<img")
        cuts = sorted({0, len(template), image_start, template.index(">", image_start) + 1,
                       template.index("</div>"), *[index + 1 for index, char in enumerate(template) if char == "\n"]})
        for name, endings in self.SPAN_ENDINGS:
            for first in cuts:
                for last in cuts:
                    if first > last:
                        continue
                    with self.subTest(ending=name, first=first, last=last):
                        parts = (template[:first], template[first:last], template[last:])
                        complete = "".join(self.span_endings(part, endings) for part in parts)
                        self.assert_span_lines(template, complete)
                        if name == "mixed":
                            self.assertIn("\r\n", complete)
                            bare_breaks = complete.replace("\r\n", "")
                            self.assertIn("\r", bare_breaks)
                            self.assertIn("\n", bare_breaks)
                        else:
                            self.assertEqual(complete, template.replace("\n", endings[0]))

    def test_historical_bad_mixed_bytes_lose_separators_and_expose_include(self):
        # Exact WEB27 negative bytes, not regenerated with the repaired table.
        raw = bytes.fromhex((
            "c380726561206578616374612e205b436f6e73756c74615d283c68747470733a2f2f6578616d706c"
            "652e6f72672f6f6e6c696e653f783d3126793d323e290d0a0d3c68747470733a2f2f6578616d706c"
            "652e6f72672fc3a07265612f6f6e6c696e653f6f6e6c6f61643d6f6e65266f6e666f6375733d7477"
            "6f26783d313e0a0d0a603c696d67207372633d226173736574732f696d672f6d61702e706e672220"
            "616c743d224c69746572616c223e60206920607b252063697465206d697373696e6720257d602e0d"
            "0a60606068746d6c0d0a3c696d670d207372633d226173736574732f696d672f6d61702e706e6722"
            "0a20616c743d22c3807265612026616d703b2060636f646560220d0a207469746c653d2250657520"
            "606126616d703b6c743b6260220d3e0a6060600d0a0d3c6469763e0a3c696d670d0a207372633d22"
            "6173736574732f696d672f6d61702e706e67220d20616c743d22c3807265612026616d703b206063"
            "6f646560220a207469746c653d2250657520606126616d703b6c743b6260220d0a3e0d0a3c2f6469"
            "763e0d0a202020203c696d67207372633d226173736574732f696d672f6d61702e706e672220616c"
            "743d224c69746572616c223e0d0a202020207b2520696e636c75646520616273656e742e6d642025"
            "7d0d0a60606068746d6c0d0a3c696d670d207372633d226173736574732f696d672f6d61702e706e"
            "67220a20616c743d22c3807265612026616d703b2060636f646560220d0a207469746c653d225065"
            "7520606126616d703b6c743b6260220d3e0a3c736372697074206f6e636c69636b3d2272756e2829"
            "223e6c69746572616c3c2f7363726970743e0d0a7b25206369746520616273656e7420257d0d"
        ))
        self.assertEqual(context.digest(raw), "32fb4168a3cd4eede6f91903cf3ccc4c1cd2f2285d094e0bdd72737148d88b84")
        bad = raw.decode("utf-8")
        logical = bad.replace("\r\n", "\n").replace("\r", "\n")
        self.assertEqual(logical.count("\n"), 30)
        self.assertNotEqual(logical.count("\n"), 33)
        self.assertIn('</div>\n    <img src="assets/img/map.png"', logical)
        self.assertNotIn('</div>\n\n    <img src="assets/img/map.png"', logical)
        absent = "{% include absent.md %}"
        tokens = context.MarkdownIt("commonmark").parse(bad)
        self.assertEqual(sum(token.type == "html_block" and absent in token.content for token in tokens), 1)
        self.assertFalse(any(token.type in {"code_block", "fence"} and absent in token.content for token in tokens))
        examples = []
        def protect(match):
            examples.append(match[0])
            return f"WEB28CODE{len(examples)-1}TOKEN"
        protected = context.protect_code_blocks(bad, protect)
        protected = self.manual.MARKDOWN_INLINE_CODE_RE.sub(protect, protected)
        self.assertIn(absent, protected)
        self.assertFalse(any(absent in example for example in examples))
        self.assertFalse((self.root / "_includes/absent.md").exists())


if __name__ == "__main__":
    unittest.main()
