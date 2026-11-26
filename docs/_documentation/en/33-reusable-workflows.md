---
title: Use Reusable GitHub Workflows
description: GitHub Actions workflows provided by the unaltraweb core.
lang: en
ref: reusable_workflows
profiles:
- unaltredocs
documentation_profiles:
- github-publishers
- contributors
- core-developers
section: Publish With GitHub
weight: 70
permalink: "/reusable-workflows/"
nav_title: GitHub Workflows
---
Child sites should keep workflow files thin and call reusable workflows from the core repository.

These wrappers should normally be manual-only. Use `workflow_dispatch` so a push or Dependabot pull request does not start a deploy unless someone explicitly asks for it.

## CI scheduling and retained reports

Core `ci.yml` runs automatically for pushes to `main` and all pull requests.
Use its input-free manual dispatch for a selected branch when a full GHA run is
wanted. A feature-branch push without a PR no longer starts this suite
automatically. Every admitted run keeps the same Python 3.10/3.13 matrix,
distribution, gem and dependent Docker jobs, including provenance, Ruby/PDF,
reproducibility, MCP smoke and docs checks. There is no reduced manual suite.
PR integration and source-head SHAs can differ; per-ref concurrency does not
merge push and PR runs. No measured quota saving is implied by this policy.
CodeQL remains separate, with all three languages and its existing triggers.

All four package profiles share one thin source-check control: PR plus manual,
source-only and read-only, without secrets or deployment. Its failure/coverage
reports and metrics diagnostics use explicit **seven-day triage retention**;
`always()` and report contents/paths are unchanged. Existing child sites are not
automatically migrated; authored workflow changes still require conflict review.
Package/release candidate windows, immutable artifact IDs and readback stay
unchanged. The synthetic transfer still retains one day and build records seven.

Runner computation, artifacts, caches and publication storage are different
cost planes; see [artifact storage]({{ '/artifact-storage/' | relative_url }}).
Changing candidate transport does not remove builds or redirect every CI upload.

## Prepared check/build-only increment

`site-check-build.yml` is a **preparatory source increment**, not a released,
adopted cloud-preview service. It accepts only `workflow_call` from an explicitly
manual `workflow_dispatch` caller, one full `source_sha` equal to the selected
caller commit, and one profile: `unaltreselfie`, `unaltreprojecte`, `unaltredocs`
or `unaltremanual`. A task branch may be checked; publication still requires the
separately reviewed exact `main` commit.

The provider validates its own canonical file and full immutable provider reference,
then checks out that exact consumer source without persisted credentials, LFS or
submodules. There is no command, URL, runner, Make override or image input.
Both workflow and job grant only `contents: read`; there are no inherited secrets,
publication environments, Pages/OIDC/package permissions, uploads or deployment.

