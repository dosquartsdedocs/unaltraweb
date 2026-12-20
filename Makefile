PYTHON ?= python3
override PROJECT := $${MCP_CONSUMER_WORKSPACE:?MCP_CONSUMER_WORKSPACE is required}
override PROJECT_ROOT := $(PROJECT)
MCP_RUNTIME_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb:0.9.3
MCP_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb-mcp:0.9.3
MCP_RELEASE_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb-mcp@sha256:29b1559b4e91b98247baf227039dc553da504e9df1972299bcbb20a2ed5b029c
MCP_DOCKER_BUILD_NETWORK ?= default
INIT_SITE_PROFILE ?= unaltreselfie
NEW_WEB_PROFILE ?= unaltreselfie
SITE_PROFILE ?=
SITE_TITLE ?=
BASEURL ?=
URL ?=
DEFAULT_LANG ?=
LANGUAGES ?=
METRICS_ARGS ?=
SCIMAGO_INPUT ?=
COMPUTE_PYTHON_IMAGE ?=
COMPUTE_R_IMAGE ?=
COMPUTE_SOURCE ?=
COMPUTE_CONFIRM_OVERWRITE ?= 0
COMPUTE_STALE_ONLY ?= 0
COMPUTE_MODE ?=
COMPUTE_SCRIPT := $(CURDIR)/scripts/computations/render.py
DOCKER_MOUNT_SCRIPT := $(CURDIR)/scripts/unaltraweb-docker-mount.sh
COMPUTE_PYTHON_LOCAL_IMAGE ?= unaltraweb-compute-python:dev
COMPUTE_R_LOCAL_IMAGE ?= unaltraweb-compute-r:dev
COMPUTE_DOCKER_BUILD_NETWORK ?= default
COMPUTE_CPUS ?= 4
COMPUTE_MEMORY ?= 8g
COMPUTE_PIDS_LIMIT ?= 512
RSTUDIO_PORT ?= 8787
WEB_CAPTURE_SOURCE ?=
WEB_CAPTURE_BASE_URL ?=
WEB_CAPTURE_DOCKER_NETWORK ?=
WEB_CAPTURE_SERVICE_HOST ?=
WEB_CAPTURE_CONFIRM_OVERWRITE ?= 0
WEB_CAPTURE_SCRIPT := $(CURDIR)/scripts/web_captures/render.py
WEB_CAPTURE_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb-web-capture@sha256:0bf1bc67fe63e1440bffe708a168beefa11c54441650a871ab99380d362f7c1e
WEB_CAPTURE_DEV_IMAGE ?= unaltraweb-web-capture:dev
WEB_CAPTURE_DOCKER_BUILD_NETWORK ?= default
VEGAVISUALS_CLI ?=
DOCKER_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb:0.9.3
MANUAL_PDF_IMAGE ?= ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:ebf0a1189faf2f7ca8814e0ee145bd7108fc4cf55bc81765458fc4ac0312e081
MANUAL_PDF_DEV_IMAGE ?= unaltraweb-manual-pdf:dev
MCP_SMOKE_MANUAL_PDF_IMAGE ?= $(MANUAL_PDF_IMAGE)
MCP_SMOKE_PROJECT ?=
override MCP_SMOKE_PROJECT := $(value MCP_SMOKE_PROJECT)
export MCP_SMOKE_PROJECT
MANUAL_PDF_LANG ?=
PRACTICE_SOURCE ?=
PRACTICE_VERSION ?=
PRACTICE_RUN ?=
PRACTICE_DRY_RUN ?= 0
override PRACTICE_SOURCE := $(value PRACTICE_SOURCE)
override PRACTICE_VERSION := $(value PRACTICE_VERSION)
override PRACTICE_RUN := $(value PRACTICE_RUN)
override PRACTICE_DRY_RUN := $(value PRACTICE_DRY_RUN)
export PRACTICE_SOURCE PRACTICE_VERSION PRACTICE_RUN PRACTICE_DRY_RUN
PRACTICE_EDITION_CONFIG ?=
override PRACTICE_EDITION_CONFIG := $(value PRACTICE_EDITION_CONFIG)
export PRACTICE_EDITION_CONFIG
INPUT_PREPARATION_CONFIG ?= .unaltraweb/input-preparation.json
INPUT_PREPARATION_SHA256 ?=
INPUT_PREPARATION_FETCH ?= 0
override INPUT_PREPARATION_CONFIG := $(value INPUT_PREPARATION_CONFIG)
override INPUT_PREPARATION_SHA256 := $(value INPUT_PREPARATION_SHA256)
override INPUT_PREPARATION_FETCH := $(value INPUT_PREPARATION_FETCH)
export INPUT_PREPARATION_CONFIG INPUT_PREPARATION_SHA256 INPUT_PREPARATION_FETCH
PRACTICE_ARTIFACT_CONFIG ?= .unaltraweb/practice-artifacts.json
PRACTICE_ARTIFACT_SHA256 ?=
PRACTICE_ARTIFACT_ID ?=
PRACTICE_ARTIFACT_STAGE ?=
override PRACTICE_ARTIFACT_CONFIG := $(value PRACTICE_ARTIFACT_CONFIG)
override PRACTICE_ARTIFACT_SHA256 := $(value PRACTICE_ARTIFACT_SHA256)
override PRACTICE_ARTIFACT_ID := $(value PRACTICE_ARTIFACT_ID)
override PRACTICE_ARTIFACT_STAGE := $(value PRACTICE_ARTIFACT_STAGE)
export PRACTICE_ARTIFACT_CONFIG PRACTICE_ARTIFACT_SHA256 PRACTICE_ARTIFACT_ID PRACTICE_ARTIFACT_STAGE
override PRODUCT_FUNCTION := $(value PRODUCT_FUNCTION)
override PRODUCT_POLICY_SHA256 := $(value PRODUCT_POLICY_SHA256)
override PRODUCT_MANIFEST := $(value PRODUCT_MANIFEST)
override PRODUCT_MANIFEST_SHA256 := $(value PRODUCT_MANIFEST_SHA256)
export PRODUCT_FUNCTION PRODUCT_POLICY_SHA256 PRODUCT_MANIFEST PRODUCT_MANIFEST_SHA256
MANUAL_PDF_PUBLISH_DRY_RUN ?= 1
MANUAL_PDF_CONFIRM_PUBLISH ?= 0
MANUAL_PDF_PUBLICATION_INTENT_SHA256 ?=
MANUAL_PDF_PREVIEW_CLEAN_DRY_RUN ?= 1
MANUAL_PDF_PREVIEW_CONFIRM_CLEAN ?= 0
MANUAL_PDF_PREVIEW_RECEIPT_SHA256 ?=
MANUAL_RELEASE_SELECTOR ?= latest
MANUAL_RELEASE_DRY_RUN ?= 1
MANUAL_RELEASE_CONFIRM_PREPARE ?= 0
override MANUAL_RELEASE_SELECTOR := $(value MANUAL_RELEASE_SELECTOR)
override MANUAL_RELEASE_DRY_RUN := $(value MANUAL_RELEASE_DRY_RUN)
override MANUAL_RELEASE_CONFIRM_PREPARE := $(value MANUAL_RELEASE_CONFIRM_PREPARE)
override MANUAL_PDF_PREVIEW_CLEAN_DRY_RUN := $(value MANUAL_PDF_PREVIEW_CLEAN_DRY_RUN)
override MANUAL_PDF_PREVIEW_CONFIRM_CLEAN := $(value MANUAL_PDF_PREVIEW_CONFIRM_CLEAN)
override MANUAL_PDF_PREVIEW_RECEIPT_SHA256 := $(value MANUAL_PDF_PREVIEW_RECEIPT_SHA256)
override MANUAL_PDF_LANG := $(value MANUAL_PDF_LANG)
override MANUAL_PDF_PUBLISH_DRY_RUN := $(value MANUAL_PDF_PUBLISH_DRY_RUN)
override MANUAL_PDF_CONFIRM_PUBLISH := $(value MANUAL_PDF_CONFIRM_PUBLISH)
override MANUAL_PDF_PUBLICATION_INTENT_SHA256 := $(value MANUAL_PDF_PUBLICATION_INTENT_SHA256)
export MANUAL_RELEASE_SELECTOR MANUAL_PDF_LANG MANUAL_PDF_PUBLISH_DRY_RUN MANUAL_PDF_CONFIRM_PUBLISH MANUAL_PDF_PUBLICATION_INTENT_SHA256 MANUAL_PDF_PREVIEW_CLEAN_DRY_RUN MANUAL_PDF_PREVIEW_CONFIRM_CLEAN MANUAL_PDF_PREVIEW_RECEIPT_SHA256
UNALTRAWEB_WORKER_ROLE ?=
UNALTRAWEB_WORKER_PROJECT ?=
UNALTRAWEB_WORKER_TOKEN ?=
WORKER_LABEL_ARGS = $(if $(strip $(UNALTRAWEB_WORKER_TOKEN)),--label "io.context.mcp-factory=unaltraweb" --label "io.context.mcp-role=$(UNALTRAWEB_WORKER_ROLE)" --label "io.context.mcp-project=$(UNALTRAWEB_WORKER_PROJECT)" --label "io.context.mcp-worker-token=$(UNALTRAWEB_WORKER_TOKEN)",) $(if $(strip $(UNALTRAWEB_RUNTIME_SESSION)),--label "io.context.mcp-session=$(UNALTRAWEB_RUNTIME_SESSION)",)
DOCS_CONTAINER ?= unaltraweb-docs-local
DOCS_HOST ?= 0.0.0.0
DOCS_PORT ?= 4000
PUBLISH_REMOTE ?= origin
PUBLISH_BRANCH ?= gh-pages
PUBLISH_SOURCE ?= tmp/docs-site
PUBLISH_WORKTREE ?= tmp/publish-$(PUBLISH_BRANCH)
PUBLISH_DRY_RUN ?= 0
LOCAL_UID ?= $(shell id -u)
LOCAL_GID ?= $(shell id -g)

