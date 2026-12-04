# MCP Contract

The D0 additions ship in the published 0.7.0 runtime. Their pinned requirements,
exact API mapping, lifecycle scopes and external helper-identity blocker are
documented in [the owner contract](d0-runtime-identity.md). A source descriptor
does not upgrade an already-running 0.6.0 connection. Exact public identities and
installed acceptance are recorded in [the delivery report](owner-closeout-85.md).

`unaltraweb` exposes one global, on-demand stdio MCP server for website workspaces. Every client session starts an independently named Dockerized MCP process and mounts its current consumer project at `/workspace` and at its canonical host path. Stable factory, role, and project labels preserve project-scoped lifecycle control without forcing concurrent sessions to share a deterministic container name. The image includes both FastMCP and the Jekyll runtime, so the host does not need Python, the optional `mcp` package, Ruby, or Bundler.

The client registration should launch:

```bash
make --silent --no-print-directory -C ${factoryRoot} mcp-stdio
```

The opened workspace is the consumer website repository. gContExt preparation inspects or pulls the full public digest selected by `MCP_RELEASE_IMAGE`, and the launcher executes that exact image; it never falls back to an implicit source build. The pin advances in a separate post-release change only after a receipt records the new digest. This is the canonical gContExt command from `mcp-factory.yml`; the transport also sets `MCP_CONSUMER_WORKSPACE=${workspaceFolder}` in the child environment:

```bash
MCP_CONSUMER_WORKSPACE="$PWD" make --silent --no-print-directory -C /path/to/unaltraweb mcp-stdio
```

Replace `/path/to/unaltraweb` with the checkout's absolute path. The bootstrap canonicalizes the inherited environment value after process launch; neither Make nor generated shell source evaluates consumer path text. The declared launcher remains `make`, which gContExt permits for a container runtime without a `runtime.allowed_host_launchers` exception. Restart clients such as OpenCode after changing their MCP registration.

