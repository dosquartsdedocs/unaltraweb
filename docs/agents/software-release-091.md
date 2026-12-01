# Web 0.9.1 manual and practice software patch

Owner authorization: [WEB22, issue 98](https://github.com/dosquartsdedocs/unaltraweb/issues/98#issuecomment-7325068889),
continuing the bounded software-publication authority in WEB21. The exact path
reservation is [recorded separately](https://github.com/dosquartsdedocs/unaltraweb/issues/98#issuecomment-7325152572).
This record supplements, and does not replace, `software-release-090.md`.

## Integrated fixes

PR149 was normally merged as `d7df57d3997edac2f53ead38edae8977c3f21721`,
tree `4d7c3112c2514a779e8e2b46a628113045534840`. It retains the original
manual/practice producers and the earlier title-only acceptance case:

- Preserve title-only practice PDF text, language handling and draft pagination.
- Accept absent optional Docker image labels without weakening image identity.
- Select the pinned Actions download action's existing authenticated REST route,
  using the upload-derived artifact ID and the original strict byte verifier.

The original CI and CodeQL runs for the reviewed PR head succeeded at attempt 1.
The exact-run artifact manifest reported artifact `15521242251`, 2880 bytes,
digest `sha256:3179461035a18ebc6a7e5fb8a0883e26e418c0337e633bb15ab05ff172e9f9bf`.
The retained Jobs API reports success for prepare, upload, exact-ID readback and
byte verification. Immutable workflow/verifier sources provide the input and
control bindings. This is structured API/source evidence, not a raw-log reading
or a caller-recomputed artifact ZIP hash. The earlier failed run and its
artifact remain separate negative evidence; their underlying RPC cause is
unknown.

## Version intent and independent components

This first source phase declares distribution, gem, wheel, runtime and MCP
version `0.9.1`. Python and Ruby continue to derive their versions from the
canonical component contract. The native launcher, factory manifest and runtime
references follow that contract; no second version mechanism is introduced.

The first source phase retained the actual published PDF `0.9.0` digest
`38f62cba21cd2b50a3512bd00743a3a8413c89b99f51b55d1bb47d1bb72bad3c`.
The final source selection below advances only after the original signed new
candidate, its native version and actual producer were verified and recorded.
Changing a distribution version never relabels the old worker.

Unchanged computation Python/R and web capture retain `0.4.0`; private QGIS
retains `0.6.1`; diavisuals and vegavisuals retain `0.5.0` and `0.5.1`.
Existing consumer core/workflow/PDF selections remain unchanged in this first
phase. Any later producer/record-ancestor selection must use actual verified
commits and image identities, following the original 0.9.0 procedure.

## Verified initial worker and source qualification

PR150 normally merged as `837654723e667f497fc535aeacb2940a40fae490`,
tree `f140b8c2a4f1061dabadc155f4d0473a3d8ac62e`. Its original CI
`46750664911` and CodeQL `46750665047` succeeded at attempt 1 with all eight
protected contexts. The actual jobs and immutable workflow bind Ruby 3.3.11
`make gem-check`, the newly built `unaltraweb-runtime:ci`, and the Ruby, manual
PDF, MCP, reproducibility and docs checks. Earlier local 40-test and wheel
successes and the local gem prerequisite refusal remain separate evidence.

[Initial image workflow](https://github.com/dosquartsdedocs/unaltraweb/actions/runs/46753989918)
succeeded at attempt 1 from this actual producer. Its signed, exact-digest
provenance/revision, native tests and promotion checks qualified the new PDF:

- Reference: `ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:aa5b4bc16f6ce74142ee400cab43f8d18cbf315495bb2f203adf7e0ccec185a8`.
- Producer: `837654723e667f497fc535aeacb2940a40fae490`.
- Observed native source version: `0.9.1`, queried in the explicitly
  prepared immutable image. Its complete packaged BOM hash matched producer
  source; this is not inferred from release intent or an OCI tag label.
- Registry platform manifest: `sha256:90f8cb60795bdb7686eb13414a8a223e9d446dadae83fcc003e404d26fa1b0a4`.
- Registry platform config: `sha256:bd45ba64eff88392ec7a69144c095a61a22c64d3763d35c377e91f09a7f5adfe`.

Record ancestor `5d3f6190320b3bc28377eb6cc99e640e77d0bf45`
adds the actual producer record while retaining the previous selections. This
following source commit selects that real ancestor for independent core and
site-deploy workflow identity, with native gem `0.9.1`, and selects the verified
new immutable PDF above with its observed native `0.9.1` identity. The PDF is
already published and signed under its producer SHA; it remains independent of
the final runtime/MCP candidate digests and receives no invented self-digest.
Initial MCP bytes are not the final release tuple. No coordinated tag,
language-package publication, final receipt or new-worker Web10 acceptance is
claimed at this source phase.

## Original delivery sequence

Source qualification uses the existing `workflow-check`, `distribution-check`,
`wheel-check`, `gem-check` and embedded `docs-build` Make entrypoints. The strict
`distribution-release-check` belongs after real final candidates and their
receipt-only child commit, not before those artifacts exist.

The original `docker-image.yml` and `package-prepare.yml` workflows produce the
signed/tested image candidates and original language-package bytes from reviewed
default-branch sources. Distinct initial-worker and final-source phases are not
retries of a failed construction. Candidate IDs, digests and package checksums
must come from their real retained results.

The new receipt must be an immediate child changing only
`release-candidates.json`. The existing 0.9.0 receipt is not a template for
invented hashes. The exact unused annotated `v0.9.1` tag, original OCI
promotion, `package-publish.yml` OIDC operation, and GitHub Release may follow
only their original source, receipt, provenance and package-byte guards.

No 0.9.1 publication, registry delivery or new native acceptance result is
claimed by this source-intent record. Actual delivery evidence must be added
when those phases finish.

## Downstream boundary

Software publication does not approve teaching content, edit or migrate a
consumer, change its pins, reconnect clients, deploy Pages or publish S4
objects. The final affected published worker requires one new original
title-only acceptance case on the existing test input/consumer. Earlier
PDFs, PNGs, receipts and negative observations remain intact.