ifneq ($(filter mcp-stdio,$(MAKECMDGOALS)),)
ifneq ($(origin MCP_CONSUMER_WORKSPACE),environment)
ifneq ($(origin MCP_CONSUMER_WORKSPACE),environment override)
$(error MCP_CONSUMER_WORKSPACE must be inherited through the process environment)
endif
endif
endif

SCIMAGO_ARGS :=
ifneq ($(strip $(SCIMAGO_INPUT)),)
SCIMAGO_ARGS += --input "$(SCIMAGO_INPUT)"
endif

.PHONY: distribution-check distribution-release-check distribution-doctor workflow-check wheel-check gem-check reproducible-site-check docs-build docs-serve docs-publish docs-down metrics-scimago-fetch metrics-update metrics-update-all metrics-check manual-pdf-image manual-pdf-image-dev manual-pdf-preflight manual-pdf-status manual-pdf-check manual-pdf-build manual-pdf-publish manual-pdf-publish-worker manual-pdf-sync manual-release-status manual-release-check manual-release-prepare manual-compute-status manual-compute-check manual-compute-render manual-compute-render-figures manual-compute-image-python manual-compute-image-r manual-compute-images manual-compute-rstudio compute-base-image-python compute-base-image-r web-capture-status web-capture-check web-capture-render web-capture-image visualization-status visualization-check visualization-render
.PHONY: manual-practice-pdf-build
.PHONY: manual-practice-compose
.PHONY: manual-inputs-prepare
.PHONY: practice-artifact-plan practice-artifact-stage
.PHONY: manual-product-plan
.PHONY: mcp-runtime-image mcp-image mcp-build mcp-check mcp-smoke mcp-smoke-prebuilt mcp-stdio mcp-down mcp-down-all mcp-list-tools mcp-starter-templates mcp-new-web mcp-initialize-site mcp-site-context mcp-profile-check mcp-manual-source-quality-check mcp-manual-editorial-quality-check mcp-manual-authoring-capabilities mcp-manual-computation-status mcp-manual-computation-check mcp-manual-computation-render mcp-manual-computation-render-figures mcp-web-capture-status mcp-web-capture-check mcp-web-capture-render mcp-manual-pdf-status mcp-manual-pdf-build mcp-manual-pdf-preview-prepare mcp-manual-pdf-preview-clean mcp-manual-pdf-publish mcp-manual-release-status mcp-manual-release-check mcp-manual-release-prepare mcp-profile-prune-plan mcp-profile-prune mcp-content-inventory mcp-language-policy mcp-content-approval-inventory mcp-translation-plan mcp-bibliography-inventory mcp-bibliometrics-check mcp-build-health