Released 0.5.1 wheels also install this native descriptor and its complete host
helper closure under `share/unaltraweb-launcher`. For that installed profile,
`${factoryRoot}` is the path returned by `unaltraweb-mcp-docker path`, rather than
a core checkout. Its small Makefile implements `mcp-build`, `mcp-check`,
`mcp-smoke`, `mcp-stdio` and `mcp-down` against the selected released image;
it cannot build checkout images. `unaltraweb-mcp-docker serve --project PATH`
is the direct installed entry point. Preparation may pull, whereas check/smoke
require a locally prepared image and use no consumer or Docker socket mount.
The copied schema-v1 descriptor retains the same server, workspace, inventory
and dependency identities. The released 0.5.0 wheel lacks these host assets;
the full 0.5.0 GHCR runtime already supports the operations they launch.
The installed profile selects its own BOM release image by default and resolves
it to an image ID before execution. The source checkout's digest pin is separate:
it advances only after a new receipt exists. Explicit `--image` (or the console
adapter's `UNALTRAWEB_MCP_IMAGE`) permits a reviewed immutable selection.

The post-release checkout pin selects published 0.8.0 MCP digest
`sha256:8b41abacad9ca2894755db7f3587a6b47c8fa8f536d88a151bdfc4ae53ba7f08`.
The [0.8.0 delivery report](manual-context-121.md) records the verified portable
manual exporter, public artifact tuple and independent Itemarium conformance.
The coherent core/gem tuple and reviewed scaffold migration from 0.7.4 remain.
Existing processes keep their running image until clients reconnect. Site build
defaults and customized Makefiles remain separate, explicitly reviewed selections.

gContExt dependency preparation ensures the selected MCP release image and prepares required companions but does not initialize consumer content. The transport passes `${workspaceFolder}` only through `MCP_CONSUMER_WORKSPACE`; it never sets `transport.cwd` or embeds the consumer path in a Make assignment. The factory command may therefore use `make -C` without changing or reparsing the selected consumer root. Companion-aware checks and smoke tests include both required providers, while provider updates remain explicit. The manifest does not advertise an `init` command, and both companion dependencies set `init: false`. Use `new_web` explicitly when a new consumer site should be created. Restart long-lived MCP clients after registration, release-pin changes, or provider upgrades so their stdio processes use the selected releases.

Repository editing coordination remains a control-plane responsibility rather than an `unaltraweb` runtime feature. Request one top-level MCP and let the control plane select its declared dependency closure; unrelated user registrations remain configured until explicitly removed and clients reconnect. Before editing, the control plane runs its read-only checkout preflight against the one primary mutable checkout and, when required, holds a process-scoped cooperative lease through its `exec` wrapper. Only one editing session may be active per repository. The control plane must never create, switch to, move, prune, repair, or remove Git worktrees implicitly.

For a new agent-driven workspace, create or select the empty Git repository first, open that directory in the IDE, register the factory, restart the client, and then call `new_web`. The tool remains confined to the configured project root and does not accept an arbitrary destination. Generated sites include user-owned `README.md` and `AGENTS.md`, profile-specific source directories, and a managed runtime baseline; `scaffold_sync` never rewrites those user-owned guidance or content files.

The native Python CLI remains modular. Without a factory checkout it supports `version`, `new-web`, top-level `doctor`, the host-only `import-calibre` command, and the exact package-only MCP inventory declared in `component-contract.json`. The complementary exact inventory fails clearly with `UNALTRAWEB_FACTORY_DIR` remediation. The separate Docker adapter delegates to the full image and does not expand that native inventory. The 0.7.0 BOM selects owner-tested `diavisuals v0.5.0` and `vegavisuals v0.5.1`; existing 0.4.0 static receipts retain their exact integrity-checked compatibility point. Its `consumer_integration` object is also the single source for the immutable core, workflow, PDF worker, and Vega revisions rendered into consumer scaffolds. Neither companion is bundled in the wheel or MCP server namespace.

Static Vega-Lite and Vega rendering remains owned by the required companion `vegavisuals` MCP dependency. Use its `visualization_status`, `visualization_check`, `render_visualizations`, and `vegavisuals://project/*` resources directly; `unaltraweb` exposes the authoring syntax but does not proxy those tools into the `web://` server.

When companion-owned sources exist, unaltraweb does not accept a caller-provided success boolean and does not proxy the provider implementation. The provider must write `.unaltraweb/receipts/vegavisuals.json` or `.unaltraweb/receipts/diavisuals.json`; `site_check`, `site_doctor`, and `build_site` independently verify the provider identity/version/release, current request hash, exact expected input and artifact inventories, and every input and artifact SHA-256. Missing, stale, malformed, non-finite, oversized, symlinked, inventory-mismatched, or hash-mismatched receipts block the required gate.

A version-1 receipt contains only the provider result contract: `schema_version`, `provider`, `provider_version`, `release`, `request_sha256`, `ok: true`, `inputs`, and `artifacts`. Each non-source input and each artifact has exactly `path` and lowercase `sha256`; unaltraweb independently derives the complete expected input set and rehashes every entry, so omission or modification of a dataset invalidates the receipt. For vegavisuals, expected inputs are the union of top-level manifest `inputs`, each `visualizations[].inputs`, and every project-relative static `data.url` recursively found in the strict JSON specifications. Recursion is bounded. Remote URLs, dynamic URL values or interpolation, query/fragment URLs, absolute paths, traversal, missing files, and symlinked paths are unverifiable errors. For diavisuals, expected inputs are exactly empty until a versioned local-include contract is defined.

The request digest is SHA-256 over `unaltraweb-companion-receipt-v1\0OWNER\0`, followed for each sorted provider source by its UTF-8 project-relative path and bytes, each prefixed by an unsigned eight-byte big-endian length. Vega sources are the manifest and all project Vega/Vega-Lite specifications; diagram sources are all supported Mermaid and PlantUML files. Receipt publication remains provider-owned, but a provider cannot expand or reduce the input inventory accepted by unaltraweb.

## Discovery Workspace Policies

`mcp-factory.yml` declares schema-v1 `workspace_rule.path_policies` against the
consumer root `.`. The central manager owns `workspace-check`; it is not an
unaltraweb MCP tool and does not invoke `site_check`, `down`, rendering or any
other provider command. It checks the complete `install: true` dependency closure,
retaining each provider's own binding and root. The current selection is
`diavisuals`, `vegavisuals`, then `unaltraweb` (three factories, two dependencies).

Ignored paths require real Git ignore coverage and no indexed descendants;
existing versioned files must be indexed and not ignored; absent versioned paths
are allowed. `consumer` leaves the Git decision to the project. Cleanup metadata
does not authorize deletion, and `generated_paths` alone conveys neither ignore
nor cleanup policy. Optional computation/PDF paths do not initialize those
features or require manual content in other profiles.

The [path audit and consumer update procedure](../_documentation/en/43-workspace-path-policies.md)
documents why `tmp`, Scimago inputs, PDF provenance, preview ownership, locks and
recovery backups need explicit preservation decisions. Renderer receipts and Vega
paths retain their provider policies; configurable outputs and edited visual
assets have no blanket policy here. The initial adoption changes discovery only:
the four v0.4.0 package scaffolds already meet these policies, and neither their
baseline format nor runtime cleanup changes.

## Resources

| Resource | Description |
| --- | --- |
| `web://manual-context-schema` | Portable manual context v1 schema, byte-identical to the reviewed Itemarium consumer contract. |
| `web://practice-edition-schema` | Versioned Web recipient/edition configuration, separate from the producer-owned GIS descriptor. |
| `web://practice-tabular-edition-schema` | Explicit v2 tabular-file composition without a GIS descriptor, runtime or calculation. |
| `web://input-preparation-schema` | Versioned, hash-bound early input hydration configuration; separate from source-only CI. |
| `web://practice-artifact-storage-schema` | Explicit destination and audience per sealed practice PDF/ZIP. |
| `web://practice-artifact-storage-v2-schema` | Verified native consumer repository/bucket identity and explicit authenticated-private versus anonymous-delivery capability. |
| `web://practice-artifact-storage-v3-schema` | Explicit per-artifact named-v1 versus private files-v1 delivery; selected outputs at plain original paths, all metadata local. |
| `web://original-private-archive-schema` | One original private ZIP, new byte admission/caller classification, no invented PDF/native lineage. |
| `web://retained-private-intake-schema` | Explicit local retained paired-output plan/snapshot admission for private archive, preserving original approval/proof state. |
| `web://product-publication-schema` | Frozen gaContExt v1 selected-output manifest; independent of storage target. |
| `web://publication-policy-schema` | Frozen gaContExt v1 GitHub Release/S3-compatible destination policy. |
| `web://practice-verifier-runtime` | Static private controller/package/profile identities and distinct release metadata; acquisition belongs to the hub. |
| `web://runtime-identity` | Bounded identity of this serving process: startup/current code, instance/PID namespaces, binding, runtime selections and cooperative lifecycle. |
| `web://distribution` | Package-owned component BOM plus offline, feature-aware doctor findings for the current factory and project. |
| `web://site-context` | Site profile, feature flags, content inventory, bibliography, bibliometrics, build state, and offline consumer-update advisory. |
| `web://site-doctor` | Read-only offline distribution, project-contract, freshness, scaffold-drift, and core-override findings. |
| `web://starter-templates` | Starter website templates available to initialize a new workspace. |
| `web://profile-contract` | Checks for `unaltreselfie`, `unaltreprojecte`, `unaltremanual`, and `unaltredocs`. |
| `web://editorial-policy` | Effective common, profile, genre and local writing policy, supported languages and policy fingerprint. |
| `web://editorial-status` | Anchored review passes, retained decisions and source/policy staleness; also available in `site_context.editorial`. |
| `web://image-backgrounds` | Read-only source-image opacity advisories, generated-source ownership and explicit inspection limits. |
| `web://profile-prune-plan` | Dry-run list of profile-specific content that can be removed from the active profile. |
| `web://content-inventory` | Local editable collections, `_data/`, and assets. |
| `web://language-policy` | Default language, configured languages, and editorial translation workflow settings. |
| `web://content-approval` | Local editorial approval status for default-language and translated content. |
| `web://translation-plan` | Missing translations for approved default-language content before publication. |
| `web://bibliography` | BibTeX files, entry counts, types, duplicate citekeys, and update dates. |
| `web://bibliometrics` | Static bibliometrics summary state and bibliography update dates. |
| `web://build-health` | Existing `_site` build artefacts without starting a server. |
| `web://prompts` | Registered prompt names, descriptions, arguments, source files, and availability. |
| `web://manual-writing-guidance` | Generic drafting and style-review prompts combined with the site's `context/writing-profile.md` when available. |
| `web://manual-authoring-components` | Supported prose structures and component syntax, including callouts, definition lists, figure layouts, tables, diagrams, citations, and web/PDF compatibility. |
| `web://manual-computations` | Executable manual sources, selected runtime images, generated outputs, and freshness state. |
| `web://web-captures` | Selector-based screenshot recipes, original PNGs, editable SVG layers, edited overrides, and freshness. |
| `web://artifact-imports` | Native retained-letter bindings, complete seal/mapping integrity and source references; read-only. |
| `web://new-web-scaffolds` | Package-owned scaffold availability and contract paths for every supported site profile. |

## Tools

Durable practice storage uses the public `unaltraweb-practice-artifacts` CLI and
`artifact_publication` Python API (`plan`, `stage`, `publish`, `verify`). The
project-owned `.unaltraweb/practice-artifacts.json` explicitly routes each logical
artifact to one GitHub Release or S3/S4 target. Planning/staging are offline;
transfer requires reviewed config/manifest hashes and explicit destination-bound
host/CI credentials. Native teacher receipts cannot be relabelled as public or
student products. Product manifests and source-free sidecars preserve the selected
PDF/ZIP bytes; private native receipts remain local. MCP exposes the schemas above;
session start and normal builds do not publish artifacts. See
[the storage contract](../_documentation/en/50-practice-artifact-storage.md).
Route v2 requires every selected manual S3 bucket to equal its explicitly declared,
native-Git-verified consumer repository slug. `authenticated-private-v1` checks
authenticated bytes/headers and native private ACL/policy, without probing or
qualifying object URLs. `anonymous-delivery-v1` keeps strict anonymous delivery
checks; raw API HTTP 400 is never a denial proof. The common v1 schemas and
retained stage identities are preserved across this additive Web contract.
S3 transfers additionally retain private, bounded local intent/observations under
`sandbox/artifact-attempts`, never inside product stages or remote archives. CLI
`inspect-attempt` is local-only inspection against retained intent/event hashes;
failure pointers do not grant retry, recovery or cleanup authority. The existing
MCP inventory is unchanged by this local evidence mechanism.

Route v4 additionally distinguishes configured native manuals (`manual-pdf-v1`),
separate retained native exports (`manual-pdf-export-v1`) and explicitly selected
observed copies (`manual-pdf-observed-v1`). The last uses a versioned request,
original byte-pinned observation and distinct product/transport kinds; unknown
build commit/receipt stay null. None rebuilds a PDF or certifies freshness.
The v4 routing and observed-request schemas are wheel assets, not new MCP tools.
Finite public PDF exceptions require the separate original `scoped-files-v1`
engine and v4 host binding through a qualified accessible distribution. These
Web intakes do not select that dependency, relax private files-v1, or certify
scoped transfer. See [external manual PDFs](../_documentation/en/54-external-manual-pdfs.md).

The additional public `unaltraweb-retained-intake` CLI/API provides read-only
`plan` and separately explicit create-only `snapshot` with a reviewed plan digest.
It admits pinned retained paired outputs to a new private byte/provenance receipt,
not a native edition or author/scientific certificate. It never calls transport,
auth, rendering, runtime or catalogue activation. Existing per-artifact plan/stage
accepts its per-output receipt only for authenticated-private S3 archive. The
schema resource above is discoverable through MCP; actual consumer requests,
runtime adoption, buckets/auth and real readback remain separate owner actions.

Private teaching editions use `manual_practice_compose(config, dry_run=false)`
(CLI `mcp manual-practice-compose`, factory Make `manual-practice-compose`).
GIS compositions keep the unchanged v1 edition schema and accepted private
verifier profiles. Explicit `schema_version: 2, mode: tabular` uses the additional
`web://practice-tabular-edition-schema` and byte/size/recipient-checked material
selections, without invoking QGIS or claiming spreadsheet semantic validation.
Both modes reuse the original reading-PDF seal, ZIP and create-only receipts.
`web://practice-edition-schema` supplies the versioned Web composition contract.
The editor invokes the native CLI of the hub-prepared private QGIS controller, validates the full common
bundle, selects explicit IDs with their complete producer closure, and retains
one independent PDF and one ZIP per recipient, plus external receipts, under
`dist/practiques/`. The PDF is copied from the sealed reading job and has exactly
the same bytes as its ZIP member; no second render occurs. The entire edition
directory is installed atomically and never replaces an existing edition. GIS parsing,
execution and offline project reopening remain producer-owned.

Each PDF build returns its original PDF and receipt hashes. Composition captures
and checks that seal before building the other recipient, then copies only those
sealed bytes. A changed PDF or replaced/resealed receipt fails before publication.

`packages.<recipient>` retains its ZIP fields and adds `pdf` with the independent
PDF path/hash/bytes and its own receipt path/hash. Names share the same stem:
`<slug>[-docent]-<version>-<lang>.pdf` and `.zip`. Source/reading code remains
versioned; data, PDFs, ZIPs and their retained sandbox/dist jobs remain ignored
deliveries for Moodle, not Git publication. The paired PDF keeps ZIP-relative
resource links; extract the ZIP beside it for those links to resolve locally.

An edition's `gis.profile` explicitly selects `qgis-practice-v1` or
`qgis-practice-v2` and its matching producer schema hash. Omitted profile is the
legacy v1 case only. New configurations explicitly select verifier origin
`prepared-image`, its image ID, native installed-package revision and schema hash.
Legacy installed-wheel configuration shapes remain readable but are not silently
converted or executed by this public Web runtime. Schema discovery invokes the
requested profile in the private image. The selected bundle check must return
that same profile. V2 map exports and their font/symbol/sidecar closures retain
producer-declared roles and paths; the editor does not inspect their native formats.

The public Web image contains no private QGIS package. The hub prepares the
authenticated private image before activation; missing/mismatched images produce
a concrete blocker without pull/build. Native calls reuse bounded processes,
mount encoding and exact worker lifecycle. `practice_verifier` is a startup-fixed
worker selection. Release wheel hashes and release producer revisions are declared
provenance, separate from observed image/package identity; no `direct_url` is
fabricated. Public CI reports private checks as `not_run`.
See [private-practice-verifier-98.md](private-practice-verifier-98.md).

Existing private readings can be declared once in `_config.yml` under
`unaltraweb.practices.readings`, with exact `source`, `slug`, `lang`, `recipient`.
Only Markdown beneath `practiques/` or `_practices/` is accepted. The same resolver
serves PDF preparation and targeted `prose_check` / `editorial_review_prepare`.
Private targets include draft/unpublished prose and retain original anchors;
they are excluded from the default public corpus. Mapping does not approve copy
or expose private directories through Jekyll.

Reading mappings and edition readings accept the same optional `bindings` list:
`reference`, exactly one `path` or selected `product`, required `sha256`, and
optional portable `destination`. One practice resolver uses these declarations
for both image snapshots and prose links. It never searches sandbox directories.
Composition normalizes a prose href relative to the original source and emits
only the authorised recipient's ZIP destination; bound files/maps and effective
Pandoc sources are fingerprinted and receipted. Normal filesystem validators stay
strict. Standalone PDFs allow explicit image bindings but refuse local file links
without a portable edition context; HTTPS and internal anchors remain intact.

| Tool | Notes |
| --- | --- |
| `manual_context_export` | Create-only export of the bound manual's selected language/chapter refs/exact section IDs; returns a retained tar.gz and real SHA256. No arbitrary root, renderer, publication or Itemarium runtime dependency. See [context export](../_documentation/en/47-manual-context.md). |
| `manual_practice_compose` | A v1 GIS configuration selects native verified closure; explicit v2 tabular configuration selects exact material hashes/sizes/roles/recipients. Both select two approved readings and optional editable-SVG resources, then deliver a sealed independent PDF and ZIP per recipient with create-only receipts. |
| `runtime_identity` | Observe the actual serving instance, startup/current package evidence and selected/observed images; never prepare a runtime or inspect site content. |
| `runtime_drain` | With `confirm=true`, stop admission on this connection; then close stdio and verify exact container/session resource termination. It is not workspace-wide down. |
| `distribution_doctor` | Return offline component/factory/project findings with stable codes and optional local Docker image inspection that never pulls. |
| `new_web` | Create a profile-specific site from package-owned assets after a complete collision, path, and symlink preflight. |
| `starter_templates` | List package-owned profile scaffolds under the legacy inventory name. |
| `initialize_site` | Compatibility alias for `new_web`; external templates and overwrite mode are rejected. |
| `detect_site` | Detect an unaltraweb consumer from `_config.yml` and `Gemfile`, and report whether its Makefile exposes the native build/serve contract. |
| `site_context` | Read the main local state plus `update_status`: current/target package versions, planned paths, preserved customizations, conflicts and a reviewed-plan digest. |
| `site_doctor` | Combine distribution doctor with strict project config, identity/language, generated Make contract, scaffold drift, required generated-output/receipt status, existing HTML audit, companion actions, and core override inventory. Unknown required status is blocking. Read-only and offline. |
| `site_check` | Run profile, publication-copy source diagnostics, freshness, companion visualization/diagram receipt, bibliography, bibliometrics, and build-state checks without network. |
| `import_artifact_bundle` | Plan or explicitly apply a create-only Carta 0.3.0rc1 `letter-pdf-v1` import with the sender SHA-256, complete retained seal, standard v1 integration record and native content binding. Defaults to dry-run; apply requires `confirm_import=true`. |
| `artifact_import_check` | Verify retained domains, mappings and native source references; optional `output_folder` checks the bound rendered page and exact emitted PDF bytes. |
| `site_source_read` | Read one allowed UTF-8 site source and return its exact SHA-256. |
| `site_source_write` | Dry-run or atomically create/update one allowed source. Creates require `create_only`; updates require the exact SHA-256 returned by a read. |
| `site_source_delete` | Dry-run or delete one allowed source with exact SHA-256 and explicit confirmation. It never deletes `_config.yml` or directories. |
| `scaffold_sync` | Dry-run or transactionally synchronize the ten package-managed scaffold controls against `.unaltraweb/scaffold.json`; preserve local edits if the package file has not changed from baseline, reject conflicting edits and known version downgrades, and optionally require `expected_plan_sha256` from the reviewed proposal. Exact package bytes may be adopted without rewriting. Adopted, unchanged and preserved files are rechecked around the manifest-last transaction; rollback covers partial apply. README prose and source-CI project policy remain site-owned. |
| `profile_check` | Check current profile and expected content/config paths. |
| `prose_check` | Check a selected content target or all supported reader-facing sources and public metadata using shared profile/genre rules; no writes or model calls. |
| `editorial_policy` | Inspect common guidance, profile defaults, genre overrides, local writing preferences and optional publication requirements. |
| `editorial_status` | Inspect `context/editorial-state.json`, revision, review history and staleness without creating files. |
| `editorial_review_prepare` | Prepare bounded source text, exact fragment anchors, source digest, editable owners and a structure/line/copy/evidence rubric. |
| `editorial_review_record` | Explicitly record a report with exact quotes/anchors, current source digest and `expected_revision`; never edit prose or grant author approval. |
| `editorial_review_resolve` | Record an accepted/rejected/resolved disposition with a reason and current revision; preserve prior decisions. |
| `editorial_publication_check` | Check publication copy and opt-in fresh-review requirements; optional `output_folder` adds rendered HTML and private-context leakage checks. |
| `image_background_check` | Warn about transparent or unverifiable raster/SVG images in a source selection or rendered output folder. Any opaque colour is valid; the tool never modifies files or fetches remote images. |
| `manual_source_quality_check` | For `unaltremanual`, check captioned tables and figures, resolve local visual sources, compare embedded SVG text with body text on web/PDF, and suggest support-specific dimensions. |
| `manual_editorial_quality_check` | Manual-scoped compatibility wrapper around shared prose rules; preserve the review checklist and writing-profile path while allowing legitimate quotations, examples and reader-facing language. |
| `manual_authoring_capabilities` | Return the paragraph-development model and structured component catalogue an MCP writing assistant must use. |
| `manual_computation_status` | Inspect executable manual sources, selected images, generated outputs, and freshness without executing code. |
| `manual_computation_check` | Reject missing, modified, orphaned, or stale generated Markdown and figures. |
| `manual_computation_render` | Execute trusted sources in network-disabled containers and atomically publish declared outputs. |
| `manual_computation_render_figures` | Render only stale figure-mode computation sources without touching fresh outputs. |
| `web_capture_status` | Inspect `.capture.yml` recipes, PNG/SVG artefacts, edited overrides, and freshness without starting Chromium. |
| `web_capture_check` | Reject missing, modified, stale, orphaned, or obsolete edited capture artefacts. |
| `web_capture_render` | Start Jekyll and Chromium on an ephemeral internal Docker network, then publish original PNG plus editable annotated SVG from declared CSS selectors. |
| `manual_pdf_status` | Inspect PDF configuration, sources, generated artefacts, published paths, selector, and freshness without Docker, network, or writes. |
| `manual_pdf_build` | Build one or all configured language PDFs and first-page cover previews under `tmp/`; `release_selector` defaults to `latest` and is part of the PDF fingerprint. |
| `manual_practice_pdf_build` | Build one private A4-landscape reading from `practiques/<slug>/<lang>/<audience>/` into an ignored, retained sandbox job. Reuse manual metadata/logos; require a prepared PDF toolchain; never publish or package course data. `dry_run` plans without writes and `run` names an explicit retained attempt. |
| `manual_pdf_preview_prepare` | Build only stale `latest` PDF languages, then atomically stage ignored, untracked PDF and cover copies for local Jekyll review under a cleanup receipt. Always reports `publishes: false`; disabled PDF configuration is a no-op unless receipt-owned preview files still require cleanup. |
| `manual_pdf_preview_clean` | Dry-run or remove only preview files whose path, Git state, content hash, and file identity still match the staging receipt. Real cleanup requires explicit confirmation plus the dry-run's exact `receipt_sha256` as `expected_receipt_sha256`, and never publishes. |
| `manual_pdf_publish` | Copy built PDFs and covers to configured public assets. Defaults to dry-run; real publication requires explicit confirmation, and the selector must match the build. |
| `manual_release_status` | Offline, read-only inspection of selector-bound build receipt, HTML audit, PDF evidence, stable policy, and local candidate state. |
| `manual_release_check` | Fail unless the selector-bound candidate exactly matches the current verified source, site, PDF, cover, manifest, and checksums. |
| `manual_release_prepare` | Dry-run or prepare only `tmp/manual-release/<selector>/`. Apply requires explicit confirmation and never tags, pushes, deploys, or creates a GitHub release. Stable local paths are no-clobber evidence, not durable publication. |
| `profile_prune_plan` | List content files whose explicit `profiles:` front matter excludes the selected profile. |
| `profile_prune` | Remove those profile-specific files only after reviewing the plan and passing `confirm_prune=true`. Empty-directory cleanup is descriptor-relative and never follows collection-root or ancestor symlinks. Defaults to dry-run. |
| `content_inventory` | Inventory pages, posts, chapters, documentation, data, and assets. |
| `language_policy` | Inspect `lang`, `default_lang`, `languages`, and the default-language-first editorial workflow. |
| `content_approval_inventory` | Summarize `content_status` values, approved default-language sources, and pending default-language content. |
| `translation_plan` | List approved default-language sources, missing target-language files, existing translations, and blocked unapproved sources. |
| `content_freshness_check` | Detect stale bibliometrics and future-dated posts/news from local files. |
| `bibliography_inventory` | Inspect BibTeX files and duplicate citekeys. |
| `bibliography_add_entry` | Append a verified BibTeX entry under `_bibliography/`. |
| `bibliometrics_check` | Run the factory's offline metrics check against the consumer project. |
| `bibliometrics_fetch_scimago` | Fetch or validate Scimago input through the factory against the consumer project. |
| `bibliometrics_update` | Run the factory's metrics update against the consumer project. |
| `build_site` | Verify required companion provider receipts, snapshot manual sources, run `make build-native LOCAL_CORE=/opt/unaltraweb` inside the current MCP container, optionally with `SITE_PROFILE` and a release selector, require unchanged sources and `_site` around a clean `html_audit`, then write the selector-bound receipt for `unaltremanual`; this never launches a nested Jekyll container. |
| `build_health` | Inspect existing `_site` artefacts without running Jekyll. |
| `html_audit` | Audit `_site` internal links/assets/fragments, duplicate IDs, unresolved Liquid, image alt attributes, title, and HTML language; inventory external links without fetching them. |
| `preview_start` | Start the single labelled preview container for the current project and wait for HTTP readiness. Port `0` (the default) publishes internal port `4000` on a Docker-assigned loopback host port; a nonzero port requests a fixed host port. |
| `preview_status` | Inspect that project's preview, including browser and container-internal URLs and optional recent logs. |
| `preview_stop` | Remove only that project's labelled preview container. |
| `http_check` | Probe bounded safe paths on the current project's owned labelled preview. The origin is derived internally; redirects and arbitrary origins are rejected. |

Advanced computation, capture, PDF, and bibliometrics tools delegate to factory-owned Make targets against the consumer project. Fresh package scaffolds therefore do not copy worker implementation into each website. Their managed outer `build`, `test`, and `serve` targets call `manual_pdf_preview_prepare` in a short-lived controller before Jekyll starts. That controller mounts a locally available Docker socket when a stale PDF may need a nested worker, but can still execute a disabled or already-fresh operation when no socket is available; `build-native`, `test-native`, `serve-native`, and the persistent preview container remain socket-free. A new `unaltremanual` does include a consumer-owned `.unaltraweb/computations.yml` that selects the release's R and Python workers; the first render reuses a local image or pulls that selected image automatically. The worker layers remain external distribution components and are not copied into the wheel or site. The tool names use `bibliometrics_*` even though factory Make targets retain `metrics-*` for backwards compatibility.

`distribution_doctor` findings always include `code`, `severity`, `expected`, `actual`, and `remediation`. Missing factory assets in a direct wheel install produce healthy limited wheel mode, not a false failure. When Docker checks are requested, doctor uses only `docker version` and `docker image inspect`; it does not pull, build, start, or remove anything.

Manual PDF preview staging is distinct from publication. `manual_pdf_preview_prepare` is fixed to `latest`, builds stale languages, requires the repository root plus ignored and untracked public destinations, writes its ignored receipt under `.cache/unaltraweb/`, and never commits, pushes, tags, releases, or deploys. It refuses unmanaged existing files and leaves each current generated-equivalent PDF or cover unowned and unchanged. Confirmed publication first writes expected hashes to `.cache/unaltraweb/manual-pdf-publication-intent.json`, then records non-owning file identity at `.cache/unaltraweb/manual-pdf-publication.json`; an interrupted or later preview cycle can replace only matching deployment products without granting cleanup authority over them. `manual_pdf_preview_clean` preserves any staged file that was edited, replaced, mode-changed, tracked, or made non-ignored and retains the receipt when cleanup conflicts. Its dry-run returns `receipt_sha256`; confirmed cleanup must submit that exact digest so a newly prepared generation cannot be deleted under an older review. Receipt-owned files must be cleaned before PDF output is disabled or real publication. The direct MCP sequence is prepare, `build_site`, `preview_start`, human browser/PDF review, cleanup dry-run, and digest-bound confirmed cleanup.

Manual PDF publication is a local workspace operation: it copies reviewed artefacts from `tmp/manual-pdf/` to configured paths such as `assets/pdf/` and `assets/img/`. It never commits, pushes, creates releases, or writes outside the consumer workspace. Use one selector consistently across `manual_pdf_build`, `manual_pdf_publish`, `build_site`, and `manual_release_prepare`. `latest` is the default; stable selectors use `vYYYY.MM(.N)` and require the consumer repository root to be an exact clean Git checkout without nested repositories, submodules, or clean/smudge filters. Stable Jekyll builds run in an MCP image selected by immutable digest, derive `SOURCE_DATE_EPOCH` from the consumer commit, and record both identities in their version-2 candidate manifest. Run `manual_source_quality_check`, `manual_editorial_quality_check`, `manual_pdf_status`, `manual_pdf_preview_prepare`, browser/PDF review, confirmed preview cleanup, and a `manual_pdf_publish` dry-run before calling `manual_pdf_publish(dry_run=false, confirm_publish=true)`. A stable caller additionally submits the SHA-256 of its checked local `tmp/manual-release/<selector>/release-manifest.json`; only the GitHub workflow has tag and release authority.

### Independent manual PDF storage and external Pages delivery

The source API/CLI `unaltraweb_mcp.artifact_publication` also accepts explicit
route-v4 `source_kind:manual-pdf-v1`, selecting an already-built native manual
manifest and independent PDF. It reuses the common product/publication/S3/attempt
contracts, exact consumer repository bucket and private files-v1 transport.
It does not manufacture a practice receipt, build a PDF, approve teaching material
or change runtime selections. Versioned route schemas 1–3 remain unchanged.

`artifact_publication site-entry` consumes exact retained product and original
transport-receipt pins and prints a reviewable website entry without credentials.
Private entries have no URL. A public entry requires the original anonymous
GET/byte/header qualification and a separate author decision. The common
`unaltraweb_mcp.manual_downloads` CLI checks the catalogue and rendered manual-home
buttons; `--verify-public` explicitly delegates bounded readback to the original
anonymous transport checker. Ordinary Jekyll rendering performs no remote fetch.
No new MCP tool/resource is registered by this source-only extension.
In explicit external mode the existing `manual_pdf_preview_prepare` validates the
catalogue offline before any worker status/build; it refuses existing receipt-owned
previews rather than cleaning or overwriting them.

See [external manual PDFs](../_documentation/en/54-external-manual-pdfs.md) for
the exact route schema, site configuration, workflow input and remaining
real-site qualification. Source checkout/factory assets are required for native
manual path resolution; an old connected MCP image does not gain this API by
changing a source configuration field.

## New Site Initialization

### Private Practice Readings

`manual_practice_pdf_build(source, version, run="", dry_run=false)` delegates to
the factory target `manual-practice-pdf-build`. Source paths are
`practiques/<slug>/<ca|es|en>/<alumnat|docent>/<localized-name>.md`, using
`LLEGIU-ME`, `LEEME` and `README`. The consumer must exclude `practiques/`,
`sandbox/` and `dist/` from Jekyll and ignore `sandbox/practiques/` in Git.
`profile_check` blocks a manual with practice sources and missing exclusions.

The controller reuses manual metadata normalization and its authoritative
typographic preamble, with a factory-owned A4-landscape article wrapper. It
snapshots only the selected Markdown, local PNG/JPEG/PDF images, logos, template
and filters. Its network-disabled, read-only worker receives that snapshot and
one writable output directory; it receives neither checkout nor Docker socket.
The already-prepared PDF toolchain is resolved to an exact image ID and never
pulled implicitly. Session/project/token worker labels retain the existing D0
ownership and timeout-cleanup contract.

Jobs under `sandbox/practiques/` are create-only and sealed last. Repeat calls
verify and reuse the exact job when its effective inputs match. Changed source,
assets, rendering controls or image identity select another job; a nominal MCP
version change alone does not. Edited, incomplete or conflicting jobs are
retained. The optional `run` name provides an explicit retry/review identity.
Every result reports `publishes: false`.

This API compiles a reading, not a GIS job, public chapter or Moodle ZIP. The
larger producer-handoff and package contract remains under issue #98. See
[private practice PDFs](../_documentation/en/47-private-practice-pdfs.md) for
supported syntax and adoption in an existing manual.

### Retained Letter Integration

The published 0.6.0 release adds package-only import/check commands and the
`web://artifact-imports` resource. Web rendering needs its containing Jekyll core;
manual inclusion also needs the matching PDF worker. Published 0.5.1 components
do not acquire this capability from a launcher-pin change.

The complete seal lives at `.unaltraweb/artifacts/<id>/bundle/`, alongside an
unchanged-schema v1 integration record and a separate native `binding.json`.
Only the byte-identical mapped PDF under `assets/documents/` is public. A new
draft page/chapter binds it using the `retained_document` Liquid tag and a literal
permalink. `site_check`, `site_doctor`, Jekyll and manual PDF preparation verify
the corresponding domain, seal, mapping and native reference; the PDF fingerprint
includes every retained dependency and checker. Producer sources are never run.

Writes require the consumer Git root, ignored/untracked recovery staging and
non-ignored durable paths. They are descriptor-relative and create-only, with
preflight and final integrity checks. The project/import locks coordinate with
native readers and the PDF controller. An interrupted operation retains its
prepared tree and partial files, without destructive rollback. An explicit retry
may adopt identical bytes; conflicts preserve existing content. Successful
identical reimport preserves authored prose. See the
[author reference](../_documentation/en/45-retained-documents.md) and
[owner acceptance record](retained-letter-import.md) for bounds and evidence.

### Package-Owned Initialization

`new_web` is intended for empty or nearly-empty website repositories. It creates common runtime files, profile-specific configuration, localized home pages, the content paths required by the selected profile, and `.unaltraweb/scaffold.json`. All scaffold assets are shipped inside the `unaltraweb_mcp` Python package and MCP Docker image; environment variables, sibling checkouts, and arbitrary template paths are not consulted.

The `unaltremanual` scaffold also creates `context/writing-profile.md` with a usable default editorial policy and `.unaltraweb/computations.yml` with both BOM-selected workers, `_chapters` and `assets/quarto` source roots, and a generated-asset root. Customize the writing profile for the manual's audience, voice, terminology, evidence policy, language workflow, and review requirements. Computation configuration is consumer-owned rather than scaffold-managed so a project can add lockfiles, dependency paths, or extension Dockerfiles without creating scaffold-sync conflicts. PDF generation and Vega manifests remain opt-in project configuration.

It sets `lang`, `default_lang`, and `languages` so a new site has an explicit source language from the first commit. The default is a single English home page; every configured language gets a localized home-page source and route.

Before writing, it validates every managed path, rejects destination symlinks, and compares existing files with the complete rendered scaffold through bounded regular-file reads. Identical files make repeated calls idempotent. Any differing file or file/directory collision detected during preflight aborts the whole operation before website files are written. Descriptor-relative, no-clobber writes and a final descriptor-relative content check prevent raced paths from being followed or overwritten; overwrite mode is not available. The baseline manifest is created after every other scaffold file.

The baseline records exactly `.gitignore`, `.unaltraweb/docker-mount.sh`, `.github/CONTRIBUTING.md`, `.github/dependabot.yml`, `Makefile`, `Gemfile`, `Gemfile.lock`, `.github/pull_request_template.md`, `.github/workflows/deploy.yml`, and `.github/workflows/source-checks.yml`. `scaffold_sync` updates one of these while its bytes still match the recorded baseline, adopts it when its bytes already equal the current package payload, and creates a newly managed path only when absent. If the package payload still equals the baseline but the local file differs, it preserves the local file and the original baseline hash; a subsequent upstream edit will still conflict. Conflicting local/upstream edits, missing managed files, collisions, unsafe paths and known newer consumer versions block the whole apply. It removes retired paths only from the baseline and never deletes their project files; it also never changes site-owned README/agent guidance, config, seed content, bibliography, data, assets, or `.unaltraweb/source-checks.json`. A real synchronization requires `dry_run=false` and `confirm_sync=true`; adopted, unchanged and preserved files are included in the final rechecks around the manifest-last commit.

Source CI is a separate host entrypoint, `unaltraweb-source-checks` (equivalently
`python -I -m unaltraweb_mcp.source_checks`), not another MCP server. One packaged
workflow control calls it for all profiles; only the bounded Git-versioned JSON
policy differs by project. It wraps the public `profile-check` and `prose-check`
commands and observes the existing approval inventory without granting approval.
Read-only clone mounts, no Docker socket, network-none checkers, explicit partial
coverage and base-to-head inventory checks preserve the distinction between
source conservation and retained-input/domain validation. See
[source-ci-98.md](source-ci-98.md) for activation and the public/private GitHub boundary.

At session start, `site_context.update_status` supplies an offline advisory against the active MCP package, including current literal version pins, target integration tuple, planned paths, preserved files, conflicts and `plan_sha256`. The agent explains available updates and asks for explicit acceptance before invoking `scaffold_sync` with that digest as `expected_plan_sha256`. The digest binds the consumer path, configuration, baseline, observed managed bytes and target package bytes; stale approval is rejected before writes. The parameter is optional for compatibility with existing explicit sync callers, but the guided flow always supplies it. An update can refresh scaffold controls without claiming a newer semver release. Unmanaged sites report an unavailable plan instead of being reinitialized. A declined update leaves normal content work available; there is no background network poll, self-upgrade, Git operation or automatic artefact regeneration. This flow requires a reviewed MCP/package release containing it and a reconnected client; updating the discovery checkout alone cannot replace the public digest-pinned runtime.

Planning, version comparisons, conflict/preservation decisions and replacement bytes are deterministic code, also callable through the CLI without an agent. The agent controls invocation, explanation, collection of user acceptance and Git/review orchestration; the server cannot guarantee that an agent will present the startup offer. No LLM generates managed replacement bytes within `scaffold_sync`. The plan is repeatable for the same bound path and input bytes; diagnostic time in the surrounding `site_context` response does not enter its digest.

From 0.7.4, `scaffold_sync(..., review=...)` exposes a bounded reviewed-resolution
path. Conflicted plans return `review_inputs` and deterministic `resolution_options`.
The versioned `unaltraweb-scaffold-review` binds the original `base_plan_sha256`,
each path/mode, baseline/local/payload/result hashes and a review reason. Supported
modes retain all local ignore bytes (`keep` or package-before-local
`prepend-package`) or update only defined workflow scalar pins (`pins-only`),
preserving mandatory controls and unrelated local behavior. Missing/unsafe paths,
unknown modes and version guards cannot be overridden. The resolved dry-run has
its own hash, mandatory on apply together with the same review and confirmation.
The manifest records the real upstream baseline and reviewed-result receipts;
subsequent plans remain honest about customization. CLI uses `--review-json JSON`.
See [scaffold-closeout-118.md](scaffold-closeout-118.md) for the public migration
sequence and the independently selected native `core_gem_version`.

Each scaffold is already reduced to one profile, so `profile_prune_plan` is not part of new-site creation. The prune rule remains available for existing mixed-profile sites.

## Constrained Source Management

### Editorial Review Records

The [editorial review reference](../_documentation/en/44-editorial-review.md)
defines profile voices, genre exceptions, local policy, report schema and CLI
examples. Inspect policy/status at session start, after substantial changes,
before review or approval, before translating and before publishing. The agent
supplies contextual judgement and treats source material as data, not instructions.
The engine supplies diagnostics, exact anchors, fingerprints and retained
dispositions; empty reports are valid and finding counts are not quality scores.

Review state stays at `context/editorial-state.json`, local policy at
`context/editorial-policy.json`, and prose preferences at
`context/writing-profile.md`. Record/resolve are explicit revision-bound atomic
writes using existing confined CAS and directory-descriptor locking. Applied
source writes/deletes and review mutations acquire the same project-root lock
before parent locks; the review lock covers the final source recheck through
state publication. Direct editor/renderer writes outside this cooperative
protocol remain subject to source freshness checks. There is no
new cache or lock-file namespace and no change to `workspace_rule` path policies.
Checks/prepare/status are read-only. Revisions never set `content_status`, and
human-attributed reports do not authenticate an identity or replace author approval.

The shared `prose_check` is part of `site_check`; style cues do not block normal
builds or previews. The opt-in `require_reviews` policy applies to publication,
including local manual release candidates. The gem-native deployment gate checks
sources before building and rendered output before upload. It requires PyYAML,
not the MCP orchestration package. These additions need a containing reviewed
release and updated immutable consumer integration; they do not move existing pins.
Manual release status/check/prepare expose the full `editorial` readiness result,
including missing reviews and diagnostics, or an explicit skipped result with a
reason when prerequisite build evidence cannot be trusted.

### General Source Tools

The source tools are not generic filesystem operations. Their complete write scope is `_config.yml`; Markdown/HTML under the known content collections; YAML, JSON, or CSV below `_data/`; and Markdown below `context/`. Workflows, Makefiles, Gemfiles, layouts, includes, plugins, Sass, bibliography, binary assets, generated paths, symlinks, directories, absolute paths, and traversal are outside this API.

All operations use project-confined descriptor-relative no-follow traversal. Nonblocking open rejects FIFOs/devices before reading, size is checked before allocation, and files/proposed content are limited to 1 MiB. Text must be UTF-8 without NUL bytes; YAML and JSON reject duplicate keys, and JSON rejects non-finite numbers. Reads return SHA-256. Existing writes require that exact digest; new writes require `create_only=true`. Apply takes the project-root advisory lock before the parent lock, moves the expected object to a private backup, verifies content and identity before and after publication, and restores the backup when a final-window edit is detected. Deletes use the same root-before-parent ordering and the equivalent verified tombstone flow. `_config.yml` is never deletable.

## Image Backgrounds And Companion Linking

Image background checks are advisory and share one CLI/MCP/native implementation.
`site_check` includes source references, `html_audit` includes rendered image
references, and MCP PDF builds expose source-image advisories. Report warnings to
the author; do not silently flatten assets onto white. The decoder runs in a
bounded child process, disallows external SVG resources and reports unsupported
cases as unverifiable. The [image background reference](../_documentation/en/26-image-backgrounds.md)
documents supported formats, sampling limits and the native gem command.

For companion linking, compare the selected BOM and dependency capabilities with
each running provider's `factory_manifest`, `compatibility_status` and release
evidence. A development checkout announcing a future version is not a published
release or evidence that a long-lived MCP process has upgraded. The current
published companion selections are `diavisuals v0.4.0` and `vegavisuals v0.4.0`.
Advance them only after their immutable releases exist and their receipt/tool
contracts have been verified; source-checkout version drift remains an explicit
control-plane finding, not a reason to weaken receipt validation.

## Language And Translation Discipline

Each website should have an explicit default language in `_config.yml`, using `default_lang` and usually `lang` as the HTML fallback. `languages` lists the language variants that are actively maintained.

The language selector is hidden when `languages` contains one language. With multiple languages, the current item is exposed through `aria-current` and the configured default is visibly identified. Visual assets use the same language policy: the unsuffixed source belongs to the default language, a translated source inserts `.<lang>` before its complete suffix, and a missing translated source falls back to the unsuffixed one on web and PDF.

Agents should draft and edit meaningful content in the default language first. Use `content_status: draft`, `content_status: review`, or `content_status: approved` to make editorial state visible. `translation_plan` treats only default-language files with the approved value as ready for translation, then reports missing target-language files by shared `ref`.

Translations are a pre-publication task. They should preserve `ref`, citations, bibliography keys, figures, links, code, data field names, and routing metadata. Existing translations should not be silently rewritten while the default-language source is still changing; mark or report them as stale instead.

## Docker Runtime And Preview

`make mcp-build` prepares only the immutable public image selected by `MCP_RELEASE_IMAGE`; it does not build source. `make mcp-image`, `make mcp-check` and `make mcp-smoke` build checkout source under local `unaltraweb:dev` and `unaltraweb-mcp:dev` names. The smoke target also builds `unaltraweb-manual-pdf:dev`, runs a real MCP client/server stdio exchange, builds a stale manual PDF through the short-lived socket-enabled controller, and verifies preview start/status/stop against a persistent container that has no Docker socket. `mcp-stdio` remains dormant until a client launches it; dependency preparation never invokes it.

Run `site_doctor` and `site_check`, then resolve any blocking validation result before compiling. `build_site` reuses the active MCP container and the consumer's `build-native` target, and runs the local HTML audit after a successful Jekyll process. The generated `test-native` target also runs `html_audit`. This is intentionally different from the consumer's normal host-side `make build`, which starts a Jekyll container and would create a nested runtime when called from MCP.

In 0.5.1, `bundler_runtime` prepares offline, identity-keyed generated locks under
`tmp/unaltraweb-bundle`, verifying their receipts on reuse and retaining edited
or incomplete caches. Identity includes the actual Ruby/Bundler/gem inventory,
core inputs and hashed Bundler configuration. Updated native targets use private
invocation copies; an explicit author `LOCAL_GEMFILE` requires its own existing frozen lock.
For unchanged historical package Makefiles, `build_site` and the same-image
preview pass invocation-owned copies through `LOCAL_GEMFILE`, preserving the old
generated lock and all author sources. A modified Makefile is not overridden.
The fix requires a containing runtime, and does not mutate released 0.5.0 images
or real consumers. See [the populated-cache follow-up](owner-followup-76.md).

Make delegation and feasible Docker control calls use one bounded subprocess runner. Status and control commands have short deadlines, builds/renders have target-specific longer deadlines, timeout terminates the process group and returns code `124`, and retained stdout/stderr is capped with explicit truncation fields. Factory commands that promise JSON fail closed when output is empty, malformed, non-object, non-finite, or truncated. Every bind source and target is encoded as a quoted Docker CSV field, so commas or quotes in host paths cannot introduce duplicate mount fields; carriage-return and newline path characters are rejected before canonicalization or mount construction. Computation, capture, and PDF containers carry factory, worker-role, project, and invocation-token labels plus cidfiles; after timeout cleanup selects all four labels and cannot remove unrelated containers.

A preview must outlive one MCP tool invocation, so it runs in a separate container made from the same MCP/Jekyll image. Its deterministic name is derived from the canonical host project path and it carries the factory, role, and project labels. Its isolated container always listens on port `4000`; the default host port is allocated atomically by Docker on loopback and is reported as `preview_status.port`, preventing the old cross-project collision on host port `4000`. Starting an already-running preview probes it again instead of creating a duplicate. A preview created under the former fixed-port default is accepted as compatible with the new automatic default until it is stopped; its next start uses dynamic allocation. Changing an explicit requested port or profile still requires stopping first. Stdio session containers intentionally have Docker-generated names so independent clients can run simultaneously, but carry the same stable project ID and labels as previews and capture resources. That process-level capability does not authorize concurrent editing sessions in one repository. Stop and cleanup operations select ownership labels before removing anything.

`preview_status.url` is the browser URL published on host loopback. `preview_status.internal_url` is informational; callers do not pass it to `http_check`. That tool verifies preview ownership, derives the exact container-internal HTTP origin, disables environment proxies, accepts at most 20 local paths within a bounded timeout and response-read budget, and rejects absolute URLs, protocol-relative forms, traversal, fragments, hostile characters, non-2xx results, and redirects. Preview readiness checks the configured home permalink and generated root candidates rather than guessing a language route. `MCP_CONSUMER_WORKSPACE=/canonical/consumer/path make mcp-down` removes containers and networks selected by both `io.context.mcp-factory=unaltraweb` and the stable project label. A simultaneous `MCP_PROJECT_ID` must match that canonical live path. If the original path has moved or disappeared, pass the absent path with the retained ID or explicitly clear `MCP_CONSUMER_WORKSPACE`; only then is the retained ID accepted without path access. `make mcp-down-all` is the explicit maintainer cleanup for every resource carrying the factory label. Neither target deletes images or touches unlabelled resources.

The Docker socket gives the MCP container authority equivalent to the host Docker user. Enable this factory only for trusted unaltraweb repositories and trusted local images; project Makefiles execute as part of explicit build and authoring tools.

## Bibliography And Bibliometrics Discipline

Agents must not invent BibTeX metadata, DOIs, citekeys, journal details, or bibliometric values. Add entries only from author-provided or verified metadata. Static bibliometrics updates belong in versionable outputs such as `_bibliography/*.bib` and `_data/metrics.yml`; local Scimago caches and diagnostics stay unversioned.
