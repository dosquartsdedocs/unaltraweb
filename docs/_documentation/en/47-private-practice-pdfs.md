---
title: Private Practice PDFs
description: Build landscape practice readings with shared manual typography, course metadata and retained private outputs.
lang: en
ref: private_practice_pdfs
profiles:
- unaltredocs
documentation_profiles:
- core-developers
section: Core Development
weight: 665
permalink: "/private-practice-pdfs/"
nav_title: Practice PDFs
---

The `manual_practice_pdf_build` tool creates a private A4-landscape reading from
one Markdown source. It uses the manual's typography and site metadata, including
the course name, degree, instructors and configured logos. The first page includes
the course codes in parentheses beside the subject and the practice version.
The academic year is omitted. Logos appear only on the first page. This default
layout is unchanged unless an individual reading selects title-only mode.

## Annual practical exams

Write the question paper and its worked solution in separate Markdown files.
For example, the first sitting of a Catalan cartography exam has these sources:

```text
sandbox/assessments/sources/2026-2027/ordinaria/cartografia/r1/ca/statement.md
sandbox/assessments/sources/2026-2027/ordinaria/cartografia/r1/ca/solution.md
```

The path identifies the academic year (two consecutive years), sitting, exam,
revision and language. Start a new year or revision alongside the previous one.
Keep both sources out of Git and Jekyll; retain a private copy of the editable
sources when archiving the course. An ordinary practice reading keeps its
original source path and layout.

Use the same front matter for the two variants, for example:

```yaml
---
title: Cartografia aplicada
lang: ca
exam_session_label: Primera convocatòria
exam_tools: [QGIS, LibreOffice Calc, Inkscape]
---
```

List only the applications used in that exam. `exam_session_label` is optional;
the sitting ID is displayed when it is absent. The path selects the variant:
the first page says **Enunciat** or **Resolució docent**. Both use the practice
template, including the subject, course codes and logos, and print the edition's
year, sitting, tools and revision. The manual's current year never replaces the
exam year. A title-only banner cannot hide this information.

From the Unaltraweb source, with the selected manual PDF image prepared:

```bash
export MCP_CONSUMER_WORKSPACE=/absolute/course
PRACTICE_SOURCE=sandbox/assessments/sources/2026-2027/ordinaria/cartografia/r1/ca/statement.md \
  PRACTICE_VERSION=r1 make manual-practice-pdf-build
```