REPOSITORY_CONTEXT_TARGETS := distribution-doctor manual-compute-status manual-compute-check manual-compute-render manual-compute-render-figures manual-compute-image-python manual-compute-image-r manual-compute-images manual-compute-rstudio web-capture-status web-capture-check web-capture-render visualization-status visualization-check visualization-render manual-pdf-preflight manual-pdf-status manual-pdf-check manual-pdf-build manual-pdf-publish manual-pdf-sync manual-release-status manual-release-check manual-release-prepare metrics-scimago-fetch metrics-update metrics-update-all metrics-check
$(REPOSITORY_CONTEXT_TARGETS): override PROJECT = $${MCP_CONSUMER_WORKSPACE:-$$PWD}
$(REPOSITORY_CONTEXT_TARGETS): override PROJECT_ROOT = $${MCP_CONSUMER_WORKSPACE:-$$PWD}

distribution-check: ## Validate component/version parity, release selections, and the wheel boundary
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) scripts/validate_distribution.py

manual-inputs-prepare: ## Explicit pinned input hydration/check; never render or run consumer scripts
	@set --; case "$$INPUT_PREPARATION_FETCH" in 1) set -- --fetch;; 0) set -- --check;; *) printf '%s\n' 'INPUT_PREPARATION_FETCH must be 0 or 1' >&2; exit 1;; esac; PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.input_preparation --project "$(PROJECT)" --config "$$INPUT_PREPARATION_CONFIG" --sha256 "$$INPUT_PREPARATION_SHA256" "$$@"

practice-artifact-plan practice-artifact-stage: ## Plan/stage one explicitly routed practice artifact, offline
	@set --; if test "$@" = practice-artifact-stage; then set -- --stage "$$PRACTICE_ARTIFACT_STAGE"; fi; PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.artifact_publication "$(@:practice-artifact-%=%)" --project "$(PROJECT)" --config "$$PRACTICE_ARTIFACT_CONFIG" --sha256 "$$PRACTICE_ARTIFACT_SHA256" --artifact "$$PRACTICE_ARTIFACT_ID" "$$@"

manual-product-plan: ## Inspect the bound manual's routes or a selected product without network access
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-product-plan --function "$$PRODUCT_FUNCTION" --expected-sha256 "$$PRODUCT_POLICY_SHA256" --manifest "$$PRODUCT_MANIFEST" --manifest-sha256 "$$PRODUCT_MANIFEST_SHA256" --assessment "$$PRODUCT_ASSESSMENT" --assessment-sha256 "$$PRODUCT_ASSESSMENT_SHA256"

distribution-release-check: ## Require every selected component to be ready for coordinated publication
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) scripts/validate_distribution.py --require-release-ready

distribution-doctor: ## Inspect the selected distribution and PROJECT without network access
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli doctor --project "$(PROJECT)"

workflow-check: ## Validate GitHub Actions syntax and publication safety gates
	@$(PYTHON) scripts/validate_workflows.py

wheel-check: ## Build and exercise a clean factory-free wheel install
	@$(PYTHON) scripts/test_wheel_install.py

gem-check: ## Build the gem and verify its package-owned contract files
	@$(PYTHON) scripts/test_gem_build.py

reproducible-site-check: ## Build the same fixed-epoch Jekyll fixture twice and compare every output
	@DOCKER_IMAGE="$(DOCKER_IMAGE)" $(PYTHON) scripts/test_reproducible_jekyll_build.py

mcp-runtime-image mcp-image mcp-check mcp-smoke: MCP_RUNTIME_IMAGE = unaltraweb:dev
mcp-runtime-image mcp-image mcp-check mcp-smoke: MCP_IMAGE = unaltraweb-mcp:dev
mcp-smoke: MCP_SMOKE_MANUAL_PDF_IMAGE = $(MANUAL_PDF_DEV_IMAGE)

mcp-runtime-image: ## Build the local development Jekyll runtime used by the MCP
	docker build --network "$(MCP_DOCKER_BUILD_NETWORK)" -t "$(MCP_RUNTIME_IMAGE)" .

mcp-image: mcp-runtime-image ## Build the local development FastMCP control plane
	docker build --network "$(MCP_DOCKER_BUILD_NETWORK)" --build-arg "UNALTRAWEB_RUNTIME_IMAGE=$(MCP_RUNTIME_IMAGE)" -t "$(MCP_IMAGE)" -f Dockerfile.mcp .

mcp-build: ## Prepare the reviewed release image used by MCP sessions, builds, and previews
	@docker image inspect "$(MCP_RELEASE_IMAGE)" >/dev/null 2>&1 || docker pull "$(MCP_RELEASE_IMAGE)" >/dev/null

mcp-check: mcp-image ## Verify the Dockerized MCP CLI contract
	docker run --rm --entrypoint unaltraweb-mcp "$(MCP_IMAGE)" version

mcp-smoke: mcp-image manual-pdf-image-dev ## Build and prove a real MCP stdio connection
	@$(MAKE) --silent --no-print-directory mcp-smoke-prebuilt MCP_IMAGE="$(MCP_IMAGE)" MCP_SMOKE_MANUAL_PDF_IMAGE="$(MCP_SMOKE_MANUAL_PDF_IMAGE)"

mcp-smoke-prebuilt: ## Prove a real MCP stdio connection using the selected prebuilt MCP image
	docker run --rm --user "$(LOCAL_UID):$(LOCAL_GID)" -e HOME=/tmp --entrypoint python3 "$(MCP_IMAGE)" /opt/unaltraweb/test/mcp_smoke.py
	@mkdir -p "$(CURDIR)/tmp"
	@project="$${MCP_SMOKE_PROJECT:-}"; \
	if test -n "$$project"; then mkdir -- "$$project" || exit $$?; \
	else project=$$(mktemp -d "$(CURDIR)/tmp/mcp-preview-smoke.XXXXXX") || exit $$?; fi; \
	project=$$(realpath -e -- "$$project") || exit $$?; \
	docker_socket="$${UNALTRAWEB_DOCKER_SOCKET:-/var/run/docker.sock}"; socket_group=$$(stat -c '%g' "$$docker_socket"); \
	image_id=$$(docker image inspect --format '{{.Id}}' "$(MCP_IMAGE)"); \
	socket_mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$docker_socket" /var/run/docker.sock); \
	project_mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$project" /workspace); \
	mirror_mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$project" "$$project"); \
	docker run --rm --user "$(LOCAL_UID):$(LOCAL_GID)" --group-add "$$socket_group" \
	  -e HOME=/tmp -e "UNALTRAWEB_DOCKER_ROOT=$$project" \
	  -e "UNALTRAWEB_PROJECT_USER=$(LOCAL_UID):$(LOCAL_GID)" -e "UNALTRAWEB_MCP_IMAGE=$$image_id" \
	  -e "MANUAL_PDF_IMAGE=$(MCP_SMOKE_MANUAL_PDF_IMAGE)" \
	  --mount "$$socket_mount" \
	  --mount "$$project_mount" --mount "$$mirror_mount" -w /workspace \
	  --entrypoint python3 "$$image_id" /opt/unaltraweb/test/mcp_preview_smoke.py

