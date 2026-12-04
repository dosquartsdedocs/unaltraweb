---
layout: page
title: Already-built manual PDFs, S4 and Pages
description: Preserve native PDFs independently and keep receipt-bound downloads outside Pages artifacts.
lang: en
ref: external-manual-pdfs
permalink: /external-manual-pdfs/
nav_order: 54
---

An already-built manual PDF is an independent product, not a practice ZIP or a
practice receipt. Preserve its native build manifest and original bytes. Storage
does not establish current source freshness, teaching quality or author approval.

## Preserve a selected PDF privately

Use the existing `unaltraweb_mcp.artifact_publication` API/CLI and S3 transport.
Route version 4 adds the explicit `source_kind` discriminator; versions 1–3 and
the common product/publication schemas remain unchanged. The schema is shipped
as `src/unaltraweb_mcp/practice-artifact-storage-v4.schema.json`; this CLI extension
does not add an MCP tool or silently upgrade a connected server.

Each version-4 route has all version-3 fields plus `source_kind`. Existing practice
routes use `practice-edition-v1`. The configured native manual uses `manual-pdf-v1`;
separate original exports and observed copies have explicit kinds described below.
A manual route selects `format:pdf`,
an S3 target, and the original builder manifest in the configured language build
directory, for example `tmp/manual-pdf/ca/manifest.json`. Pin its exact SHA-256 in
`receipt_sha256`; the field retains its routing name but contains a **native
manual manifest**, never a fabricated practice receipt.

For private preservation, select `storage_profile:authenticated-private-v1`,
`delivery_layout:files-v1`, a private target and an appropriate private audience.
The bucket must equal the exact consumer Git repository slug: `tig`, `tigit` or
`geodisseny`, not the core repository, folder name or logical project ID.
The existing verified `consumer_repository` declaration remains mandatory.

For example, one route within a complete reviewed configuration is:

```json
{
  "source_kind": "manual-pdf-v1",
  "target": "s4-private",
  "audience": "private",
  "receipt": "tmp/manual-pdf/ca/manifest.json",
  "receipt_sha256": "<reviewed-native-manifest-sha256>",
  "format": "pdf",
  "storage_profile": "authenticated-private-v1",
  "delivery_layout": "files-v1"
}
```

Select a short edition prefix such as `manuals/20261204`. Files-v1 stores only
`<prefix>/<original-PDF-filename>` remotely. Product metadata, native manifests,
transport receipts and attempts stay local. Keep these records with the original
inputs and PDF; private recovery needs authenticated access and that local
inventory. Do not upload a live database, software environment or image as data.

Run the existing `plan`, `stage`, `publish` and `verify` operations with explicit
configuration, artifact, stage and manifest pins. Planning/staging never resolves
credentials. Native private transfer verifies SHA-256, size, MIME, download
filename, bucket policy and object ACL through the original transport. It never
changes ACL/IAM/policy, overwrites different bytes, deletes a key or invents a
public URL. A conflicting key requires a separately reviewed new edition prefix.

The adapter needs the original factory assets but invokes only the builder's
path resolver: **no PDF build, renderer, freshness preparation or container**.
The product records the native manifest hash, source fingerprint, source-file
inventory, language, selector and draft status without claiming a fresh build.
Native PDF bytes are checked against the manifest; covers remain independent.

## Select a separate export or an observed previous edition

Use `manual-pdf-export-v1` for an original native export retained separately from
the configured current build, for example
`tmp/manual-pdf-poster-2026-12-03/ca/manifest.json`. Pin the original manifest's raw
bytes. Its declared PDF and cover must remain in that exact ignored export/language
directory. The adapter checks the PDF against the original signature without
calling the builder's path resolver, modifying configuration, replacing the current
build, rendering anything, or certifying freshness.

Use `manual-pdf-observed-v1` only for a retained observed copy whose native build
commit and receipt are unknown. Here `receipt` selects a **versioned request**,
not a fabricated build receipt. Its separate
`observed-manual-pdf-v1.schema.json` requires:

- `kind: unaltraweb.observed-manual-pdf`, `schema_version: 1`, `language`,
  an informative `edition_label` and the plain HTTPS `source_url`;
- `pdf` and `observation` references, each with exact local `path`, `bytes` and
  `sha256`; the PDF must stay under an ignored `sandbox/` or `tmp/` path;
- explicit `build_commit: null` and `build_receipt: null`.

The original observation is byte-checked and retained locally; its claims are
not recertified, its remote acquisition is not repeated, and an HTTP modification
date is not promoted to a build commit. The resulting product has the distinct
`unaltraweb-observed-manual-pdf-v1` family and
`unaltraweb.observed-manual-pdf-artifact-receipt` transfer kind. It is not a native
builder manifest or a fresh edition. Both intake paths preserve the original PDF
filename and bytes, and neither grants editorial or scientific approval.

## Finite public exceptions need a separate common capability

Private `files-v1` still refuses public bucket-policy grants. It is not relaxed
to publish selected manuals beside private teaching objects. The separate common
`scoped-files-v1` contract binds a destination-specific local access document,
finite exact public PDF tuples and private keys, a v4 host binding, and distinct
store/fetch receipts. Its proof does not claim bucket-wide object-ACL privacy.