The defining provider identity comes from GitHub.com's original
`job.workflow_repository`, `job.workflow_sha`, `job.workflow_ref` and
`job.workflow_file_path` fields. The request step receives all four through its
step environment; the execution step receives only the provider SHA it records.
These fields exist, but the `job` context is not available at job-level `env`.
See the official [context availability table](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#context-availability).
The local policy checks this YAML scope and the original provider wiring
independently of the sealed job digest. Host regressions and local YAML validation
do not claim that an Actions or native build has run.

This first increment requires the runner to have the declared public MCP runtime
**already provisioned**:
`ghcr.io/dosquartsdedocs/unaltraweb-mcp@sha256:29b1559b4e91b98247baf227039dc553da504e9df1972299bcbb20a2ed5b029c`.
Its recorded producer is `0466b782507dcf3537e25926bbdee59aabdb253e`, not the
workflow's later provider commit. It verifies the local digest and revision label;
there is no pull, build, dependency installation or fallback. **A fresh hosted
runner without that image is blocked**, not a successful cloud test. Runtime
provisioning and native/cloud qualification require separate explicit approval.
Selecting this increment does not change the consumer's accepted runtime tuple.

The original `site_check`, `build_site` and `html_audit` implementations back the
CLI/MCP interfaces and package Make facade. The workflow calls those same APIs in
the pinned runtime, not a replacement Jekyll recipe. It supports the package-owned
Makefile only; local Make overrides, alternate `GNUmakefile`/`makefile` entrypoints,
consumer `_plugins` and plugin configuration overrides are blocked rather
than executed as a generic automation service. Input-preparation is **check-only**:
missing datasets, stale computations/diagrams/captures, missing provider receipts
or required corrections block the build. There is no hydration, render, metrics
refresh, scaffold synchronization or dependency update. PDF-enabled manuals are
blocked in this slice because their ignored preview products need separate
preparation; the fresh manual scaffold with PDF disabled is supported.
Only regular versioned source blobs enter staging: ignored/private prepared inputs
are not imported from a host or recovered from storage by this increment. A plan
that needs them is blocked rather than treated as prepared.

The job has a 15-minute ceiling, serialized non-cancelling requests per repository
and ref, and one isolated worker limited to two CPUs, 4 GiB and 256 processes.
Worker execution is capped at ten minutes; only its exact create-returned container
ID is removed, including after timeout. The worker has no network, Docker socket,
Git credentials or host checkout mount; it receives bounded regular Git source
blobs in an invocation-owned staging directory. Source limits are 4,096 files,
4 MiB per blob and 256 MiB total; generated site limits are 4,096 files, 16 MiB
per file and 256 MiB total. Links/submodules, tracked runtime caches and changed
authoritative sources fail closed.
Git modes `100644` and `100755` are restored explicitly as POSIX `0644` and `0755`,
independently of the runner's umask. The source inventory binds each file's bytes
and mode; both are revalidated after a successful build. A permission-only change
to an authoritative source fails even when its bytes are identical. The ephemeral
site fingerprint also includes the observed modes of generated regular files.
This cleanup covers the controlled native-operation timeout, not sudden runner
loss. An interrupted run without complete cleanup/result evidence is not
certified and must never be reported as checked.

The summary records source SHA/tree, provider SHA, runtime digest/ID, operation
states and an ephemeral site fingerprint. Outputs are `state` and `site_sha256`;
always inspect the job conclusion too. `checked` means all declared operations
completed and exact-worker cleanup succeeded; `blocked` means a prerequisite is
absent; `failed` means an invoked operation or evidence check failed; `not_run`
means no execution report was produced. A failed/skipped step cannot become a
checked summary. Reports are not human approval, model/domain certification or
proof of a native/cloud run that has not happened.

No caller is added to generated sites by this increment. First qualify and retain
the provider at a permanent reviewed commit `A` containing the new workflow.
Only a separately reserved adoption may add a thin caller such as this example:

{% raw %}
```yaml
name: Check prepared site
on:
  workflow_dispatch:
    inputs:
      source_sha:
        description: Full commit of the branch selected for this manual request.
        required: true
        type: string
      site_profile:
        required: true
        type: choice
        options: [unaltreselfie, unaltreprojecte, unaltredocs, unaltremanual]
permissions:
  contents: read
jobs:
  check:
    permissions:
      contents: read
    uses: dosquartsdedocs/unaltraweb/.github/workflows/site-check-build.yml@<commit-A>
    with:
      source_sha: "${{ inputs.source_sha }}"
      site_profile: "${{ inputs.site_profile }}"
```
{% endraw %}

Replace `<commit-A>` only with that future reviewed full SHA, never `@main`, a
version tag or the older `7db24abf…` integration pin that lacks this workflow.
Do not add `secrets: inherit`. This example does not provision a runner or grant
permission to dispatch it.

**There is no downloadable site, preview URL or persistent Jekyll server.**
The runner's `_site` is ephemeral. Existing local serve/preview is sufficient
for rendered human review. A remote-preview service is not selected and is not
a prerequisite for CI, review or artifact-cost work; the earlier W2b proposal is
not the current plan. No new preview class, endpoint or access policy is required.
The stable-manual `release_candidate` package is not a generic preview envelope.
S3/S4 transport does not provide computation. Native qualification, any child-site
adoption and explicit manual publication remain separate decisions.

## Site deploy

{% raw %}
```yaml
jobs:
  validate:
    # Generated callers fail unless reviewed_sha equals the selected main commit.
    # Keep this generated job unchanged.
  deploy:
    uses: dosquartsdedocs/unaltraweb/.github/workflows/site-deploy.yml@<reviewed-commit-sha>
    with:
      reviewed_sha: "${{ inputs.reviewed_sha }}"
      manual-pdf-image: "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:<reviewed-digest>"
      check-manual-pdf: false
      sync-manual-pdf: true
      vegavisuals-sha: "<reviewed-vegavisuals-commit-sha>"
```
{% endraw %}

Pin the reusable workflow to a reviewed commit because it receives Pages and OIDC permissions. The generated caller accepts only `workflow_dispatch`, requires the full locally reviewed SHA, and fails unless the selected ref is `refs/heads/main` at exactly that SHA. The reusable workflow repeats that source check, requires the PDF worker by immutable GHCR digest, rejects configured PDF/cover outputs already tracked by Git, installs Ruby dependencies, rejects stale computations, web captures and manifest-backed Vega visualizations, builds with the `unaltraweb` gem config and deploys to GitHub Pages. The checks are no-ops when their source configuration is absent. Set `check-computations`, `check-web-captures` or `check-visualizations` to `false` only when another freshness gate intentionally owns that source type.

A site with `.vegavisuals.yml` must pass `vegavisuals-sha` as the full lowercase 40-character SHA of a reviewed commit. The workflow installs that exact revision from the fixed public repository URL before checking freshness; it does not accept a mutable tag, branch, or caller-supplied URL. Deployment only checks committed visualization outputs; run `make visualization-render` locally rather than rendering in CI.

For `unaltremanual`, the `latest` channel is a manual-only deployment from the reviewed `main` branch. PDF output is disabled in a fresh manual scaffold until a maintainer configures it. When enabled, deployment deterministically rebuilds every configured language and places the current PDF and cover into the site artifact before Jekyll publishes it. The default `assets/pdf/manual-<lang>.pdf` and `assets/img/manual-cover-<lang>.png` outputs are generated deployment products and are not committed. Existing tracked copies require a reviewed one-time `git rm --cached`. The resulting website and PDF display `latest`; release checks reject generated `legacy/` or `sandbox/` content.

Clean package scaffolds include a manual GitHub Pages wrapper pinned to a reviewed workflow revision. It has no push deployment trigger: a maintainer runs it only after local checks/renders and human review. The optional integration template retains additional local publishing experiments, but generated sites do not publish from local validation targets.

The `consumer_integration` object in `src/unaltraweb_mcp/component-contract.json` is the single source for the reviewed core revision, workflow path and revision, attested manual PDF image digest, and Vega renderer revision. The scaffold renders that tuple atomically into `Gemfile`, `Gemfile.lock`, and the packaged caller. From 0.7.1, `site_deploy_workflow_sha` is independent of `core_sha`; older records default to their core pin. The caller passes the existing `reviewed_sha` input through to the provider, so the reviewed `main` source is checked independently at both caller and provider boundaries.

The 0.7.1 deployment workflow reads the exact accepted PDF digest and its producer
commit from the defining provider revision's `deployment_contract` in the BOM.
It fetches bounded JSON from that immutable provider commit, independently of
the consumer checkout. It checks the pulled image's revision label against that record, rather
than assuming the worker and a later workflow revision share a commit. Unknown
digests fail before Docker access. The reviewed records cover PDF workers 0.5.0
and 0.6.0; extending them requires a provider review and published-worker tests.
The records are data in the contract, rather than a release list embedded in the
workflow program. Release readiness checks the selected workflow's code and own
records; CI generates a caller and executes the workflow it actually references.

A reviewed deployment-only workflow fix can therefore be pinned independently
of the site's Gem/core revision while retaining an already-accepted PDF worker.
Update the caller's `uses:` to the immutable corrected workflow commit, review
that consumer change, and dispatch with the resulting reviewed `main` SHA. The
existing Gem, PDF and Vega selections need not change for this workflow repair.
Such a local caller override remains subject to normal scaffold-update conflict
review. A later package release can incorporate its own reviewed integration tuple.
Never use `@main` or a mutable/version-tagged image as a substitute for these pins.

The 0.7.1 update plan recognizes the exact reviewed one-line issue-86 caller fix
by both its original baseline hash and current content hash. It lists this as a
`migrations` entry and requires the normal reviewed plan/atomic apply. Additional
local edits still produce a conflict; authored content and unrelated files are
preserved. This lets a known provider repair converge to the next managed tuple
without treating arbitrary custom workflow code as package-owned.

## Stable manual releases

`.github/workflows/site-release.yml` is a separate `workflow_call`-only boundary for future `vYYYY.MM` and `vYYYY.MM.N` releases. Its preparation job has only `contents: read`: it checks the reviewed `main` SHA, checks out an immutable core revision, requires digest-pinned manual PDF and MCP site-build images, records the Python runtime from the site-build image, derives `SOURCE_DATE_EPOCH` from the reviewed consumer commit, and runs Jekyll offline inside the same MCP image used for local candidate review. When `.vegavisuals.yml` exists, the job runs the freshness check from the exact reviewed vegavisuals checkout rather than merely recording its SHA. It then requires the rebuilt version-2 `release-manifest.json` SHA-256 to equal the locally reviewed candidate digest supplied by the caller, assembles a deterministic web archive, and writes checksums. The [project artifact-storage policy]({{ '/artifact-storage/' | relative_url }}) selects bounded same-run Actions v4 transport by default or optional private S3. A separate envelope binds identical native asset bytes to the exact selector/source/run/attempt; native schema2 `publication.json` is preserved. Both paths verify transfer readback before the publisher receives assets. Only the dependent `publish` job receives `contents: write`. That job requires the `stable-release` GitHub environment and consists only of immutable verifier checkout, exact Python setup, selected transport download/verification, and the reviewed publisher. Optional S3 credentials are scoped to its transfer steps. The publisher verifies the asset allowlist, source/runtime identity, site tree fingerprint and PDF hashes, creates a lightweight tag at the reviewed source SHA, and addresses one matching draft by numeric release ID. A retry resets that draft's canonical metadata and assets, downloads them, compares every byte with the prepared candidate, confirms that the remote asset inventory and tag have not changed, and publishes the draft last.

Prepare and check the stable candidate locally from the exact clean `main` commit, then obtain the caller input with `sha256sum tmp/manual-release/<selector>/release-manifest.json`. CI is the authoritative offline rebuild; any network-dependent local difference changes the manifest digest and fails before any job has publication authority. Before enabling a stable caller, protect `main` against direct changes, enable immutable releases in repository settings, protect `v*` tags while allowing only the approved release workflow to create them, and configure required reviewers with self-review and bypass disabled for the repository's `stable-release` environment. Restrict that environment to protected `main`. No stable caller is installed by the current scaffold because the reusable workflow must first exist at a reviewed immutable commit. Use two commits:

1. Merge the reusable workflow and every helper it executes; call the resulting permanent commit `A`.
2. In a follow-up change, add the consumer caller and pin both its `uses:` and `core_sha` to `A`. Require `reviewed_sha`, `candidate_manifest_sha256`, and the reviewed PDF and MCP site-build image digests as dispatch inputs. Never use `@main`, and do not squash or rebase `A` away.

This is deliberate: a workflow cannot truthfully pin itself to the commit being created. Preparing a local candidate or passing the read-only job is evidence, not publication authorization. Do not dispatch a stable release until a stable edition is intentionally approved.

A future caller should keep the reviewed core revision static and grant write authority only to the reusable job:

{% raw %}
```yaml
on:
  workflow_dispatch:
    inputs:
      selector:
        required: true
        type: string
      reviewed_sha:
        required: true
        type: string
      candidate_manifest_sha256:
        required: true
        type: string

permissions:
  contents: read

jobs:
  release:
    permissions:
      contents: write
    uses: dosquartsdedocs/unaltraweb/.github/workflows/site-release.yml@<commit-A>
    with:
      selector: "${{ inputs.selector }}"
      reviewed_sha: "${{ inputs.reviewed_sha }}"
      candidate_manifest_sha256: "${{ inputs.candidate_manifest_sha256 }}"
      core_sha: "<commit-A>"
      manual_pdf_image: "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:<reviewed-digest>"
      site_build_image: "ghcr.io/dosquartsdedocs/unaltraweb-mcp@sha256:<reviewed-digest>"
```
{% endraw %}

## Publication metrics

```yaml
jobs:
  metrics:
    uses: dosquartsdedocs/unaltraweb/.github/workflows/metrics-update.yml@main
```

Metrics updates are manual and explicit, preparing local BibTeX fields and summary
data before Jekyll; updating counters is not factual reference verification. This
does not certify every legacy render path as network-free: the conditional
InspireHEP badge invokes a network-backed Liquid tag, and the Google Scholar tag
also remains registered. W3 compatibility and citation/network qualification are
separate work. The check/build worker's network isolation does not prove that
legacy tags never attempt a query, and this increment does not change those tags,
providers, defaults or consumer citations.

## Project computation images

Projects that extend a core computation image can publish a separate GHCR package without copying the factory workflow:

```yaml
name: Publish Python computation image

on:
  workflow_dispatch:

permissions:
  contents: read
  packages: write

jobs:
  image:
    uses: dosquartsdedocs/unaltraweb/.github/workflows/project-compute-image.yml@<reviewed-commit-sha>
    with:
      engine: python
      image: example-compute-python
      dockerfile: Dockerfile.compute-python
      context: .
      base_image: ghcr.io/dosquartsdedocs/unaltraweb-compute-python@sha256:<digest>
      test_command: make test-compute-image
```

Pin the reusable workflow to a reviewed commit because it receives the caller's package-write token. The provider checkout is bound to the defining job's `workflow_repository` and `workflow_sha`, not caller-controlled workflow identity. Before a login is possible, default-branch candidate publication checks that provider revision with `distribution-check`, while an exact `vX.Y.Z` tag publication uses `distribution-release-check`. The workflow also requires a digest-pinned `base_image`, validates confined build paths and the selected ref, runs the optional project test command, and completes a no-push image build. Only the dependent publication job can publish `main` and `sha-*` under the consumer repository owner or semver/release-tag metadata from a release tag. Published images include SBOM and provenance attestations. Keep engine-specific dependencies and lockfiles in that project; for example, a TIGIT site should publish `tigit-compute-r`, not a TIGIT variant of the core package.

After publication, make the package public or authenticate Docker, select its full GHCR digest in `.unaltraweb/computations.yml`, run `manual-compute-render`, and commit the updated generated artifacts and computation lock. Publishing an extension does not select or rerender it automatically.