mcp-stdio: ## Serve MCP_CONSUMER_WORKSPACE through the Dockerized stdio MCP
	@test -n "$${MCP_CONSUMER_WORKSPACE:-}" || { printf '%s\n' 'MCP_CONSUMER_WORKSPACE is required' >&2; exit 2; }
	@exec "$(CURDIR)/scripts/unaltraweb-mcp-bootstrap.sh" --image "$(MCP_RELEASE_IMAGE)"

mcp-down: ## Remove MCP resources owned by MCP_CONSUMER_WORKSPACE or MCP_PROJECT_ID
	@exec "$(CURDIR)/scripts/unaltraweb-mcp-cleanup.sh"

mcp-down-all: ## Remove all MCP resources owned by this factory (maintainers only)
	@containers="$$(docker ps -aq --filter "label=io.context.mcp-factory=unaltraweb")" || exit $$?; \
	if [ -n "$$containers" ]; then docker rm -f $$containers || exit $$?; fi; \
	networks="$$(docker network ls -q --filter "label=io.context.mcp-factory=unaltraweb")" || exit $$?; \
	if [ -n "$$networks" ]; then docker network rm $$networks; fi

mcp-list-tools: ## List MCP resources, prompts, and tools exposed by this factory
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp list-tools

mcp-starter-templates: ## List starter website templates available to initialize PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp starter-templates

mcp-new-web: ## Create PROJECT from the package-owned scaffold for NEW_WEB_PROFILE
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" new-web --site-profile "$(NEW_WEB_PROFILE)" --title "$(SITE_TITLE)" --baseurl "$(BASEURL)" --url "$(URL)" --default-lang "$(DEFAULT_LANG)" --languages "$(LANGUAGES)"

mcp-initialize-site: ## Compatibility alias for package-owned website creation
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp initialize-site --site-profile "$(INIT_SITE_PROFILE)" --title "$(SITE_TITLE)" --baseurl "$(BASEURL)" --url "$(URL)" --default-lang "$(DEFAULT_LANG)" --languages "$(LANGUAGES)"

mcp-site-context: ## Print JSON site context for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp site-context

mcp-profile-check: ## Print JSON profile contract checks for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp profile-check

mcp-manual-source-quality-check: ## Print JSON manual source hygiene checks for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-source-quality-check

mcp-manual-editorial-quality-check: ## Print JSON publishable-prose checks for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-editorial-quality-check

mcp-manual-authoring-capabilities: ## Print supported manual component syntax and compatibility
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-authoring-capabilities

mcp-manual-computation-status: ## Inspect executable manual sources and generated artefacts
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-computation-status --source "$(COMPUTE_SOURCE)"

mcp-manual-computation-check: ## Fail when executable manual results are stale
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-computation-check --source "$(COMPUTE_SOURCE)"

mcp-manual-computation-render: ## Execute and publish versioned manual computation outputs
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-computation-render --source "$(COMPUTE_SOURCE)" $(if $(filter 1 true TRUE yes YES y Y,$(COMPUTE_CONFIRM_OVERWRITE)),--confirm-overwrite,) $(if $(filter 1 true TRUE yes YES y Y,$(COMPUTE_STALE_ONLY)),--stale-only,)

mcp-manual-computation-render-figures: ## Render all stale figure-only computation outputs without touching fresh or unmanaged files
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-computation-render-figures

mcp-web-capture-status: ## Inspect web capture recipes and generated artefacts
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp web-capture-status --source "$(WEB_CAPTURE_SOURCE)"

mcp-web-capture-check: ## Fail when web capture artefacts are stale
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp web-capture-check --source "$(WEB_CAPTURE_SOURCE)"

mcp-web-capture-render: ## Start an isolated preview and publish annotated SVG artefacts
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp web-capture-render --source "$(WEB_CAPTURE_SOURCE)" $(if $(filter 1 true TRUE yes YES y Y,$(WEB_CAPTURE_CONFIRM_OVERWRITE)),--confirm-overwrite,)

mcp-manual-pdf-status: ## Inspect manual PDF state for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-pdf-status --language "$(MANUAL_PDF_LANG)"

mcp-manual-pdf-build: ## Build the manual PDF for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-pdf-build --language "$(MANUAL_PDF_LANG)"

manual-practice-compose: export MANUAL_PDF_IMAGE := $(value MANUAL_PDF_IMAGE)
manual-practice-compose: ## Compose private recipient ZIPs from a consumer edition configuration
	@PYTHONPATH="$(CURDIR)/src" python3 -m unaltraweb_mcp.cli mcp manual-practice-compose --config "$${PRACTICE_EDITION_CONFIG}" $(if $(filter 1 true TRUE yes YES,$(PRACTICE_DRY_RUN)),--dry-run,)

manual-practice-pdf-build: export MANUAL_PDF_IMAGE := $(value MANUAL_PDF_IMAGE)
manual-practice-pdf-build: ## Build one private practice reading or annual practical exam PDF
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) "$(CURDIR)/scripts/manual/practice_pdf.py" --project "$(PROJECT)"

mcp-manual-pdf-preview-prepare: ## Stage ignored PDF and cover copies for local Jekyll review
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-pdf-preview-prepare

mcp-manual-pdf-preview-clean: ## Dry-run cleanup of receipt-owned PDF preview copies
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-pdf-preview-clean $(if $(filter 0 false FALSE no NO n N,$(MANUAL_PDF_PREVIEW_CLEAN_DRY_RUN)),--apply,) $(if $(filter 1 true TRUE yes YES y Y,$(MANUAL_PDF_PREVIEW_CONFIRM_CLEAN)),--confirm-clean,) --expected-receipt-sha256 "$${MANUAL_PDF_PREVIEW_RECEIPT_SHA256}"

