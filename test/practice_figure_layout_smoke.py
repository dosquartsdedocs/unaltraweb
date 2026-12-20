"""Real Pandoc/XeLaTeX geometry checks; private inputs are copied, never edited."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib

from pypdf import PdfReader

from unaltraweb_mcp.docker_mount import docker_bind_mount


ROOT = Path(__file__).resolve().parents[1]
PT = 72 / 72.27  # TeX points to PDF big points.
MM = 72 / 25.4


def command(argv):
    return subprocess.run(argv, check=True, capture_output=True).stdout


def write_png(path, width, height):
    """Opaque synthetic raster; no optional imaging library in the PDF worker."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = (b"\x00" + b"\xdd\xe7\xf0" * width) * height
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def image_rectangles(pdf):
    result = []
    for number, page in enumerate(PdfReader(pdf).pages):
        resources = page["/Resources"].get_object().get("/XObject", {})
        resources = resources.get_object() if hasattr(resources, "get_object") else resources

        def visit(operator, operands, matrix, text_matrix):
            if operator != b"Do":
                return
            obj = resources[operands[0]].get_object()
            if obj.get("/Subtype") != "/Image":
                return
            a, b, c, d, x, y = map(float, matrix)
            assert abs(b) < 0.0001 and abs(c) < 0.0001, matrix
            width, height = abs(a), abs(d)
            top = float(page.mediabox.height) - y - height
            result.append({"page": number, "x": x, "y": top, "width": width, "height": height,
                           "bottom": top + height, "pixels": [int(obj["/Width"]), int(obj["/Height"])]})

        page.extract_text(visitor_operand_before=visit)
    return result


def text_lines(pdf, image):
    xml = command(["docker", "run", "--rm", "--network", "none", "--entrypoint", "pdftotext",
                   "--mount", docker_bind_mount(pdf.parent, "/pdf", readonly=True),
                   image, "-bbox-layout", "/pdf/" + pdf.name, "-"]) if image else command(
                       ["pdftotext", "-bbox-layout", str(pdf), "-"])
    tree = ET.fromstring(xml)
    pages = []
    for page in tree.iter("{http://www.w3.org/1999/xhtml}page"):
        lines = []
        for line in page.iter("{http://www.w3.org/1999/xhtml}line"):
            words = list(line.iter("{http://www.w3.org/1999/xhtml}word"))
            if words:
                lines.append({"text": " ".join(word.text or "" for word in words),
                              "top": min(float(word.attrib["yMin"]) for word in words),
                              "bottom": max(float(word.attrib["yMax"]) for word in words)})
        pages.append(lines)
    return pages


def locate(pages, marker):
    found = [(number, line) for number, lines in enumerate(pages) for line in lines
             if marker in line["text"].split()]
    assert len(found) == 1, (marker, found)
    return found[0]


def measure(pdf, image, marker, previous):
    pages = text_lines(pdf, image)
    first_page, first = locate(pages, "CAPTION" + marker)
    last_page, last = locate(pages, "ENDCAPTION" + marker)
    assert first_page == last_page
    rectangles = image_rectangles(pdf)
    assert len(rectangles) == 1, rectangles
    picture = rectangles[0]
    assert picture["page"] == first_page, (first_page, picture)
    prior = locate(pages, "PREVEND") if previous else None
    gap = first["top"] - prior[1]["bottom"] if prior and prior[0] == first_page else None
    for lines in pages:
        meaningful = [line for line in lines
                      if line["text"] != "ESBORRANY" and not re.fullmatch(r"\d+/\d+", line["text"])]
        assert meaningful, "An otherwise blank page was emitted"
    return {"pages": len(pages), "caption_page": first_page, "caption_top": first["top"],
            "caption_bottom": last["bottom"], "caption_lines": sum(
                first["top"] - .1 <= line["top"] <= last["top"] + .1 for line in pages[first_page]),
            "preceding_page": prior[0] if prior else None, "preceding_clearance_bp": gap,
            "caption_image_clearance_bp": picture["y"] - last["bottom"], "image": picture}


