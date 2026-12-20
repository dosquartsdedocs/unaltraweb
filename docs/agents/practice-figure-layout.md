# Practice figure layout — issue 166

The shared practice wrapper owns composition. A capture/image-analysis provider
may describe a crop and recommend a size; the author chooses the maximum width
in the Markdown source:

```markdown
![Copy the map extent](captures/copia-extensio.png "Copy the extent of the main map."){width=45%}
```

## Clearance and page boundaries

`\PracticeFigure` measures the caption once and retains the separate 14 pt
caption-to-image gap. It reserves 8 pt before the caption when there is preceding
page content. That preceding glue is not starred: a new page discards it,
including a page break taken by `\Needspace`. A full-height figure still fits
on its own page, without adding blank pages or shrinking into a page tail.

Visible glyph bounding boxes do not coincide with TeX box boundaries. Regression
measurements compare both native versions, the preceding paragraph's final
line, the first/last caption lines and the actual PDF image rectangle. The
caption-to-image clearance and no-attribute image dimensions must remain equal
across the correction. Wrapped captions participate in the height calculation.

## Editorial width and the height cap

The private layout filter validates positive numeric `%`, `mm`, `cm`, `in`,
`pt`, `bp` and `px` widths. Pixels use 96 dpi. It transfers only a normalized,
bounded dimension through an owned internal attribute; author-supplied values
of that internal attribute are overwritten, including when no public width
exists. Unsupported or unsafe width expressions fail before LaTeX.

The finish filter consumes the dimension as an optional `\PracticeFigure`
argument and removes the internal attribute before Pandoc writes the image.
This matters because an ordinary width-bearing Pandoc image also receives
`height=\textheight`, which would replace the caption-aware height cap.

One `graphicx` fit therefore applies the minimum of the requested maximum
width, the local line width and the available caption-aware height, preserving
aspect ratio. No width keeps the original default fit. Explicit `height`
continues not to override the computed available height.

## Native regression

The existing protected PDF integration discovery automatically runs
`test/manual_pdf/test_practice_figure_layout_integration.py` in the PDF worker.
It checks visible paragraph clearance, multiline captions, explicit width,
unchanged height bounds, natural page breaks, page starts, invalid widths and
the untrusted internal attribute. No workflow or safety gate is replaced.

For retained before/after evidence and an author-supplied real crop, run:

```bash
PYTHONPATH=src:test python test/practice_figure_layout_smoke.py \
  --project /absolute/new-synthetic-project \
  --image ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:PREPARED_DIGEST \
  --real-crop /absolute/readonly/copia-extensio.png
```

The project path must be new. `--factory` can select an exported immutable
baseline source; `--observe-only` explicitly records an uncorrected observation,
not a PASS. A corrected run can take `--baseline-report` and asserts the 8 pt
clearance delta, unchanged caption-to-image clearance, unchanged default image
dimensions and absence of padding at page starts.

The original crop is only read and copied. Native jobs, source snapshots, PDFs,
previews and receipts stay in the synthetic project's ignored sandbox. Nothing
is written into the teaching consumer and no ZIP, Moodle, Pages or private
storage operation is implied.

## Native acceptance on the real crop

The retained source comparison uses main
`33fc09b2bdf05e3db1fe201168da04f169db86a5`, the same explicitly prepared PDF
toolchain in both runs, and the owner's unmodified 393 × 122 crop with SHA256
`d1e55ac11e7cf8ac536fceb73552b29d3f449f40120eaf1c1476e5e386a84a98`.
All nine before/after cases use native Pandoc and XeLaTeX, with sealed source
snapshots/receipts and independent Poppler text and PDF image-rectangle inspection.

| Measurement | Before | Corrected |
| --- | ---: | ---: |
| Visible paragraph-to-caption clearance, PDF bp | 0.4985 | 8.4685 |
| Same clearance with a nine-line caption, PDF bp | 0.4985 | 8.4685 |
| Real crop without width, PDF bp | 728.5696 × 226.1717 | unchanged |
| Real crop with `width=45%`, PDF bp | width ignored | 327.8278 × 101.7684 |
| Visible caption-to-image clearance, PDF bp | 15.0477 | 15.0480 |
| Caption top after page break, PDF bp | 57.3907 | unchanged |

The 7.9700 bp change corresponds to the reserved 8 TeX pt. The owner's separate
LuaLaTeX diagnostic (1.92 → 9.89 pt) and reported PR1 overlaps remain distinct
evidence; they are not relabelled as these XeLaTeX measurements. A large portrait
figure with `width=45% height=500mm` remains height-limited to 454.7607 bp,
narrows below the requested width and preserves its aspect ratio. Percentage
overflow is line-width-capped; physical 60 mm width and invalid/internal
attribute cases also pass.

The automatic native integration tests cover the same boundary conditions
without requiring the private crop or changes to the existing CI workflow.

## Distribution boundary

Changing the checkout does not activate a new client or replace an old sealed
PDF. Source controls remain fingerprinted; changed controls require a new
retained run. Software delivery uses the original reviewed source, signed
candidate, package-byte, receipt and normal merge/release flow. TIG adoption
and regeneration of teaching sources or ZIPs are separate owner operations.
