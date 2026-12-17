# Writing Profile

This file defines the local editorial policy for this manual. Revise it before substantial drafting when the project has more specific requirements.

## Audience

- Write for learners and practitioners who need both conceptual understanding and operational guidance.
- State assumed prior knowledge instead of treating unfamiliarity as a weakness.
- Introduce specialized terms before relying on them.

## Purpose

- Each chapter should support an identifiable reader goal or task.
- Connect theory, evidence, examples, and practice rather than presenting disconnected lists.
- Prefer explanations that help readers transfer what they learn to a new situation.

## Voice And Structure

- Use direct, precise, and respectful prose.
- Give each paragraph one clear function and connect it to the surrounding argument.
- Use headings, callouts, tables, figures, diagrams, and code only when they improve comprehension.
- Keep web and PDF readers in mind when choosing components and visual dimensions.

## Practice Reading Instructions

- In every practice reading (`LLEGIU-ME`, `LEEME` or `README`), write steps and checks addressed to learner teams in the second-person plural. In Catalan, use forms such as “seleccioneu”, “calculeu”, “comproveu” and “el vostre equip”, not singular “selecciona”, “calcula”, “comprova” or “el teu equip”.
- Apply this convention to student readings and to learner-facing passages or assignment text inside instructor readings. Use language-appropriate plural forms; where English “you” does not distinguish number, make the team referent clear when needed.
- Do not turn descriptive prose or conceptual explanations into commands. Preserve instructor coordination, attributed quotations, literal interface labels, commands, code, filenames and links.
- This convention applies to existing and future manuals. Resolve conflicting local wording with the author in a focused source review; do not replace an existing writing profile or perform a bulk rewrite.

## Terminology And Evidence

- Use one term consistently for each concept and record project-specific terminology here.
- Separate established evidence, bounded interpretation, and teaching examples.
- Cite verified sources for claims that depend on external research or standards.
- Do not invent references, results, quotations, or implementation guarantees.

## Language And Approval

- Draft and revise in the configured default language first.
- Keep working content in `draft` or `review` state until the author approves it.
- Translate only approved default-language content and preserve references, code, figures, and stable `ref` identifiers.

## Review

- Remove drafting instructions, placeholders, workflow notes, and agent-facing language from reader-facing chapters.
- Run the manual source, editorial, computation, capture, visualization, and PDF checks that apply.
- For each selected private practice source, run `prose_check(target=source)` and `editorial_review_prepare(target=source, kind="line")` or a `copy` pass. Untargeted manual checks omit private readings; mechanical diagnostics do not certify grammatical person or number. Keep exact anchored findings and decisions outside the reading body.
- Require human review of rendered web and PDF output before publication.
