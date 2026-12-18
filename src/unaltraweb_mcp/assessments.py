"""Private assessment editions shared by PDF preparation and product selection."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re

ROOT = PurePosixPath("sandbox/assessments")
SOURCES = ROOT / "sources"
EXPORTS = ROOT / "exports"
RENDERS = ROOT / "renders"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}")
PDF_NAMES = {
    "ca": {"statement": "ENUNCIAT", "solution": "RESOLUCIO"},
    "es": {"statement": "ENUNCIADO", "solution": "SOLUCION"},
    "en": {"statement": "EXAM", "solution": "SOLUTION"},
}
LABELS = {
    "ca": ("Examen pràctic · Enunciat", "Examen pràctic · Resolució docent", "Curs", "Convocatòria", "Eines"),
    "es": ("Examen práctico · Enunciado", "Examen práctico · Resolución docente", "Curso", "Convocatoria", "Herramientas"),
    "en": ("Practical exam · Question paper", "Practical exam · Instructor solution", "Academic year", "Sitting", "Tools"),
}


@dataclass(frozen=True)
class Edition:
    academic_year: str
    session: str
    slug: str
    version: str
    language: str

    @classmethod
    def parse(cls, parts):
        if len(parts) != 5:
            raise ValueError("An assessment edition needs <YYYY-YYYY>/<sitting>/<exam-id>/<version>/<language>")
        year, session, slug, version, language = parts
        if (not re.fullmatch(r"[0-9]{4}-[0-9]{4}", year) or int(year[5:]) != int(year[:4]) + 1
                or not SLUG.fullmatch(session) or not SLUG.fullmatch(slug)
                or not VERSION.fullmatch(version) or language not in PDF_NAMES):
            raise ValueError("Invalid assessment year, sitting, exam ID, version or language")
        return cls(*parts)

    @property
    def path(self):
        return PurePosixPath(self.academic_year, self.session, self.slug, self.version, self.language)


def exam_source(source):
    path = PurePosixPath(source)
    if not path.is_relative_to(SOURCES):
        return None
    edition = Edition.parse(path.parent.relative_to(SOURCES).parts)
    if path.name not in {"statement.md", "solution.md"}:
        raise ValueError("Select statement.md or solution.md in the annual exam edition")
    return edition, path.stem


def exam_metadata(edition, variant, front):
    tools = front.get("exam_tools")
    if (not isinstance(tools, list) or not 1 <= len(tools) <= 12
            or not all(isinstance(tool, str) and 1 <= len(tool) <= 64 and tool == tool.strip()
                       and tool.isprintable() for tool in tools) or len(set(tools)) != len(tools)):
        raise ValueError("exam_tools must list the distinct application names used in this exam")
    session = front.get("exam_session_label", edition.session)
    if not isinstance(session, str) or not 1 <= len(session) <= 96 or not session.isprintable() or session != session.strip():
        raise ValueError("exam_session_label must be a short, single-line sitting name")
    if front.get("practice_title_only"):
        raise ValueError("Annual exam PDFs require the edition and variant to be visible")
    statement, solution, year_label, session_label, tools_label = LABELS[edition.language]
    return {
        "audience-label": solution if variant == "solution" else statement,
        "exam-edition-line": f"{year_label}: {edition.academic_year} · {session_label}: {session}",
        "exam-tools-line": f"{tools_label}: {', '.join(tools)}",
    }


def export_selection(path):
    if not path.is_relative_to(EXPORTS):
        raise ValueError(f"Select the original Itemarium export under {EXPORTS}/")
    parts = path.relative_to(EXPORTS).parts
    if len(parts) != 7:
        raise ValueError("Use <edition>/moodle/<name>.xml or <edition>/tests/<name>.pdf")
    edition = Edition.parse(parts[:5])
    kind, name = parts[-2:]
    formats = {"moodle": (".xml", "application/xml"), "tests": (".pdf", "application/pdf")}
    if kind not in formats or path.suffix.lower() != formats[kind][0]:
        raise ValueError("Select a Moodle XML bank or a PDF test in its respective edition folder")
    return edition, kind, (PurePosixPath(kind) / edition.path / name).as_posix(), formats[kind][1]
