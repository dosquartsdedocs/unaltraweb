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

The currently selected published PDF worker remains its actual `0.9.0` digest
`38f62cba21cd2b50a3512bd00743a3a8413c89b99f51b55d1bb47d1bb72bad3c`
until an original signed candidate run produces and verifies the affected new
worker. Its new immutable digest, native version and actual producer must be
recorded before selection. Changing the distribution version does not relabel
the old worker or publish a new image.

Unchanged computation Python/R and web capture retain `0.4.0`; private QGIS
retains `0.6.1`; diavisuals and vegavisuals retain `0.5.0` and `0.5.1`.
Existing consumer core/workflow/PDF selections remain unchanged in this first
phase. Any later producer/record-ancestor selection must use actual verified
commits and image identities, following the original 0.9.0 procedure.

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