mcp-manual-pdf-publish: ## Dry-run manual PDF publication for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-pdf-publish --language "$(MANUAL_PDF_LANG)"

mcp-manual-release-status: ## Inspect local manual release readiness without publishing
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-release-status

mcp-manual-release-check: ## Require a current verified local manual release candidate
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-release-check

mcp-manual-release-prepare: ## Dry-run local manual release preparation unless explicitly confirmed
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp manual-release-prepare $(if $(filter 0 false FALSE no NO n N,$(MANUAL_RELEASE_DRY_RUN)),--apply,) $(if $(filter 1 true TRUE yes YES y Y,$(MANUAL_RELEASE_CONFIRM_PREPARE)),--confirm-prepare,)

mcp-profile-prune-plan: ## Print JSON dry-run prune candidates for the active or selected profile
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp profile-prune-plan --site-profile "$(SITE_PROFILE)"

mcp-profile-prune: ## Dry-run profile prune; use the MCP tool with confirm_prune for destructive runs
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp profile-prune --site-profile "$(SITE_PROFILE)"

mcp-content-inventory: ## Print JSON content inventory for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp content-inventory

mcp-language-policy: ## Print JSON default language and translation workflow settings for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp language-policy

mcp-content-approval-inventory: ## Print JSON editorial approval state for PROJECT content
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp content-approval-inventory

mcp-translation-plan: ## Print JSON missing translations for approved default-language content
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp translation-plan

mcp-bibliography-inventory: ## Print JSON bibliography inventory for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp bibliography-inventory

mcp-bibliometrics-check: ## Run the offline bibliometrics check for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp bibliometrics-check

mcp-build-health: ## Inspect existing _site build artefacts for PROJECT
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT)" mcp build-health

manual-compute-status: ## Inspect executable manual sources and generated artefacts
	@COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" $(PYTHON) "$(COMPUTE_SCRIPT)" status --project "$(PROJECT_ROOT)" $(if $(strip $(COMPUTE_SOURCE)),--source "$(COMPUTE_SOURCE)",) $(if $(strip $(COMPUTE_MODE)),--mode "$(COMPUTE_MODE)",)

manual-compute-check: ## Fail when executable manual results are stale
	@COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" $(PYTHON) "$(COMPUTE_SCRIPT)" check --project "$(PROJECT_ROOT)" $(if $(strip $(COMPUTE_SOURCE)),--source "$(COMPUTE_SOURCE)",) $(if $(strip $(COMPUTE_MODE)),--mode "$(COMPUTE_MODE)",)