Repeat with `solution.md` for the worked paper. The MCP operation is
`manual_practice_pdf_build(source=..., version="r1")`. Each build returns
the PDF, its SHA-256 and a separate sealed receipt. In Catalan the outputs are
`ENUNCIAT.pdf` and `RESOLUCIO.pdf`. Use the receipt of the variant you reviewed
to [plan its private archive destination](../practice-artifact-storage/#archive-an-assessment-edition).

## A title without a metadata banner

For a reading whose only opening title should be “Llegiu-me”, select the layout
in that document's front matter:

```yaml
title: Llegiu-me
short_title: Llegiu-me
practice_title_only: true
```

`practice_title_only` is optional and must be a YAML boolean, not a quoted
string or a number. Absent or `false` preserves the default layout. When `true`,
the authored title appears once before the body, without the series, audience,
course, codes, degrees, institution, author, logos or version banner. Running
headers and the version/language footer are omitted; page numbering and a
discreet draft-status footer remain.

This is a per-reading presentation choice, not a global metadata override:
shared course metadata remains unchanged internally. Keep any pedagogically
useful course context in the body rather than inventing a subtitle. The practice
wrapper and front matter participate in the existing input fingerprint; changed
readings retain a separate run without replacing an earlier PDF. This layout
does not require a full-manual build or a new worker image.

An editable Markdown reading may also begin with the same plain H1:

```markdown
# Llegiu-me

## Open the project
```

In title-only mode, one matching opening H1 owns the visible title: the wrapper
does not print a second copy. The body, heading and internal anchors remain
unchanged. Without an H1, the wrapper prints the front-matter title once.
Use H2 or deeper for sections; a different, repeated or non-opening top-level
H1 is refused rather than silently removed. Formatted H1 titles are not
supported in this mode. Headings are unnumbered in title-only mode, so neither
the main title nor its sections acquire a numeric prefix. The default layout
and numbering remain unchanged when the flag is absent or false.

Keep appropriate teaching attribution in the reading body; hiding the banner
does not remove the internal author or course metadata.

## Prepare a reading

Keep editable sources in the manual repository:

```text
practices/accessibility/ca/alumnat/LLEGIU-ME.md
practices/accessibility/ca/docent/LLEGIU-ME.md
```

Use `LEEME.md` for Spanish and `README.md` for English. The language must be
enabled in the site configuration. `alumnat` and `docent` identify separate
readings; the tool does not infer or produce a teacher solution.

`practices/` is the canonical English technical source directory. Existing
`practiques/` paths remain valid, and explicit `unaltraweb.practices.readings`
mappings still select legacy `_practices/` readings. Source directory names do
not translate reading names or change their language/recipient identities.
Keep historical runs, receipts, ZIP contents and remote keys at their exact
original paths; source migration requires a separate reviewed consumer change.

## Team-facing instructions

In **all existing and future** `unaltremanual` practice readings (`LLEGIU-ME`,
`LEEME` and `README`), write steps and checks addressed to learner teams in the
**second-person plural**. This applies to student readings and learner-facing
passages, including assignment text, inside instructor readings. In Catalan,
use “seleccioneu”, “calculeu”, “comproveu” and “el vostre equip”, not “selecciona”,
“calcula”, “comprova” or “el teu equip”. Use language-appropriate plural forms;
where English “you” does not distinguish number, identify the team when needed.

The convention concerns the addressee of an instruction, not every sentence or
every occurrence of a verb. Keep descriptive prose and conceptual explanations
in their explanatory voice. Do not rewrite instructor coordination, attributed
quotations, literal menu labels, commands, code, filenames or links to make them
look plural. For example:

```markdown
La capa representa els municipis i conserva el codi territorial.

1. Seleccioneu la capa i comproveu-ne el CRS.
2. Calculeu l'indicador i justifiqueu la decisió del vostre equip.

La citació original es conserva: «Selecciona la capa».
```

### Existing and new manuals

New manual scaffolds include this convention in `context/writing-profile.md`.
For an existing manual, read its local `AGENTS.md` and writing profile first.
Resolve any conflicting singular instruction with the author in the selected
source and, where needed, a focused update to that local profile. Preserve its
audience, terminology and other editorial decisions; never replace the whole
file with the scaffold. The producer's editorial policy, manual writing guidance
and authoring capabilities expose the convention without requiring a source
directory migration or a scaffold update. Existing installed runtimes receive
new producer guidance only through a separately reviewed package integration.
This is not a mass rollout or permission to rewrite consumer content.

The instruction convention is editorial, not a PDF layout setting or a new
`voice` enum. Do not change the renderer or select a different banner layout to
change the grammatical addressee.

### Review each private source

Run the shared checks with the **actual source file**, not its directory:

```text
prose_check(target="practices/accessibility/ca/alumnat/LLEGIU-ME.md")
editorial_review_prepare(
  target="practices/accessibility/ca/alumnat/LLEGIU-ME.md",
  kind="line"
)
```

Use the existing `practiques/` path or explicit `_practices/` reading mapping
when that is the author-owned source; do not rename it for review. Review
student and instructor sources separately. Untargeted `prose_check`,
`manual_editorial_quality_check` and a site-wide PASS do not cover private
readings. The prepared `line` or `copy` pass includes the effective profile,
local writing guidance and exact source anchors. Check verbs, pronouns and team
referents only in passages addressed to the learner team; inspect surrounding
description and quotations before suggesting a change.

Record only exact anchored findings with the prepared `source_digest` and
revision. Keep earlier decisions and resolve findings explicitly; an empty pass
is valid. After substantive edits, repeat the selected checks and review the PDF
from a new retained run before author approval. Neither mechanical diagnostics
nor a successful `manual_practice_pdf_build` certifies grammatical person,
number or editorial approval. Keep review notes outside the reading body and
preserve earlier sources, receipts, PDFs and ZIPs.

## Reading body example

```markdown
---
title: Compare two routes
lang: en
content_status: draft
---

# Open the project

1. Open the prepared project.
2. Compare the routes between the same origin and destination.

![The two routes on the same map](assets/img/routes.png "Open and closed crossing scenarios")

| Scenario | Crossing |
| --- | --- |
| Open | Available |
| Closed | Unavailable |

Table: Conditions used in each scenario.
```

The initial reading format supports ordinary Pandoc Markdown, links, maths,
fenced code, captioned tables and standalone PNG, JPEG or PDF images. Image paths
are project-relative, with a fallback to the source directory. Absolute paths,
parent traversal, symlinks and remote images are rejected. Render other visual
formats through their owning provider and select a printable output first.
Liquid, manual-only component wrappers and automatic bibliography assembly are
not part of this standalone reading format.

Figures keep their original proportions and fit the usable page automatically.
For a cropped dialog or toolbar, the author can set a maximum composition width:

```markdown
![Copy the map extent](captures/copia-extensio.png "Copy the extent of the main map."){width=45%}
```

Percentages refer to the current text width. Positive `mm`, `cm`, `in`, `pt`,
`bp` and `px` widths are also supported (`px` uses 96 dpi). The requested width
is a maximum, capped to the line width; the available page height can make the
image smaller. Neither limit changes the intrinsic aspect ratio. An absent
`width` keeps the default full-width/available-height fit. A `height` attribute
does not override the caption-aware height limit. Invalid widths fail before
LaTeX instead of becoming raw TeX. Image-analysis tools may describe the crop
and suggest a size, but the author decides the composition width.

Their captions are measured before allocating image height. A complete figure
moves to the next page when it cannot fit; it is not reduced to fill a small
space at the bottom. The figure reserves 8 pt before its caption, discarded at
the start of a page; the separate caption-to-image gap remains 14 pt. Tables are
centred, with repeated headers and captions on
continued pages. Review long tables and dense screenshots at the intended size.

## Keep the material private

Merge these entries into the existing `exclude` list in `_config.yml`:

```yaml
exclude:
  - practices/
  - practiques/
  - _practices/
  - sandbox/
  - dist/
```

Keep the existing exclusions. Add `sandbox/practiques/` and `dist/practiques/`
to `.gitignore` if broader rules do not already cover them. Version the editable
practice sources. Git ignore rules do not exclude files from Jekyll by themselves.
The profile check rejects missing web exclusions when practice sources exist.

## Build with MCP or the CLI

Use a runtime whose tool inventory advertises `manual_practice_pdf_build`.
Existing connections keep their loaded code until the client reconnects to an
updated runtime. Prepare the selected PDF image explicitly before the first run.

```text
manual_practice_pdf_build(
  source="practices/accessibility/en/alumnat/README.md",
  version="2026-10-r1"
)
```

The equivalent factory-backed CLI command is:

```bash
unaltraweb-mcp --project "$PWD" mcp manual-practice-pdf-build \
  --source practices/accessibility/en/alumnat/README.md \
  --version 2026-10-r1
```

Use `--dry-run` for a read-only plan. `--run review-2` selects a named review or
retry while retaining an earlier attempt. The result gives the PDF, first-page
preview, receipt and job paths under `sandbox/practiques/<slug>/`.

For a maintainer testing a core checkout, the corresponding factory target is:

```bash
MCP_CONSUMER_WORKSPACE="$PWD" make -C /path/to/unaltraweb \
  manual-practice-pdf-build \
  PRACTICE_SOURCE=practices/accessibility/en/alumnat/README.md \
  PRACTICE_VERSION=2026-10-r1
```

The worker runs without network access, with a read-only input snapshot and one
writable output directory. A repeated request verifies and reuses an unchanged
sealed job. Changed inputs produce another job; edited or incomplete attempts
are retained. Updating only the MCP package version does not invalidate a reading
whose effective inputs and rendering controls are unchanged.

The command returns `publishes: false`. Review the PDF before distributing it.
Practice versions are independent of the manual's `latest` or stable release
selectors. Compiling a reading does not analyse GIS data, assemble Moodle ZIPs,
upload files or publish material on the website.