def exercise(project, image, *, factory=ROOT, real_crop=None, observe_only=False, baseline=None):
    from unaltraweb_mcp import practice_pdf

    project = Path(project)
    project.mkdir(parents=True, exist_ok=False)
    command(["git", "init", "--quiet", str(project)])
    (project / ".gitignore").write_text("sandbox/\ndist/\n")
    (project / "_config.yml").write_text(json.dumps({
        "title": "Synthetic geometry course", "lang": "ca", "languages": ["ca"],
        "exclude": ["practices/", "practiques/", "sandbox/", "dist/"],
        "unaltraweb": {"site_profile": "unaltremanual", "manual": {
            "metadata": {"subject": "Synthetic geometry", "series": "Test"},
            "pdf": {"mark_drafts": True}}}}))
    crop_bytes = Path(real_crop).read_bytes() if real_crop else None
    assets = project / "fixtures"
    assets.mkdir()
    if crop_bytes:
        (assets / "crop.png").write_bytes(crop_bytes)
    else:
        write_png(assets / "crop.png", 393, 122)
    for name, size in (("wide.png", (2400, 1500)), ("tall.png", (1600, 2400))):
        write_png(assets / name, *size)
    cases = [
        ("crop-default", "crop.png", "", False, "ordinary"),
        ("crop-45", "crop.png", "{width=45%}", False, "ordinary"),
        ("crop-physical", "crop.png", "{width=60mm}", False, "ordinary"),
        ("crop-capped", "crop.png", "{width=180%}", False, "ordinary"),
        ("multiline", "crop.png", "{width=45%}", True, "ordinary"),
        ("large-default", "wide.png", "", False, "ordinary"),
        ("large-45", "tall.png", "{width=45% height=500mm}", False, "ordinary"),
        ("page-break", "wide.png", "", False, "filled"),
        ("page-start", "wide.png", "", False, "opening"),
    ]
    measured = {}
    for index, (name, asset, attributes, multiline, position) in enumerate(cases):
        marker = chr(65 + index)
        source = f"practices/{name}/ca/alumnat/LLEGIU-ME.md"
        path = project / source
        path.parent.mkdir(parents=True)
        shutil.copyfile(assets / asset, path.parent / "image.png")
        caption = "CAPTION" + marker + " "
        caption += ("A measured caption with several words to exercise its real wrapped height. " * 16
                    if multiline else "A measured caption. ")
        caption += "ENDCAPTION" + marker
        body = ""
        if position == "filled":
            body += ("A preceding explanation establishes the decision before the figure. " * 60 + "\n\n")
        if position != "opening":
            body += "PREVEND previous paragraph with descenders gypq.\n\n"
        body += f'![Image description](image.png "{caption}"){attributes}\n'
        path.write_text("---\ntitle: Geometry fixture\nlang: ca\ncontent_status: draft\n"
                        "practice_title_only: true\n---\n\n" + body)
        original = path.read_bytes()
        built = practice_pdf.build(project, factory, source, "layout-v1", image=image, run="geometry")
        assert path.read_bytes() == original and built["publishes"] is False
        pdf = project / built["pdf"]
        row = measure(pdf, image, marker, position != "opening")
        row.update(pdf=str(pdf), receipt=str(project / built["receipt"]),
                   pdf_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
        measured[name] = row
        if not observe_only:
            page = PdfReader(pdf).pages[row["caption_page"]]
            usable_width = float(page.mediabox.width) - 40 * MM
            picture = row["image"]
            maximum = .45 * usable_width if "45%" in attributes else 60 * MM if "60mm" in attributes else usable_width
            assert picture["width"] <= maximum + .1, (name, maximum, picture)
            ratio = picture["pixels"][0] / picture["pixels"][1]
            assert abs(picture["width"] / picture["height"] / ratio - 1) < .001, (name, picture)
            assert picture["bottom"] <= float(page.mediabox.height) - 20 * MM + .1, (name, picture)
            if name in {"crop-default", "crop-45", "crop-physical", "crop-capped", "multiline"}:
                assert row["preceding_clearance_bp"] is not None and row["preceding_clearance_bp"] > 5.5, (name, row)
            if position in {"opening", "filled"}:
                assert row["caption_page"] > 0 and row["caption_top"] < 20 * MM + 5, (name, row)
            if multiline:
                assert row["caption_lines"] >= 3, row
    if not observe_only:
        assert measured["large-45"]["image"]["width"] < measured["crop-45"]["image"]["width"] - 1
        assert abs(measured["crop-capped"]["image"]["width"] - measured["crop-default"]["image"]["width"]) < .1
        assert abs(measured["crop-physical"]["image"]["width"] - 60 * MM) < .1
        for value in ("0%", "-5%", "45evil", "nan%", "45%;write18"):
            slug = "invalid-" + str(len(list(project.glob("practices/invalid-*"))))
            source = f"practices/{slug}/ca/alumnat/LLEGIU-ME.md"
            path = project / source
            path.parent.mkdir(parents=True)
            shutil.copyfile(assets / "crop.png", path.parent / "image.png")
            path.write_text('---\ntitle: Invalid dimension\nlang: ca\n---\n\n'
                            f'![Image](image.png "Caption"){{width="{value}"}}\n')
            try:
                practice_pdf.build(project, factory, source, "layout-v1", image=image, run="invalid")
            except (ValueError, RuntimeError):
                assert not list((project / "sandbox/practiques" / slug).rglob("receipt.json"))
            else:
                raise AssertionError("Invalid width was accepted: " + value)
        # An internal attribute cannot inject a TeX dimension without a public width.
        source = "practices/internal-attribute/ca/alumnat/LLEGIU-ME.md"
        path = project / source
        path.parent.mkdir(parents=True)
        shutil.copyfile(assets / "crop.png", path.parent / "image.png")
        path.write_text('---\ntitle: Internal attribute\nlang: ca\n---\n\n'
                        '![Image](image.png "Caption"){data-practice-max-width="UNTRUSTED"}\n')
        built = practice_pdf.build(project, factory, source, "layout-v1", image=image, run="internal")
        tex = (project / built["job"] / "outputs/practice.tex").read_text()
        assert "UNTRUSTED" not in tex
    comparisons = {}
    if baseline:
        for name, row in measured.items():
            old = baseline["cases"][name]
            comparisons[name] = {
                "before_clearance_bp": old["preceding_clearance_bp"],
                "after_clearance_bp": row["preceding_clearance_bp"],
                "caption_image_gap_delta_bp": row["caption_image_clearance_bp"] - old["caption_image_clearance_bp"],
            }
            assert abs(comparisons[name]["caption_image_gap_delta_bp"]) < .1, (name, comparisons[name])
            if name in {"crop-default", "large-default", "page-break", "page-start"}:
                for dimension in ("width", "height"):
                    assert abs(row["image"][dimension] - old["image"][dimension]) < .1
            if name in {"crop-default", "crop-45", "crop-physical", "crop-capped", "multiline"}:
                delta = row["preceding_clearance_bp"] - old["preceding_clearance_bp"]
                assert abs(delta - 8 * PT) < .15, (name, delta)
            if name in {"page-break", "page-start"}:
                assert abs(row["caption_top"] - old["caption_top"]) < .1, (name, old, row)
    if real_crop:
        assert Path(real_crop).read_bytes() == crop_bytes
    report = {"mode": "baseline-observation" if observe_only else "native-regression",
              "factory": str(factory), "image": image, "cases": measured, "comparisons": comparisons,
              "real_crop_sha256": hashlib.sha256(crop_bytes).hexdigest() if crop_bytes else None,
              "source_inputs_unchanged": True, "publishes": False}
    (project / "geometry-report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="New retained synthetic project, never a consumer")
    parser.add_argument("--image", required=True, help="Explicitly prepared immutable PDF toolchain")
    parser.add_argument("--factory", type=Path, default=ROOT)
    parser.add_argument("--real-crop", type=Path)
    parser.add_argument("--observe-only", action="store_true", help="Retain an uncorrected baseline, not a PASS")
    parser.add_argument("--baseline-report", type=Path)
    args = parser.parse_args()
    baseline = json.loads(args.baseline_report.read_text()) if args.baseline_report else None
    result = exercise(args.project, args.image, factory=args.factory, real_crop=args.real_crop,
                      observe_only=args.observe_only, baseline=baseline)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