manual-compute-render: ## Execute sources and atomically publish Markdown and figures
	@set -e; \
	runtime_dir="$(PROJECT_ROOT)/tmp/.unaltraweb/computations"; \
	mkdir -p "$$runtime_dir"; runtime_script=$$(mktemp "$$runtime_dir/render.XXXXXX"); cp "$(COMPUTE_SCRIPT)" "$$runtime_script"; \
	results=$$(mktemp); cidfiles=""; trap 'rm -f "$$results" "$$runtime_script" $$cidfiles' EXIT; \
	project_mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$(PROJECT_ROOT)" /project); \
	runtime_mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$runtime_script" /opt/unaltraweb/computations/render.py readonly); \
	status=$$(COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" $(PYTHON) "$(COMPUTE_SCRIPT)" status --project "$(PROJECT_ROOT)" $(if $(strip $(COMPUTE_SOURCE)),--source "$(COMPUTE_SOURCE)",) $(if $(strip $(COMPUTE_MODE)),--mode "$(COMPUTE_MODE)",)); \
	engines=$$(printf '%s' "$$status" | $(PYTHON) -c 'import json,sys; data=json.load(sys.stdin); print(" ".join(f"{engine}={image}" for engine,image in sorted({(item["engine"], item["image"]["image"]) for item in data["sources"]})))'); \
	for selection in $$engines; do \
	  engine=$${selection%%=*}; image=$${selection#*=}; \
	  python_image="$(COMPUTE_PYTHON_IMAGE)"; r_image="$(COMPUTE_R_IMAGE)"; \
	  if test "$$engine" = "r"; then r_image="$$image"; else python_image="$$image"; fi; \
	  if ! docker image inspect "$$image" >/dev/null 2>&1; then \
	    if test "$${UNALTRAWEB_MANAGED_RUNTIME:-0}" = 1; then printf '%s\n' 'Selected computation image is not prepared; managed execution never builds or pulls' >&2; exit 1; fi; \
	    COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" COMPUTE_DOCKER_BUILD_NETWORK="$(COMPUTE_DOCKER_BUILD_NETWORK)" $(PYTHON) "$(COMPUTE_SCRIPT)" image --project "$(PROJECT_ROOT)" --engine "$$engine" >/dev/null; \
	  fi; \
	  identity=$$(docker image inspect "$$image" --format '{{.Id}}'); \
	  digest=$$(docker image inspect "$$image" --format '{{join .RepoDigests ","}}'); \
	  set --; if test -n "$(UNALTRAWEB_WORKER_TOKEN)"; then cidfile="$$runtime_dir/worker-$(UNALTRAWEB_WORKER_TOKEN)-$$engine.cid"; rm -f "$$cidfile"; cidfiles="$$cidfiles $$cidfile"; set -- --cidfile "$$cidfile"; fi; \
	  docker run --rm --pull never "$$@" $(WORKER_LABEL_ARGS) --user "$(LOCAL_UID):$(LOCAL_GID)" --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit "$(COMPUTE_PIDS_LIMIT)" --cpus "$(COMPUTE_CPUS)" --memory "$(COMPUTE_MEMORY)" --tmpfs /tmp:rw,noexec,nosuid,size=1g \
	    -e HOME=/tmp -e COMPUTE_PYTHON_IMAGE="$$python_image" -e COMPUTE_R_IMAGE="$$r_image" \
	    -e UNALTRAWEB_COMPUTE_IMAGE_ID="$$identity" -e UNALTRAWEB_COMPUTE_IMAGE_DIGEST="$$digest" \
	    --mount "$$project_mount" \
	    --mount "$$runtime_mount" \
	    -w /project --entrypoint python3 "$$identity" \
	    /opt/unaltraweb/computations/render.py render --project /project --engine "$$engine" $(if $(strip $(COMPUTE_SOURCE)),--source "$(COMPUTE_SOURCE)",) $(if $(filter 1 true TRUE yes YES y Y,$(COMPUTE_CONFIRM_OVERWRITE)),--confirm-overwrite,) $(if $(filter 1 true TRUE yes YES y Y,$(COMPUTE_STALE_ONLY)),--stale-only,) $(if $(strip $(COMPUTE_MODE)),--mode "$(COMPUTE_MODE)",) >> "$$results"; \
	done; \
	if test -z "$(strip $(COMPUTE_SOURCE))"; then $(PYTHON) "$(COMPUTE_SCRIPT)" prune --project "$(PROJECT_ROOT)" >/dev/null; fi; \
	$(PYTHON) -c 'import json,sys; text=open(sys.argv[1], encoding="utf-8").read(); decoder=json.JSONDecoder(); items=[]; index=0; exec("while index < len(text):\n index += len(text[index:]) - len(text[index:].lstrip())\n if index >= len(text): break\n item,index = decoder.raw_decode(text,index)\n items.append(item)"); rendered=[entry for item in items for entry in item.get("rendered", [])]; print(json.dumps({"project":sys.argv[2],"rendered":rendered,"rendered_count":len(rendered),"ok":all(item.get("ok",False) for item in items)}, indent=2))' "$$results" "$(PROJECT_ROOT)"

manual-compute-render-figures: override COMPUTE_STALE_ONLY := 1
manual-compute-render-figures: override COMPUTE_MODE := figure
manual-compute-render-figures: manual-compute-render ## Render only stale figure-mode computation sources

manual-compute-image-python: ## Build or pull the selected Python computation image
	@COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" COMPUTE_DOCKER_BUILD_NETWORK="$(COMPUTE_DOCKER_BUILD_NETWORK)" $(PYTHON) "$(COMPUTE_SCRIPT)" image --project "$(PROJECT_ROOT)" --engine python

manual-compute-image-r: ## Build or pull the selected R computation image
	@COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" COMPUTE_DOCKER_BUILD_NETWORK="$(COMPUTE_DOCKER_BUILD_NETWORK)" $(PYTHON) "$(COMPUTE_SCRIPT)" image --project "$(PROJECT_ROOT)" --engine r

manual-compute-images: manual-compute-image-python manual-compute-image-r

compute-base-image-python: ## Build the reusable local Python computation image
	docker build --network "$(COMPUTE_DOCKER_BUILD_NETWORK)" -f scripts/computations/python/Dockerfile -t "$(COMPUTE_PYTHON_LOCAL_IMAGE)" .

compute-base-image-r: ## Build the reusable local R computation image
	docker build --network "$(COMPUTE_DOCKER_BUILD_NETWORK)" -f scripts/computations/r/Dockerfile -t "$(COMPUTE_R_LOCAL_IMAGE)" .

manual-compute-rstudio: manual-compute-image-r ## Open the selected R computation image in RStudio Server
	@image=$$(COMPUTE_PYTHON_IMAGE="$(COMPUTE_PYTHON_IMAGE)" COMPUTE_R_IMAGE="$(COMPUTE_R_IMAGE)" $(PYTHON) "$(COMPUTE_SCRIPT)" resolve --project "$(PROJECT_ROOT)" --engine r | $(PYTHON) -c 'import json,sys; print(json.load(sys.stdin)["image"])'); \
	mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$(PROJECT_ROOT)" /home/rstudio/project); \
	docker run --rm -it -p "127.0.0.1:$(RSTUDIO_PORT):8787" -e DISABLE_AUTH=true -e USERID="$(LOCAL_UID)" -e GROUPID="$(LOCAL_GID)" --mount "$$mount" -w /home/rstudio/project "$$image" /init

web-capture-status: ## Inspect web capture recipes and generated artefacts
	@WEB_CAPTURE_IMAGE="$(WEB_CAPTURE_IMAGE)" $(PYTHON) "$(WEB_CAPTURE_SCRIPT)" status --project "$(PROJECT_ROOT)" $(if $(strip $(WEB_CAPTURE_SOURCE)),--source "$(WEB_CAPTURE_SOURCE)",)

web-capture-check: ## Fail when web capture PNG, SVG, or edited overrides are stale
	@WEB_CAPTURE_IMAGE="$(WEB_CAPTURE_IMAGE)" $(PYTHON) "$(WEB_CAPTURE_SCRIPT)" check --project "$(PROJECT_ROOT)" $(if $(strip $(WEB_CAPTURE_SOURCE)),--source "$(WEB_CAPTURE_SOURCE)",)

web-capture-render: ## Capture a trusted running preview and publish PNG plus annotated SVG
	@WEB_CAPTURE_IMAGE="$(WEB_CAPTURE_IMAGE)" WEB_CAPTURE_DOCKER_BUILD_NETWORK="$(WEB_CAPTURE_DOCKER_BUILD_NETWORK)" WEB_CAPTURE_DOCKER_NETWORK="$(WEB_CAPTURE_DOCKER_NETWORK)" WEB_CAPTURE_SERVICE_HOST="$(WEB_CAPTURE_SERVICE_HOST)" $(PYTHON) "$(WEB_CAPTURE_SCRIPT)" render --project "$(PROJECT_ROOT)" --base-url "$(WEB_CAPTURE_BASE_URL)" $(if $(strip $(WEB_CAPTURE_SOURCE)),--source "$(WEB_CAPTURE_SOURCE)",) $(if $(filter 1 true TRUE yes YES y Y,$(WEB_CAPTURE_CONFIRM_OVERWRITE)),--confirm-overwrite,)

web-capture-image: ## Build the isolated Playwright web capture image
	docker build --network "$(WEB_CAPTURE_DOCKER_BUILD_NETWORK)" -f scripts/web_captures/Dockerfile -t "$(WEB_CAPTURE_DEV_IMAGE)" .

define run_vegavisuals
	@visuals_root="$${VEGAVISUALS_PATH:-$(PROJECT_ROOT)/../vegavisuals}"; visuals_root="$$(realpath -m -- "$$visuals_root")"; \
	if test ! -f "$(PROJECT_ROOT)/.vegavisuals.yml"; then \
	  printf '%s\n' 'No .vegavisuals.yml; skipping visualization $(1).'; \
	elif test -n "$(strip $(VEGAVISUALS_CLI))"; then \
	  "$(VEGAVISUALS_CLI)" --project "$(PROJECT_ROOT)" $(1); \
	elif test -f "$$visuals_root/src/vegavisuals/cli.py"; then \
	  PYTHONPATH="$$visuals_root/src$${PYTHONPATH:+:$$PYTHONPATH}" $(PYTHON) -m vegavisuals.cli --project "$(PROJECT_ROOT)" $(1); \
	elif command -v vegavisuals >/dev/null 2>&1; then \
	  vegavisuals --project "$(PROJECT_ROOT)" $(1); \
	else \
	  printf '%s\n' 'vegavisuals CLI not found. Set VEGAVISUALS_CLI or VEGAVISUALS_PATH, or install vegavisuals.' >&2; \
	  exit 1; \
	fi
endef

visualization-status: ## Report Vega visualization manifest and output freshness when configured
	$(call run_vegavisuals,status)

visualization-check: ## Reject stale Vega visualization outputs when configured
	$(call run_vegavisuals,check)

visualization-render: ## Render missing or stale Vega visualizations when configured
	$(call run_vegavisuals,render-all)

manual-pdf-image: ## Ensure the selected versioned Pandoc/XeLaTeX image is present
	@docker image inspect "$(MANUAL_PDF_IMAGE)" >/dev/null 2>&1 || docker pull "$(MANUAL_PDF_IMAGE)"

manual-pdf-image-dev: ## Build the explicitly named maintainer PDF development image
	docker build -f scripts/manual/Dockerfile -t "$(MANUAL_PDF_DEV_IMAGE)" .

define run_manual_pdf_worker
	@set -e; set --; cidfile=""; \
	if test -n "$(UNALTRAWEB_WORKER_TOKEN)"; then runtime_dir="$(PROJECT_ROOT)/tmp/.unaltraweb/manual-pdf"; mkdir -p "$$runtime_dir"; cidfile="$$runtime_dir/worker-$(UNALTRAWEB_WORKER_TOKEN).cid"; rm -f "$$cidfile"; set -- --cidfile "$$cidfile"; fi; \
	mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$(PROJECT_ROOT)" /project); \
	trap 'test -z "$$cidfile" || rm -f "$$cidfile"' EXIT; \
	identity=$$(docker image inspect "$(MANUAL_PDF_IMAGE)" --format '{{.Id}}'); \
	docker run --rm --pull never --network none --cpus 2 --memory 2g --pids-limit 256 "$$@" $(WORKER_LABEL_ARGS) --user "$(LOCAL_UID):$(LOCAL_GID)" -e HOME=/tmp -e "UNALTRAWEB_MANUAL_RELEASE_SELECTOR=$${MANUAL_RELEASE_SELECTOR}" --mount "$$mount" -w /project "$$identity" $(1) --project /project $(if $(strip $(MANUAL_PDF_LANG)),--language "$(MANUAL_PDF_LANG)",) $(2)
endef

manual-pdf-preflight: ## Run required PDF gates without contaminating the worker JSON stream
	@$(MAKE) --silent --no-print-directory manual-compute-check >/dev/null
	@$(MAKE) --silent --no-print-directory web-capture-check >/dev/null
	@docker image inspect "$(MANUAL_PDF_IMAGE)" >/dev/null 2>&1 || { if test "$${UNALTRAWEB_MANAGED_RUNTIME:-0}" = 1; then printf '%s\n' 'Selected PDF image is not prepared; managed execution never pulls' >&2; exit 1; fi; docker pull "$(MANUAL_PDF_IMAGE)" >/dev/null; }

manual-pdf-status: ## Inspect manual PDF configuration and artefacts without Docker, network, or writes
	@UNALTRAWEB_MANUAL_RELEASE_SELECTOR="$${MANUAL_RELEASE_SELECTOR}" $(PYTHON) "$(CURDIR)/scripts/manual/build_pdf.py" status --project "$(PROJECT_ROOT)" $(if $(strip $(MANUAL_PDF_LANG)),--language "$(MANUAL_PDF_LANG)",)

manual-pdf-check: ## Reject stale or unpublished manual PDF artefacts without Docker or network
	@UNALTRAWEB_MANUAL_RELEASE_SELECTOR="$${MANUAL_RELEASE_SELECTOR}" $(PYTHON) "$(CURDIR)/scripts/manual/build_pdf.py" check --project "$(PROJECT_ROOT)" $(if $(strip $(MANUAL_PDF_LANG)),--language "$(MANUAL_PDF_LANG)",)

manual-pdf-build: manual-pdf-preflight ## Build manual PDFs and cover previews under tmp
	$(call run_manual_pdf_worker,build)

manual-pdf-publish-worker: ## Internal worker target used by provenance-aware publication
	@if test -z "$(filter 1 true TRUE yes YES y Y,$(MANUAL_PDF_PUBLISH_DRY_RUN))"; then \
	  test "$(MANUAL_PDF_CONFIRM_PUBLISH)" = 1 || { printf '%s\n' 'Real publication workers require MANUAL_PDF_CONFIRM_PUBLISH=1.' >&2; exit 2; }; \
	  test -n "$(UNALTRAWEB_WORKER_TOKEN)" || { printf '%s\n' 'Real publication workers must be launched by the provenance-aware controller.' >&2; exit 2; }; \
	  test -n "$(MANUAL_PDF_PUBLICATION_INTENT_SHA256)" || { printf '%s\n' 'Real publication workers require a controller publication intent.' >&2; exit 2; }; \
	  PYTHONPATH="$(CURDIR)/src" /usr/bin/python3 -c 'import sys; from pathlib import Path; from unaltraweb_mcp.manual_pdf_preview import validate_publication_worker; validate_publication_worker(Path(sys.argv[1]), sys.argv[2], sys.argv[3])' "$(PROJECT_ROOT)" "$(MANUAL_PDF_PUBLICATION_INTENT_SHA256)" "$(MANUAL_PDF_LANG)"; \
	fi
	@$(MAKE) --silent --no-print-directory manual-pdf-preflight
	@if test -z "$(filter 1 true TRUE yes YES y Y,$(MANUAL_PDF_PUBLISH_DRY_RUN))"; then \
	  PYTHONPATH="$(CURDIR)/src" /usr/bin/python3 -c 'import sys; from pathlib import Path; from unaltraweb_mcp.manual_pdf_preview import validate_publication_worker; validate_publication_worker(Path(sys.argv[1]), sys.argv[2], sys.argv[3])' "$(PROJECT_ROOT)" "$(MANUAL_PDF_PUBLICATION_INTENT_SHA256)" "$(MANUAL_PDF_LANG)"; \
	fi
	$(call run_manual_pdf_worker,publish,$(if $(filter 1 true TRUE yes YES y Y,$(MANUAL_PDF_PUBLISH_DRY_RUN)),--dry-run,))

manual-pdf-publish: ## Copy built PDF artefacts through provenance-aware MCP orchestration
	@PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.cli --project "$(PROJECT_ROOT)" mcp manual-pdf-publish --language "$${MANUAL_PDF_LANG}" --release-selector "$${MANUAL_RELEASE_SELECTOR}" $(if $(filter 0 false FALSE no NO n N,$(MANUAL_PDF_PUBLISH_DRY_RUN)),--apply,) $(if $(filter 1 true TRUE yes YES y Y,$(MANUAL_PDF_CONFIRM_PUBLISH)),--confirm-publish,)

manual-pdf-sync: manual-pdf-preflight ## Build and copy only changed manual PDFs; disabled configurations remain a no-op
	$(call run_manual_pdf_worker,sync)

define run_manual_release_worker
	@{ $(MAKE) --silent --no-print-directory manual-pdf-status MANUAL_PDF_LANG= || true; } | \
	UNALTRAWEB_MANUAL_RELEASE_SELECTOR="$${MANUAL_RELEASE_SELECTOR}" PYTHONPATH="$(CURDIR)/src" $(PYTHON) -m unaltraweb_mcp.manual_release $(1) --project "$(PROJECT_ROOT)" $(2)
endef

manual-release-status: ## Inspect release readiness and local candidate state without publishing or writing
	$(call run_manual_release_worker,status)

manual-release-check: ## Fail unless the selected local candidate exactly matches verified current outputs
	$(call run_manual_release_worker,check)

manual-release-prepare: ## Prepare only a local candidate; defaults to dry-run and never publishes
	$(call run_manual_release_worker,prepare,$(if $(filter 0 false FALSE no NO n N,$(MANUAL_RELEASE_DRY_RUN)),--apply,) $(if $(filter 1 true TRUE yes YES y Y,$(MANUAL_RELEASE_CONFIRM_PREPARE)),--confirm-prepare,))

docs-build: visualization-check
	@mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$PWD" /work); docker run --rm --user "$(LOCAL_UID):$(LOCAL_GID)" -e HOME=/tmp -e BUNDLE_GEMFILE=docs/Gemfile -e BUNDLE_APP_CONFIG=/work/tmp/docs_bundle_config -e BUNDLE_PATH=/work/tmp/docs_bundle_path --mount "$$mount" -w /work $(DOCKER_IMAGE) bash -lc 'git config --global --add safe.directory /work >/dev/null 2>&1 || true; mkdir -p tmp/docs_bundle_config tmp/docs_bundle_path; bundle check || bundle install; core_config=$$(bundle exec ruby -e "spec = Gem::Specification.find_by_name(\"unaltraweb\"); print File.join(spec.full_gem_path, \"_config.yml\")"); bundle exec jekyll build --source docs --destination tmp/docs-site --config "$$core_config,docs/_config.yml" --disable-disk-cache'

docs-serve: visualization-check
	-docker rm -f "$(DOCS_CONTAINER)" >/dev/null 2>&1 || true
	@mount=$$(/bin/sh "$(DOCKER_MOUNT_SCRIPT)" "$$PWD" /work); docker run --name "$(DOCS_CONTAINER)" --rm --user "$(LOCAL_UID):$(LOCAL_GID)" -e HOME=/tmp -e BUNDLE_GEMFILE=docs/Gemfile -e BUNDLE_APP_CONFIG=/work/tmp/docs_bundle_config -e BUNDLE_PATH=/work/tmp/docs_bundle_path -p "$(DOCS_PORT):$(DOCS_PORT)" --mount "$$mount" -w /work $(DOCKER_IMAGE) bash -lc 'git config --global --add safe.directory /work >/dev/null 2>&1 || true; mkdir -p tmp/docs_bundle_config tmp/docs_bundle_path; bundle check || bundle install; core_config=$$(bundle exec ruby -e "spec = Gem::Specification.find_by_name(\"unaltraweb\"); print File.join(spec.full_gem_path, \"_config.yml\")"); bundle exec jekyll serve --source docs --destination tmp/docs-site --config "$$core_config,docs/_config.yml" --host $(DOCS_HOST) --port $(DOCS_PORT) --disable-disk-cache'

docs-publish: docs-build
	PUBLISH_REMOTE="$(PUBLISH_REMOTE)" PUBLISH_BRANCH="$(PUBLISH_BRANCH)" PUBLISH_SOURCE="$(PUBLISH_SOURCE)" PUBLISH_WORKTREE="$(PUBLISH_WORKTREE)" PUBLISH_DRY_RUN="$(PUBLISH_DRY_RUN)" scripts/deploy/publish_branch.sh

docs-down:
	-docker rm -f "$(DOCS_CONTAINER)" >/dev/null 2>&1 || true

metrics-scimago-fetch:
	@cd "$(PROJECT_ROOT)" && "$(CURDIR)/scripts/biblio/fetch_scimago_csv.sh" $(SCIMAGO_ARGS) 1>&2 && $(PYTHON) -c 'import json,sys; print(json.dumps({"ok": True, "project": sys.argv[1], "scimago": ".cache/scimago/scimagojr.csv"}, indent=2))' "$(PROJECT_ROOT)"

metrics-update:
	@cd "$(PROJECT_ROOT)" && $(PYTHON) "$(CURDIR)/scripts/biblio/metrics_update.py" $(METRICS_ARGS) 1>&2 && $(PYTHON) -c 'import json,sys; print(json.dumps({"ok": True, "project": sys.argv[1], "updated": True}, indent=2))' "$(PROJECT_ROOT)"

metrics-update-all:
	@$(MAKE) --silent --no-print-directory metrics-scimago-fetch SCIMAGO_INPUT="$(SCIMAGO_INPUT)" 1>&2
	@$(MAKE) --silent --no-print-directory metrics-update METRICS_ARGS="$(METRICS_ARGS)"

metrics-check:
	@cd "$(PROJECT_ROOT)" && $(PYTHON) "$(CURDIR)/scripts/biblio/metrics_update.py" --offline --dry-run $(METRICS_ARGS) 1>&2 && $(PYTHON) -c 'import json,sys; print(json.dumps({"ok": True, "project": sys.argv[1], "offline": True, "dry_run": True}, indent=2))' "$(PROJECT_ROOT)"