That common engine must be supplied through an explicitly qualified, accessible
immutable distribution, with source, payload, interpreter/dependency and CLI pins.
A private source checkout or local SDK candidate is not that dependency. The Web
intakes and wheel described here do not select such a distribution or implement
scoped transfer. Do not substitute legacy receipts or a named-v1 route for scoped
qualification. Real anonymous GET of the exact selected bytes, MIME and original
filename remains a separate publication requirement.

## Bind the website to the original transport receipt

After preserving the exact JSON result of the original transfer locally, use:

```text
python -m unaltraweb_mcp.artifact_publication site-entry \
  --project /absolute/consumer \
  --config .unaltraweb/practice-artifacts.json --sha256 ROUTING_SHA \
  --artifact manual-ca --stage sandbox/artifacts/manual-ca/edition \
  --manifest-sha256 PRODUCT_SHA \
  --publication-receipt sandbox/manual-publication.json \
  --publication-receipt-sha256 RECEIPT_SHA
```

This read-only operation binds source, product, destination, policy, output bytes
and access evidence. It prints an `entry` for review; it does not edit the site
or publish anything. The native-export transport result has kind
`unaltraweb.manual-pdf-artifact-receipt`; an observed copy uses its distinct kind
above, never a practice edition receipt.

For a private PDF, the entry has no URL. Pages cannot distribute authenticated
private objects directly without an independently designed reader/authentication
service. Do not put credentials, signed URLs or local auth paths into the site.
The PDF remains available through the existing authenticated private reader.

A public download is a **separate author decision**. Only an explicitly public
target already supporting anonymous delivery can qualify it. The original
transport must verify the exact anonymous GET, bytes and download headers.
`site-entry` rejects a private receipt reclassified as public. This route never
enables public policy as a side effect. Existing public named-v1 delivery retains
its own metadata rules; it is not private files-v1.

## Render Pages without building or carrying the PDF

For an explicitly selected external-delivery site, set:

```yaml
unaltraweb:
  manual:
    pdf:
      enabled: true
      delivery: external
      languages: [ca]
```

Review the returned entry into `_data/manual_downloads.json`, with this envelope:

```json
{
  "kind": "unaltraweb.manual-downloads",
  "schema_version": 1,
  "languages": {
    "ca": {
      "visibility": "private",
      "filename": "manual-ca.pdf",
      "bytes": 123,
      "sha256": "<exact-pdf-sha256>",
      "product_manifest_sha256": "<exact-product-sha256>",
      "publication_receipt_sha256": "<exact-original-transfer-receipt-sha256>"
    }
  }
}
```

The size and hash markers shown are illustrative, not valid publication evidence.
Use the exact original filename and returned values, with one entry per selected
PDF language. A qualified public entry additionally contains its plain HTTPS
`url`; private entries forbid that field. Unknown fields, credentials and URL
queries/fragments are rejected.

The common Jekyll plugin validates this catalogue and excludes configured
generated manual PDFs from static-file delivery without deleting them. The common
manual-home template renders a public download even with no local PDF asset.
For a private entry it renders no misleading or credential-bearing button.
This does not publish the native manifest or local transport receipt.
The ordinary preview controller also validates the external catalogue before any
PDF worker call. Existing receipt-owned preview copies require separate review;
external mode does not delete or silently take ownership of them.

Select the same reviewed producer source for the theme/plugin and reusable
workflow; an old gem lacks this template/plugin. A reviewed source Git revision
can be tested without inventing a gem Release or changing an MCP image pin.
Consumer lock-file/source selection remains explicit, not a scaffold update.
The reusable caller then selects:

```yaml
uses: dosquartsdedocs/unaltraweb/.github/workflows/site-deploy.yml@<reviewed-full-source-commit>
with:
  reviewed_sha: "<reviewed-consumer-main-commit>"
  manual-pdf-image: "<existing-reviewed-digest-pin>"
  manual-pdf-delivery: external
  check-manual-pdf: false
  sync-manual-pdf: false
```

The retained image input is not pulled or executed in external mode. The workflow
refuses conflicting PDF build flags and reads delivery control from its own
immutable provider revision. It verifies public URLs with the **existing anonymous
byte/header checker**, builds the website, then audits exact rendered buttons and
absence of configured manual PDF copies before Pages upload. Private entries cause
no anonymous request or credential resolution.

The package-owned scaffold keeps the compatible `local-build` default; it does
not opt existing sites into external delivery. This is a latest-Pages route, not
a replacement for the separate stable GitHub manual Release protocol. An S4-only
candidate does not satisfy that protocol's local-PDF requirements.

## Bounded real-site qualification

HOST tests can qualify routing, receipts and the HTML contract, not a real
Jekyll render. A separate serial review should select one consumer, exact
source-containing theme/workflow revisions and already-prepared inputs. Allow
one website build and HTML/manual-download audit, plus exact public readback
only if public delivery is authorized. No app worker, PDF render, image build,
workflow dispatch or runtime adoption is needed for that local review.
