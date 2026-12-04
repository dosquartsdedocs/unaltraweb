#!/usr/bin/env python3
"""Validate GitHub Actions syntax, immutable pins, and publication gates."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ROOT = ROOT / ".github/workflows"
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
JOB_ENV_RUNNER_CONTEXT = re.compile(
    r"\${{.*?(?<![A-Za-z0-9_.])runner\s*(?:\.|\[).*?}}",
    re.DOTALL,
)
DOCKER_BUILD_COMMAND = re.compile(r"\bdocker\s+(?:build|buildx\s+build|compose\s+build)(?:\s|$)")
CANDIDATE_EXECUTION_COMMAND = re.compile(
    r"\bdocker\s+(?:(?:container)\s+)?(?:run|create|start|exec)(?:\s|$)"
    r"|\bdocker\s+compose\s+(?:run|up|start|exec)(?:\s|$)"
)
CANDIDATE_EXECUTION_TARGETS = {
    "docs-build",
    "mcp-smoke-prebuilt",
    "reproducible-site-check",
}
REVIEWED_ACTIONS = {
    "actions/attest-build-provenance": "4d101475d8b20a2381f78447822ac1eab6504dd8",
    "actions/checkout": "11d5960a326750d5838078e36cf38b85af677262",
    "actions/configure-pages": "983d7736d9b0ae728b81ab479565c72886d7745b",
    "actions/deploy-pages": "d6db90164ac5ed86f2b6aed7e0febac5b3c0c03e",
    "actions/download-artifact": "d3f86a106a0bac45b974a628896c90dbdf5c8093",
    "actions/setup-python": "a26af69be951a213d495a4c3e4e4022e16d87065",
    "actions/upload-artifact": "ea165f8d65b6e75b540449e92b4886f43607fa02",
    "actions/upload-pages-artifact": "56afc609e74202658d3ffba0e8f6dda462b719fa",
    "docker/build-push-action": "10e90e3645eae34f1e60eeb005ba3a3d33f178e8",
    "docker/login-action": "c94ce9fb468520275223c153574b00df6fe4bcc9",
    "docker/metadata-action": "c299e40c65443455700f0fdfc63efafe5b349051",
    "docker/setup-buildx-action": "8d2750c68a42422c14e847fe6c8ac0403b4cbd6f",
    "ruby/setup-ruby": "95ef2b042f9d7a56d8268cba8559e2842e2ad01b",
    "rubygems/configure-rubygems-credentials": "dc5a8d8553e6ee01fc26761a49e99e733d17954a",
}
PYPI_PUBLISH_IMAGE = (
    "docker://ghcr.io/pypa/gh-action-pypi-publish"
    "@sha256:a68d05519f6d7e47372aeaddab80b851b69afa89be179ec41775c72c4e3ab2d5"
)
# Canonical JSON digest of the complete unprivileged verification job.
PACKAGE_PUBLISH_VERIFY_POLICY_SHA256 = "e8d99c35040770a2b00d3c62497da637739e794310b253d1893078d048d51c48"
# Canonical JSON of the complete provider-owned PDF digest/producer gate.
# Extending its reviewed release records also requires published-worker tests.
DEPLOY_PDF_PROVENANCE_POLICY_SHA256 = "da18b92db4069655e9979308dd90279ea8bfce4b77e47158efd5ac4421e06417"
IMAGE_WORKFLOWS = {
    "compute-images.yml",
    "docker-image.yml",
    "project-compute-image.yml",
    "web-capture-image.yml",
}
PROMOTED_CORE_IMAGE_WORKFLOWS = {"compute-images.yml", "docker-image.yml", "web-capture-image.yml"}
FULLY_PINNED_WORKFLOWS = IMAGE_WORKFLOWS | {
    "ci.yml",
    "package-prepare.yml",
    "package-publish.yml",
    "site-deploy.yml",
    "site-release.yml",
}


class WorkflowLoader(yaml.SafeLoader):
    pass


WorkflowLoader.yaml_implicit_resolvers = copy.deepcopy(yaml.SafeLoader.yaml_implicit_resolvers)
for initial, resolvers in list(WorkflowLoader.yaml_implicit_resolvers.items()):
    WorkflowLoader.yaml_implicit_resolvers[initial] = [
        (tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:bool"
    ]
WorkflowLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
    list("tTfF"),
)


def _construct_mapping(loader: WorkflowLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f"duplicate YAML key: {key}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


WorkflowLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def load_workflow_text(text: str) -> dict[str, Any]:
    value = yaml.load(text, Loader=WorkflowLoader)
    if not isinstance(value, dict):
        raise ValueError("workflow root must be a mapping")
    return value


def load_workflow(path: Path) -> dict[str, Any]:
    return load_workflow_text(path.read_text(encoding="utf-8"))


def load_consumer_integration(root: Path) -> dict[str, Any]:
    contract = json.loads((root / "src/unaltraweb_mcp/component-contract.json").read_text(encoding="utf-8"))
    integration = contract.get("consumer_integration")
    required = {
        "schema_version",
        "core_repository",
        "core_sha",
        "site_deploy_workflow",
        "manual_pdf_image",
        "vegavisuals_sha",
    }
    if not isinstance(integration, dict) or not required <= set(integration) or set(integration) - required - {"site_deploy_workflow_sha"}:
        raise ValueError("component contract has no exact consumer_integration object")
    integration = dict(integration)
    integration.setdefault("site_deploy_workflow_sha", integration["core_sha"])
    return integration


def load_scaffold_deploy(path: Path, integration: dict[str, Any]) -> dict[str, Any]:
    replacements = {
        "CORE_SHA": str(integration["core_sha"]),
        "SITE_DEPLOY_WORKFLOW_SHA": str(integration["site_deploy_workflow_sha"]),
        "SITE_DEPLOY_WORKFLOW": str(integration["site_deploy_workflow"]),
        "MANUAL_PDF_IMAGE": str(integration["manual_pdf_image"]),
        "VEGAVISUALS_SHA": str(integration["vegavisuals_sha"]),
    }
    text = path.read_text(encoding="utf-8")
    for token, value in replacements.items():
        text = text.replace(f"__{token}__", value)
    unresolved = sorted(set(re.findall(r"__[A-Z_]+__", text)))
    if unresolved:
        raise ValueError(f"unresolved scaffold tokens: {', '.join(unresolved)}")
    return load_workflow_text(text)


def reusable_deploy_input_errors(workflow: dict[str, Any]) -> list[str]:
    inputs = workflow.get("on", {}).get("workflow_call", {}).get("inputs", {})
    expected = {
        "reviewed_sha": {"required": True, "type": "string"},
        "manual-pdf-image": {"required": True, "type": "string"},
        "vegavisuals-sha": {"required": False, "type": "string", "default": ""},
        "check-manual-pdf": {"required": False, "type": "boolean", "default": False},
        "sync-manual-pdf": {"required": False, "type": "boolean", "default": True},
        "manual-pdf-delivery": {"required": False, "type": "string", "default": "local-build"},
    }
    errors: list[str] = []
    for name, required_shape in expected.items():
        actual = inputs.get(name, {}) if isinstance(inputs, dict) else {}
        if required_shape["required"] is True and actual.get("required") is not True:
            errors.append(f"{name} must be required")
            continue
        if any(actual.get(key) != value for key, value in required_shape.items()):
            errors.append(f"{name} input differs from the reviewed caller interface")
    return errors


def external_manual_delivery_errors(workflow: dict[str, Any]) -> list[str]:
    """Keep the external route explicit, credential-free and free of PDF builds."""
    errors = []
    job = workflow.get("jobs", {}).get("build", {})
    condition = "${{ inputs.manual-pdf-delivery == 'external' }}"
    names = [step.get("name") for step in job.get("steps", []) if isinstance(step, dict)]
    env = job.get("env", {})
    for key, value in {"MANUAL_PDF_DELIVERY": "${{ inputs.manual-pdf-delivery }}",
                       "CHECK_MANUAL_PDF": "${{ inputs.check-manual-pdf }}",
                       "SYNC_MANUAL_PDF": "${{ inputs.sync-manual-pdf }}"}.items():
        if env.get(key) != value:
            errors.append("site-deploy.yml: external manual mode/build flags must be explicit inputs")
    validation = _named_step(job, "Validate latest publication source")
    gate = str(validation.get("run") or "")
    if (validation.get("if") is not None or validation.get("continue-on-error")
            or not all(marker in gate for marker in ('case "$MANUAL_PDF_DELIVERY" in', 'local-build) ;;', "external)",
                       '"$CHECK_MANUAL_PDF" != "false" || "$SYNC_MANUAL_PDF" != "false"',
                       '*) echo "Unknown manual PDF delivery mode." >&2; exit 1 ;;'))):
        errors.append("site-deploy.yml: external manual mode must refuse PDF build/check/sync flags")
    checkout = _named_step(job, "Checkout provider-owned external manual delivery")
    if (checkout.get("if") != condition or checkout.get("uses") != "actions/checkout@11d5960a326750d5838078e36cf38b85af677262"
            or checkout.get("with") != {"repository": "${{ job.workflow_repository }}", "ref": "${{ job.workflow_sha }}",
                                       "path": ".unaltraweb-delivery-core", "persist-credentials": False}):
        errors.append("site-deploy.yml: external manual control must use the exact defining provider revision")
    for name, markers in {
        "Verify external manual downloads before Pages": (
            'git -C .unaltraweb-delivery-core rev-parse HEAD', '"$WORKFLOW_SHA"',
            "unaltraweb_mcp.manual_downloads", "--expected-mode external", "--verify-public"),
        "Audit external manual buttons and exclude heavy PDFs": (
            "unaltraweb_mcp.manual_downloads", "--expected-mode external", '--output-folder "$OUTPUT_FOLDER"'),
    }.items():
        step = _named_step(job, name)
        if (step.get("if") != condition or step.get("continue-on-error")
                or not all(marker in str(step.get("run") or "") for marker in markers)):
            errors.append("site-deploy.yml: external manual byte/button checks must fail closed")
    ordering = ["Checkout provider-owned external manual delivery", "Verify external manual downloads before Pages",
                "Build", "Audit external manual buttons and exclude heavy PDFs", "Upload artifact"]
    if any(name not in names for name in ordering) or [names.index(name) for name in ordering if name in names] != sorted(names.index(name) for name in ordering if name in names):
        errors.append("site-deploy.yml: external manual checks must surround build before Pages upload")
    for step in job.get("steps", []):
        if isinstance(step, dict) and "docker " in str(step.get("run") or "") and step.get("if") != "${{ inputs.manual-pdf-delivery == 'local-build' }}":
            errors.append("site-deploy.yml: external delivery must not pull or run a PDF worker")
    return errors


def _steps(workflow: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    result: list[tuple[str, dict[str, Any]]] = []
    for job_name, job in workflow.get("jobs", {}).items():
        if not isinstance(job, dict):
            continue
        for step in job.get("steps", []):
            if isinstance(step, dict):
                result.append((str(job_name), step))
    return result


def _named_step(job: dict[str, Any], name: str) -> dict[str, Any]:
    for step in job.get("steps", []):
        if isinstance(step, dict) and step.get("name") == name:
            return step
    return {}


def _job_uses(workflow: dict[str, Any]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for job_name, job in workflow.get("jobs", {}).items():
        if isinstance(job, dict) and isinstance(job.get("uses"), str):
            result.append((str(job_name), str(job["uses"])))
    return result


def _run_text(job: dict[str, Any]) -> str:
    return "\n".join(str(step.get("run", "")) for step in job.get("steps", []) if isinstance(step, dict))


def _needs(job: dict[str, Any]) -> set[str]:
    value = job.get("needs", [])
    if isinstance(value, str):
        return {value}
    return {str(item) for item in value} if isinstance(value, list) else set()


def _executes_candidate(step: dict[str, Any]) -> bool:
    run = str(step.get("run", ""))
    if str(step.get("uses", "")).startswith("docker://") or CANDIDATE_EXECUTION_COMMAND.search(run):
        return True
    return any(re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", run) for target in CANDIDATE_EXECUTION_TARGETS)


def ci_scope_errors(workflow: dict[str, Any] | None) -> list[str]:
    """Bound scheduling without allowing a selected run to shrink its suite."""
    prefix = "ci.yml: "
    if not isinstance(workflow, dict):
        return [prefix + "missing full CI workflow"]
    errors: list[str] = []
    if workflow.get("on") != {
        "push": {"branches": ["main"]}, "pull_request": None, "workflow_dispatch": None,
    }:
        errors.append(prefix + "scheduling must keep unfiltered PRs, main-only pushes and input-free manual full-suite dispatch")
    if workflow.get("permissions") != {"contents": "read"}:
        errors.append(prefix + "full CI must retain only contents: read")
    jobs = workflow.get("jobs", {})
    if not isinstance(jobs, dict) or any(not isinstance(job, dict) for job in jobs.values()):
        return errors + [prefix + "full suite jobs must be mappings"]
    if set(jobs) != {"python", "distribution", "gem", "docker"}:
        errors.append(prefix + "full suite must retain python, distribution, gem and docker jobs")
    if jobs.get("python", {}).get("strategy") != {
        "fail-fast": False, "matrix": {"python-version": ["3.10", "3.13"]},
    }:
        errors.append(prefix + "Python matrix must retain 3.10 and 3.13 without exclusions")
    if jobs.get("docker", {}).get("needs") != ["python", "distribution", "gem"]:
        errors.append(prefix + "Docker must depend on python, distribution and gem")
    required_steps = {
        "python": ["Compile Python", "Run unit tests", "Check patch whitespace",
                   "Prepare synthetic native candidate for Actions v4", "Upload synthetic native candidate",
                   "Read back synthetic native candidate by exact ID", "Verify real Actions v4 native candidate bytes"],
        "distribution": ["Validate workflow policy", "Validate distribution structure",
                         "Declare private QGIS checks not run in public CI", "Build and test wheel",
                         "Test published PDF deployment provenance"],
        "gem": ["Build and inspect gem"],
        "docker": ["Build runtime image", "Test all Ruby files", "Build manual PDF image",
                   "Test all manual PDF integrations", "Build MCP image from the tested runtime",
                   "Check reproducible packaged Jekyll build", "Smoke test MCP", "Build docs"],
    }
    synthetic = set(required_steps["python"][3:])
    for job_name, job in jobs.items():
        expected_keys = {"name", "runs-on", "timeout-minutes", "steps"}
        if job_name == "python":
            expected_keys.update({"strategy", "permissions"})
        elif job_name == "docker":
            expected_keys.add("needs")
        if (set(job) != expected_keys
                or (job_name == "python" and job.get("permissions") != {"contents": "read", "actions": "read"})):
            errors.append(prefix + f"{job_name}: job boundary cannot skip checks or add authority")
        steps = job.get("steps", [])
        if not isinstance(steps, list) or any(not isinstance(step, dict) for step in steps):
            errors.append(prefix + f"{job_name}: suite steps must be mappings")
            continue
        names = [step.get("name") for step in steps]
        for name in required_steps.get(job_name, []):
            if names.count(name) != 1:
                errors.append(prefix + f"{job_name}: missing or repeated required suite step {name}")
        for step in steps:
            expected_if = "${{ matrix.python-version == '3.13' }}" if job_name == "python" and step.get("name") in synthetic else None
            if step.get("if") != expected_if or "continue-on-error" in step:
                errors.append(prefix + f"{job_name}: step conditions and failure handling must remain unchanged")
    synthetic_if = "${{ matrix.python-version == '3.13' }}"
    expected_synthetic = [
        {"name": "Prepare synthetic native candidate for Actions v4", "id": "synthetic",
         "if": synthetic_if,
         "run": 'python scripts/test_candidate_transfer.py prepare --path "$RUNNER_TEMP/synthetic-release-transfer"'},
        {"name": "Upload synthetic native candidate", "id": "synthetic_upload", "if": synthetic_if,
         "uses": f"actions/upload-artifact@{REVIEWED_ACTIONS['actions/upload-artifact']}",
         "with": {
             "name": "synthetic-native-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}",
             "path": "${{ runner.temp }}/synthetic-release-transfer",
             "if-no-files-found": "error", "retention-days": 1, "overwrite": False,
         }},
        {"name": "Read back synthetic native candidate by exact ID", "if": synthetic_if,
         "uses": f"actions/download-artifact@{REVIEWED_ACTIONS['actions/download-artifact']}",
         "with": {
             "artifact-ids": "${{ steps.synthetic_upload.outputs.artifact-id }}",
             "github-token": "${{ github.token }}",
             "repository": "${{ github.repository }}",
             "run-id": "${{ github.run_id }}",
             "merge-multiple": True,
             "path": "${{ runner.temp }}/synthetic-release-readback",
         }},
        {"name": "Verify real Actions v4 native candidate bytes", "if": synthetic_if,
         "env": {"TRANSFER_SHA256": "${{ steps.synthetic.outputs.sha256 }}"},
         "run": 'python scripts/test_candidate_transfer.py verify --path "$RUNNER_TEMP/synthetic-release-readback" --sha256 "$TRANSFER_SHA256"'},
    ]
    python_steps = jobs.get("python", {}).get("steps", [])
    actual_synthetic = [
        step for step in python_steps if isinstance(step, dict) and step.get("name") in synthetic
    ] if isinstance(python_steps, list) else []
    if (actual_synthetic != expected_synthetic
            or json.dumps(actual_synthetic, sort_keys=True) != json.dumps(expected_synthetic, sort_keys=True)):
        errors.append(prefix + "synthetic native controls must retain exact authenticated ID readback, retention and byte verification")
    return errors


def triage_report_errors(workflow: dict[str, Any] | None, name: str) -> list[str]:
    """Keep the two triage uploads intact apart from their seven-day retention."""
    uploads = {
        "metrics-update.yml": ("metrics", {
            "name": "Upload diagnostics", "if": "${{ always() }}",
            "uses": "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
            "with": {"name": "publication-metrics-diagnostics", "if-no-files-found": "ignore",
                     "retention-days": 7,
                     "path": "_data/metrics.yml\ntmp/metrics-report.json\ntmp/metrics-unmatched.tsv\n"},
        }),
        "source-checks.yml.tmpl": ("public-sources", {
            "name": "Retain source-check reports", "if": "always()",
            "uses": "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
            "with": {"name": "public-source-checks-${{ github.run_id }}-${{ github.run_attempt }}",
                     "path": "${{ runner.temp }}/unaltraweb-source-reports/",
                     "if-no-files-found": "error", "retention-days": 7},
        }),
    }
    job_name, expected = uploads[name]
    if not isinstance(workflow, dict) or not isinstance(workflow.get("jobs"), dict):
        return [name + ": missing triage report workflow"]
    reports = [(job, step) for job, step in _steps(workflow) if step.get("name") == expected["name"]]
    if reports != [(job_name, expected)]:
        return [name + ": triage upload must retain always(), exact paths/pin and seven-day retention"]
    return []


def validate_workflows(root: Path = WORKFLOW_ROOT) -> list[str]:
    errors: list[str] = []
    try:
        integration = load_consumer_integration(ROOT)
    except Exception as exc:
        errors.append(f"component contract: invalid consumer integration: {exc}")
        integration = {
            "core_sha": "invalid",
            "site_deploy_workflow": "invalid",
            "site_deploy_workflow_sha": "invalid",
            "manual_pdf_image": "invalid",
            "vegavisuals_sha": "invalid",
        }
    workflows: dict[str, dict[str, Any]] = {}
    for path in sorted(root.glob("*.yml")):
        try:
            workflows[path.name] = load_workflow(path)
        except Exception as exc:
            errors.append(f"{path.name}: invalid YAML: {exc}")

    for name, workflow in workflows.items():
        for job_name, job in workflow.get("jobs", {}).items():
            if not isinstance(job, dict) or not isinstance(job.get("env", {}), dict):
                continue
            for value in job.get("env", {}).values():
                if isinstance(value, str) and JOB_ENV_RUNNER_CONTEXT.search(value):
                    errors.append(f"{name}:{job_name}: job-level env cannot use the runner context")

        for job_name, step in _steps(workflow):
            uses = step.get("uses")
            if not isinstance(uses, str) or uses.startswith("./"):
                continue
            if uses.startswith("docker://"):
                if name in FULLY_PINNED_WORKFLOWS and re.fullmatch(
                    r"docker://[^@]+@sha256:[0-9a-f]{64}", uses
                ) is None:
                    errors.append(f"{name}:{job_name}: container action must use an immutable digest: {uses}")
                continue
            action, separator, revision = uses.rpartition("@")
            if not separator:
                errors.append(f"{name}:{job_name}: action has no revision: {uses}")
                continue
            reviewed = REVIEWED_ACTIONS.get(action)
            if reviewed and revision != reviewed:
                errors.append(f"{name}:{job_name}: {action} must use reviewed SHA {reviewed}")
            if name in FULLY_PINNED_WORKFLOWS:
                if not FULL_SHA.fullmatch(revision):
                    errors.append(f"{name}:{job_name}: action must use a full commit SHA: {uses}")
            if action == "actions/checkout" and step.get("with", {}).get("persist-credentials") is not False:
                errors.append(f"{name}:{job_name}: checkout must set persist-credentials: false")

    for name in IMAGE_WORKFLOWS:
        workflow = workflows.get(name)
        if workflow is None:
            errors.append(f"missing image publication workflow: {name}")
            continue
        jobs = workflow.get("jobs", {})
        preflight = jobs.get("preflight", {})
        preflight_commands = _run_text(preflight)
        if name == "project-compute-image.yml":
            for required_gate in ["distribution-check", "distribution-release-check"]:
                if required_gate not in preflight_commands:
                    errors.append(f"{name}: preflight must run {required_gate} for its matching publication channel")
        elif "distribution-check" not in preflight_commands:
            errors.append(f"{name}: preflight must run distribution-check")
        if "GITHUB_REF_TYPE" not in json.dumps(preflight) and "--validate-publish-ref" not in preflight_commands:
            errors.append(f"{name}: preflight must validate the publication ref and version")
        if "login-action" in "\n".join(str(step.get("uses", "")) for step in preflight.get("steps", [])):
            errors.append(f"{name}: preflight must not log in to a registry")
        if (
            workflow.get("permissions", {}).get("packages") == "write"
            or preflight.get("permissions", {}).get("packages") == "write"
        ):
            errors.append(f"{name}: preflight must not receive package-write permission")
        if any(
            isinstance(step, dict) and step.get("with", {}).get("push") is True
            for step in preflight.get("steps", [])
        ):
            errors.append(f"{name}: preflight must not push an image")
        for job_name, job in jobs.items():
            if not isinstance(job, dict):
                continue
            push_steps = [
                step for step in job.get("steps", [])
                if isinstance(step, dict)
                and str(step.get("uses", "")).startswith("docker/build-push-action@")
                and step.get("with", {}).get("push") is True
            ]
            if not push_steps:
                continue
            if "preflight" not in _needs(job):
                errors.append(f"{name}:{job_name}: publishing job must need preflight")
            for step in push_steps:
                settings = step.get("with", {})
                if settings.get("sbom") is not True:
                    errors.append(f"{name}:{job_name}: publishing build must enable sbom")
                if settings.get("provenance") != "mode=max":
                    errors.append(f"{name}:{job_name}: publishing build must use provenance: mode=max")
        concurrency = workflow.get("concurrency", {})
        if concurrency.get("cancel-in-progress") is not False:
            errors.append(f"{name}: publication concurrency must not cancel an in-progress publish")

        if name in PROMOTED_CORE_IMAGE_WORKFLOWS:
            workflow_text = json.dumps(workflow)
            if "sha-${{ github.sha }}" not in workflow_text:
                errors.append(f"{name}: default-branch candidates must use the full source commit SHA")
            if "imagetools create" not in workflow_text:
                errors.append(f"{name}: release tags must promote a reviewed candidate manifest")
            if "release-candidates.json" not in workflow_text:
                errors.append(f"{name}: release-tag promotion must read the external candidate receipt")
            if "Manifest.Digest" not in workflow_text:
                errors.append(f"{name}: release-tag promotion must verify the candidate tag still resolves to the recorded digest")
            for job_name, step in _steps(workflow):
                if not (
                    str(step.get("uses", "")).startswith("docker/build-push-action@")
                    and step.get("with", {}).get("push") is True
                ):
                    continue
                job = jobs.get(job_name, {})
                if (
                    str(step.get("if", "")) != "github.ref_type == 'branch'"
                    and str(job.get("if", "")) != "github.ref_type == 'branch'"
                ):
                    errors.append(f"{name}:{job_name}: image builds may push only default-branch candidates")

    docker_workflow = workflows.get("docker-image.yml", {})
    docker_jobs = docker_workflow.get("jobs", {})
    docker_preflight = docker_jobs.get("preflight", {})
    docker_build = docker_jobs.get("build-candidates", {})
    docker_test = docker_jobs.get("test-candidates", {})
    docker_promote = docker_jobs.get("promote-candidates", {})
    docker_release = docker_jobs.get("promote-release", {})
    expected_docker_jobs = {
        "preflight": (set(), None, {"contents": "read"}),
        "build-candidates": (
            {"preflight"},
            "github.ref_type == 'branch'",
            {"contents": "read", "packages": "write", "attestations": "write", "id-token": "write"},
        ),
        "test-candidates": (
            {"build-candidates"},
            "github.ref_type == 'branch'",
            {"contents": "read", "packages": "read", "attestations": "read"},
        ),
        "promote-candidates": (
            {"test-candidates"},
            "github.ref_type == 'branch'",
            {"contents": "read", "packages": "write", "attestations": "read"},
        ),
        "promote-release": (
            {"preflight"},
            "github.ref_type == 'tag'",
            {"contents": "read", "packages": "write", "attestations": "read"},
        ),
    }
    if set(docker_jobs) != set(expected_docker_jobs):
        errors.append("docker-image.yml: must use only credential-separated preflight/build/test/promote/release jobs")
    for job_name, (expected_needs, expected_if, expected_permissions) in expected_docker_jobs.items():
        job = docker_jobs.get(job_name, {})
        if (
            _needs(job) != expected_needs
            or job.get("if") != expected_if
            or job.get("permissions") != expected_permissions
        ):
            errors.append(f"docker-image.yml:{job_name}: job boundary, dependency, or permissions differ from policy")

    preflight_builds = [
        step
        for step in docker_preflight.get("steps", [])
        if isinstance(step, dict)
        and str(step.get("uses", "")).startswith("docker/build-push-action@")
    ]
    if preflight_builds or DOCKER_BUILD_COMMAND.search(_run_text(docker_preflight)):
        errors.append("docker-image.yml: unprivileged preflight must not build Docker images")
    if any(
        "continue-on-error" in job
        or any("continue-on-error" in step for step in job.get("steps", []) if isinstance(step, dict))
        for job in docker_jobs.values()
        if isinstance(job, dict)
    ):
        errors.append("docker-image.yml: publication gates must not allow job-level failure")

    for job_name, job in docker_jobs.items():
        if not isinstance(job, dict) or job.get("permissions", {}).get("packages") != "write":
            continue
        for step in job.get("steps", []):
            if isinstance(step, dict) and _executes_candidate(step):
                errors.append(f"docker-image.yml:{job_name}: package-write jobs must never execute candidate images")
                break

    for job_name in ["test-candidates", "promote-candidates", "promote-release"]:
        job = docker_jobs.get(job_name, {})
        if DOCKER_BUILD_COMMAND.search(_run_text(job)) or any(
            isinstance(step, dict) and str(step.get("uses", "")).startswith("docker/build-push-action@")
            for step in job.get("steps", [])
        ):
            errors.append(f"docker-image.yml:{job_name}: tested candidates must be promoted without rebuild")

    expected_builds = {
        "Build and publish runtime candidate": (
            "runtime",
            "ghcr.io/dosquartsdedocs/unaltraweb:sha-${{ github.sha }}",
        ),
        "Build and publish MCP candidate from runtime digest": (
            "mcp",
            "ghcr.io/dosquartsdedocs/unaltraweb-mcp:sha-${{ github.sha }}",
        ),
        "Build and publish manual PDF candidate": (
            "manual",
            "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf:sha-${{ github.sha }}",
        ),
    }
    candidate_builds = [
        (index, step)
        for index, step in enumerate(docker_build.get("steps", []))
        if isinstance(step, dict)
        if str(step.get("uses", "")).startswith("docker/build-push-action@")
    ]
    if DOCKER_BUILD_COMMAND.search(_run_text(docker_build)):
        errors.append("docker-image.yml: build-candidates may build only through the three reviewed build actions")
    if [str(step.get("name")) for _, step in candidate_builds] != list(expected_builds):
        errors.append(
            "docker-image.yml: build-candidates must build runtime, MCP, and manual PDF exactly once in that order"
        )
    for _, step in candidate_builds:
        name = str(step.get("name"))
        settings = step.get("with", {})
        expected = expected_builds.get(name)
        tags = str(settings.get("tags", ""))
        if re.search(r"(?:^|[:,\s])(?:main|latest)(?:$|[,\s])", tags):
            errors.append(f"docker-image.yml:{name}: build-push tags must not contain broad aliases")
        if expected and (
            (step.get("id"), tags) != expected
            or step.get("if") is not None
            or settings.get("push") is not True
            or settings.get("sbom") is not True
            or settings.get("provenance") != "mode=max"
        ):
            errors.append(f"docker-image.yml:{name}: build-push tags must contain only its immutable SHA candidate")
    runtime_build = _named_step(docker_build, "Build and publish runtime candidate")
    mcp_build = _named_step(docker_build, "Build and publish MCP candidate from runtime digest")
    manual_build = _named_step(docker_build, "Build and publish manual PDF candidate")
    if mcp_build.get("with", {}).get("build-args") != (
        "UNALTRAWEB_RUNTIME_IMAGE=ghcr.io/dosquartsdedocs/unaltraweb@${{ steps.runtime.outputs.digest }}"
    ):
        errors.append("docker-image.yml: MCP publication must use the exact runtime build digest")
    for step, metadata_id in [
        (runtime_build, "runtime-meta"),
        (mcp_build, "mcp-meta"),
        (manual_build, "manual-meta"),
    ]:
        if step.get("with", {}).get("labels") != f"${{{{ steps.{metadata_id}.outputs.labels }}}}":
            errors.append(f"docker-image.yml:{step.get('name')}: candidate must retain OCI metadata labels")

    for name in ["Runtime metadata", "MCP metadata", "Manual PDF metadata"]:
        metadata = _named_step(docker_build, name)
        settings = metadata.get("with", {})
        if (
            metadata.get("if") is not None
            or settings.get("flavor") != "latest=false"
            or settings.get("tags") != "type=raw,value=sha-${{ github.sha }},enable={{is_default_branch}}"
        ):
            errors.append(f"docker-image.yml:{name}: metadata must describe only the default-branch SHA candidate")

    build_steps = [step for step in docker_build.get("steps", []) if isinstance(step, dict)]
    expected_build_step_names = [
        "Checkout",
        "Set up Docker Buildx",
        "Runtime metadata",
        "MCP metadata",
        "Manual PDF metadata",
        "Log in to GHCR",
        "Require unused candidate SHA tags",
        "Build and publish runtime candidate",
        "Attest runtime candidate build provenance",
        "Build and publish MCP candidate from runtime digest",
        "Attest MCP candidate build provenance",
        "Build and publish manual PDF candidate",
        "Attest manual PDF candidate build provenance",
        "Record built candidate digests",
    ]
    if [str(step.get("name")) for step in build_steps] != expected_build_step_names:
        errors.append("docker-image.yml: build-candidates step inventory differs from the reviewed boundary")
    build_step_positions = {
        str(step.get("name")): index for index, step in enumerate(build_steps) if step.get("name")
    }
    no_clobber = _named_step(docker_build, "Require unused candidate SHA tags")
    expected_candidate_env = {
        "MANUAL_PDF_CANDIDATE": "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf:sha-${{ github.sha }}",
        "MCP_CANDIDATE": "ghcr.io/dosquartsdedocs/unaltraweb-mcp:sha-${{ github.sha }}",
        "RUNTIME_CANDIDATE": "ghcr.io/dosquartsdedocs/unaltraweb:sha-${{ github.sha }}",
    }
    no_clobber_text = str(no_clobber.get("run", ""))
    if (
        no_clobber.get("if") is not None
        or no_clobber.get("env") != expected_candidate_env
        or "continue-on-error" in no_clobber
        or any(mask in no_clobber_text for mask in ["|| true", "|| :", "set +e"])
        or (
            candidate_builds
            and build_step_positions.get("Require unused candidate SHA tags", len(build_steps))
            >= candidate_builds[0][0]
        )
        or not all(
            marker in no_clobber_text
            for marker in [
                "imagetools inspect",
                "candidate tag already exists",
                "manifest unknown",
                "not found",
                'require_absent "$RUNTIME_CANDIDATE"',
                'require_absent "$MCP_CANDIDATE"',
                'require_absent "$MANUAL_PDF_CANDIDATE"',
            ]
        )
    ):
        errors.append("docker-image.yml: branch publication must fail closed before overwriting any SHA candidate")

    expected_attestations = {
        "Build and publish runtime candidate": (
            "Attest runtime candidate build provenance",
            "ghcr.io/dosquartsdedocs/unaltraweb",
            "${{ steps.runtime.outputs.digest }}",
        ),
        "Build and publish MCP candidate from runtime digest": (
            "Attest MCP candidate build provenance",
            "ghcr.io/dosquartsdedocs/unaltraweb-mcp",
            "${{ steps.mcp.outputs.digest }}",
        ),
        "Build and publish manual PDF candidate": (
            "Attest manual PDF candidate build provenance",
            "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf",
            "${{ steps.manual.outputs.digest }}",
        ),
    }
    attest_action = (
        "actions/attest-build-provenance@"
        "4d101475d8b20a2381f78447822ac1eab6504dd8"
    )
    attestation_steps = [
        step for step in build_steps if str(step.get("uses", "")).startswith("actions/attest-build-provenance@")
    ]
    if len(attestation_steps) != len(expected_attestations):
        errors.append("docker-image.yml: every candidate build must have one GitHub signed provenance attestation")
    for build_name, (attestation_name, subject_name, subject_digest) in expected_attestations.items():
        build_position = build_step_positions.get(build_name, -2)
        attestation = _named_step(docker_build, attestation_name)
        expected_settings = {
            "subject-name": subject_name,
            "subject-digest": subject_digest,
            "push-to-registry": True,
            "create-storage-record": False,
        }
        if (
            build_position < 0
            or build_position + 1 >= len(build_steps)
            or build_steps[build_position + 1].get("name") != attestation_name
            or attestation.get("uses") != attest_action
            or attestation.get("with") != expected_settings
        ):
            errors.append(f"docker-image.yml:{build_name}: must be immediately followed by exact signed provenance")

    built = _named_step(docker_build, "Record built candidate digests")
    expected_build_outputs = {
        "source_commit": "${{ steps.built.outputs.source_commit }}",
        "runtime_digest": "${{ steps.built.outputs.runtime_digest }}",
        "mcp_digest": "${{ steps.built.outputs.mcp_digest }}",
        "manual_pdf_digest": "${{ steps.built.outputs.manual_pdf_digest }}",
    }
    expected_built_env = {
        "MANUAL_PDF_DIGEST": "${{ steps.manual.outputs.digest }}",
        "MCP_DIGEST": "${{ steps.mcp.outputs.digest }}",
        "RUNTIME_DIGEST": "${{ steps.runtime.outputs.digest }}",
    }
    built_text = str(built.get("run", ""))
    built_position = build_step_positions.get("Record built candidate digests", -1)
    last_attestation_position = max(
        (build_step_positions.get(name, len(build_steps)) for name, _, _ in expected_attestations.values()),
        default=len(build_steps),
    )
    if (
        docker_build.get("outputs") != expected_build_outputs
        or built.get("id") != "built"
        or built.get("env") != expected_built_env
        or built_position <= last_attestation_position
        or not all(
            marker in built_text
            for marker in ["GITHUB_OUTPUT", "source_commit", "runtime_digest", "mcp_digest", "manual_pdf_digest"]
        )
    ):
        errors.append("docker-image.yml: build-candidates must expose the source commit and all three exact digests")

    exact_test_contract = {
        "Test all Ruby files in exact runtime": (
            {
                "RUNTIME_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb@"
                    "${{ needs.build-candidates.outputs.runtime_digest }}"
                )
            },
            ["docker run", '$PWD:/work:ro', "globstar", "test/**/*_test.rb", "bundle exec ruby"],
        ),
        "Test all manual PDF integrations in exact image": (
            {
                "MANUAL_PDF_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@"
                    "${{ needs.build-candidates.outputs.manual_pdf_digest }}"
                )
            },
            ["docker run", '$PWD:/work:ro', "-m unittest discover -s test/manual_pdf -p 'test_*_integration.py'"],
        ),
        "Check reproducible packaged Jekyll build with exact MCP": (
            {
                "MCP_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb-mcp@"
                    "${{ needs.build-candidates.outputs.mcp_digest }}"
                )
            },
            ["reproducible-site-check", 'DOCKER_IMAGE="$MCP_IMAGE"'],
        ),
        "Smoke test exact MCP": (
            {
                "MCP_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb-mcp@"
                    "${{ needs.build-candidates.outputs.mcp_digest }}"
                ),
                "MCP_SMOKE_MANUAL_PDF_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@"
                    "${{ needs.build-candidates.outputs.manual_pdf_digest }}"
                ),
            },
            [
                "mcp-smoke-prebuilt",
                'MCP_IMAGE="$MCP_IMAGE"',
                'MCP_SMOKE_MANUAL_PDF_IMAGE="$MCP_SMOKE_MANUAL_PDF_IMAGE"',
            ],
        ),
        "Build docs with exact runtime": (
            {
                "RUNTIME_IMAGE": (
                    "ghcr.io/dosquartsdedocs/unaltraweb@"
                    "${{ needs.build-candidates.outputs.runtime_digest }}"
                )
            },
            ["docs-build", 'DOCKER_IMAGE="$RUNTIME_IMAGE"'],
        ),
    }
    test_steps = [step for step in docker_test.get("steps", []) if isinstance(step, dict)]
    test_step_names = [str(step.get("name")) for step in test_steps if step.get("name")]
    expected_test_step_names = [
        "Checkout",
        "Isolate Docker credentials",
        "Log in to GHCR for read-only verification",
        "Verify signed provenance and exact candidate revisions",
        "Remove GHCR credentials before candidate execution",
        *exact_test_contract,
        "Record tested candidate digests",
    ]
    if [str(step.get("name")) for step in test_steps] != expected_test_step_names:
        errors.append("docker-image.yml: test-candidates step inventory differs from the reviewed boundary")
    test_step_positions = {
        str(step.get("name")): index for index, step in enumerate(test_steps) if step.get("name")
    }
    for name, (expected_env, markers) in exact_test_contract.items():
        step = _named_step(docker_test, name)
        run = str(step.get("run", ""))
        if (
            test_step_names.count(name) != 1
            or step.get("if") is not None
            or step.get("env") != expected_env
            or "continue-on-error" in step
            or any(mask in run for mask in ["|| true", "|| :", "set +e"])
            or not all(marker in run for marker in markers)
        ):
            errors.append(f"docker-image.yml:{name}: must test the exact candidate build digest")

    candidate_execution_steps = [
        (index, step) for index, step in enumerate(test_steps) if _executes_candidate(step)
    ]
    if [str(step.get("name")) for _, step in candidate_execution_steps] != list(exact_test_contract):
        errors.append("docker-image.yml:test-candidates: candidate execution inventory differs from the reviewed tests")
    exact_test_positions = [test_step_positions[name] for name in exact_test_contract if name in test_step_positions]
    first_exact_test = min(exact_test_positions) if exact_test_positions else None
    last_exact_test = max(exact_test_positions) if exact_test_positions else None
    if len(exact_test_positions) == len(exact_test_contract) and exact_test_positions != sorted(exact_test_positions):
        errors.append("docker-image.yml: exact-image verification and tests must retain their reviewed order")

    verification = _named_step(docker_test, "Verify signed provenance and exact candidate revisions")
    verification_text = str(verification.get("run", ""))
    expected_verification_env = {
        "GH_TOKEN": "${{ github.token }}",
        "MANUAL_PDF_IMAGE": (
            "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@"
            "${{ needs.build-candidates.outputs.manual_pdf_digest }}"
        ),
        "MCP_IMAGE": (
            "ghcr.io/dosquartsdedocs/unaltraweb-mcp@"
            "${{ needs.build-candidates.outputs.mcp_digest }}"
        ),
        "RUNTIME_IMAGE": (
            "ghcr.io/dosquartsdedocs/unaltraweb@"
            "${{ needs.build-candidates.outputs.runtime_digest }}"
        ),
    }
    attestation_markers = [
        'gh attestation verify "oci://${image}"',
        "--bundle-from-oci",
        "--repo dosquartsdedocs/unaltraweb",
        "--signer-workflow dosquartsdedocs/unaltraweb/.github/workflows/docker-image.yml",
        '--source-digest "$GITHUB_SHA"',
        'docker pull "$image"',
        "org.opencontainers.image.revision",
        'if [ "$revision" != "$GITHUB_SHA" ]',
        'verify_candidate "$RUNTIME_IMAGE"',
        'verify_candidate "$MCP_IMAGE"',
        'verify_candidate "$MANUAL_PDF_IMAGE"',
    ]
    if (
        verification.get("env") != expected_verification_env
        or any(mask in verification_text for mask in ["|| true", "|| :", "set +e"])
        or not all(marker in verification_text for marker in attestation_markers)
    ):
        errors.append("docker-image.yml:test-candidates: exact digests require signed provenance and revision checks")

    test_login = _named_step(docker_test, "Log in to GHCR for read-only verification")
    expected_test_login = {
        "registry": "ghcr.io",
        "username": "${{ github.actor }}",
        "password": "${{ secrets.GITHUB_TOKEN }}",
    }
    test_login_steps = [
        step for step in test_steps if str(step.get("uses", "")).startswith("docker/login-action@")
    ]
    if (
        len(test_login_steps) != 1
        or test_login.get("uses")
        != "docker/login-action@c94ce9fb468520275223c153574b00df6fe4bcc9"
        or test_login.get("with") != expected_test_login
        or any(
            "secrets." in json.dumps(step)
            for step in test_steps
            if step is not test_login
        )
    ):
        errors.append("docker-image.yml:test-candidates: GHCR login must use only the read-scoped repository token")

    isolation = _named_step(docker_test, "Isolate Docker credentials")
    isolation_position = test_step_positions.get("Isolate Docker credentials", -1)
    isolation_text = str(isolation.get("run", ""))
    login_position = test_step_positions.get("Log in to GHCR for read-only verification", -1)
    verification_position = test_step_positions.get("Verify signed provenance and exact candidate revisions", -1)
    logout = _named_step(docker_test, "Remove GHCR credentials before candidate execution")
    logout_position = test_step_positions.get("Remove GHCR credentials before candidate execution", -1)
    logout_text = str(logout.get("run", ""))
    if (
        docker_test.get("env") not in (None, {})
        or first_exact_test is None
        or not (0 <= isolation_position < login_position < verification_position < logout_position < first_exact_test)
        or isolation_text.strip()
        != 'printf \'DOCKER_CONFIG=%s\\n\' "$RUNNER_TEMP/unaltraweb-test-docker" >> "$GITHUB_ENV"'
        or not all(
            marker in logout_text
            for marker in [
                "docker logout ghcr.io",
                'rm -rf -- "$DOCKER_CONFIG"',
                'mkdir -m 0700 -- "$DOCKER_CONFIG"',
                'printf \'{"auths":{}}\\n\' > "$DOCKER_CONFIG/config.json"',
            ]
        )
        or any(
            str(step.get("uses", "")).startswith("docker/login-action@")
            for step in test_steps[logout_position + 1 :]
        )
    ):
        errors.append("docker-image.yml:test-candidates: GHCR credentials must be destroyed before candidate execution")

    for _, step in candidate_execution_steps:
        serialized = json.dumps({"env": step.get("env", {}), "run": step.get("run", "")})
        if "GH_TOKEN" in serialized or "GITHUB_TOKEN" in serialized or "secrets." in serialized:
            errors.append("docker-image.yml:test-candidates: candidate execution must not receive GitHub credentials")
            break

    broad_promotions = [
        (job_name, index, step)
        for job_name, job in docker_jobs.items()
        if isinstance(job, dict)
        for index, step in enumerate(job.get("steps", []))
        if isinstance(step, dict)
        and "imagetools create" in str(step.get("run", ""))
        and all(alias in str(step.get("run", "")) for alias in [':main"', ':latest"'])
    ]
    if len(broad_promotions) != 1 or broad_promotions[0][0] != "promote-candidates":
        errors.append("docker-image.yml: main/latest aliases may be assigned only after test-candidates")
    else:
        promotion = broad_promotions[0][2]
        promotion_text = str(promotion.get("run", ""))
        expected_promotion_env = {
            "MANUAL_PDF_SOURCE": (
                "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@"
                "${{ needs.test-candidates.outputs.manual_pdf_digest }}"
            ),
            "MCP_SOURCE": (
                "ghcr.io/dosquartsdedocs/unaltraweb-mcp@"
                "${{ needs.test-candidates.outputs.mcp_digest }}"
            ),
            "RUNTIME_SOURCE": (
                "ghcr.io/dosquartsdedocs/unaltraweb@"
                "${{ needs.test-candidates.outputs.runtime_digest }}"
            ),
        }
        if (
            promotion.get("name") != "Promote tested candidates to default-branch aliases"
            or promotion.get("if") is not None
            or promotion.get("env") != expected_promotion_env
            or any(mask in promotion_text for mask in ["|| true", "|| :", "set +e"])
            or not all(
                marker in promotion_text
                for marker in [
                    'expected="${source##*@}"',
                    "--prefer-index=false",
                    '--tag "${repository}:sha-${GITHUB_SHA}"',
                    'for alias in "sha-${GITHUB_SHA}" main latest',
                    "Manifest.Digest",
                    'if [ "$actual" != "$expected" ]',
                    'promote_aliases ghcr.io/dosquartsdedocs/unaltraweb "$RUNTIME_SOURCE"',
                    'promote_aliases ghcr.io/dosquartsdedocs/unaltraweb-mcp "$MCP_SOURCE"',
                    'promote_aliases ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf "$MANUAL_PDF_SOURCE"',
                ]
            )
        ):
            errors.append("docker-image.yml: broad aliases must resolve to the three tested build digests")

    for job_name, step in _steps(docker_workflow):
        text = json.dumps({"run": step.get("run", ""), "with": step.get("with", {})})
        if any(alias in text for alias in [':main\\"', ':latest\\"']) and (
            job_name != "promote-candidates"
            or step.get("name") != "Promote tested candidates to default-branch aliases"
        ):
            errors.append("docker-image.yml: broad aliases may be assigned only by promote-candidates")
            break

    promote_verification = _named_step(docker_promote, "Reverify tested candidate provenance and revisions")
    promote_verification_text = str(promote_verification.get("run", ""))
    promote_steps = [step for step in docker_promote.get("steps", []) if isinstance(step, dict)]
    expected_promote_step_names = [
        "Set up Docker Buildx",
        "Log in to GHCR",
        "Reverify tested candidate provenance and revisions",
        "Promote tested candidates to default-branch aliases",
    ]
    if [str(step.get("name")) for step in promote_steps] != expected_promote_step_names:
        errors.append("docker-image.yml: promote-candidates step inventory differs from the reviewed boundary")
    promote_positions = {
        str(step.get("name")): index for index, step in enumerate(promote_steps) if step.get("name")
    }
    expected_promote_verification_env = {
        "GH_TOKEN": "${{ github.token }}",
        "MANUAL_PDF_SOURCE": (
            "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@"
            "${{ needs.test-candidates.outputs.manual_pdf_digest }}"
        ),
        "MCP_SOURCE": (
            "ghcr.io/dosquartsdedocs/unaltraweb-mcp@"
            "${{ needs.test-candidates.outputs.mcp_digest }}"
        ),
        "RUNTIME_SOURCE": (
            "ghcr.io/dosquartsdedocs/unaltraweb@"
            "${{ needs.test-candidates.outputs.runtime_digest }}"
        ),
    }
    if (
        promote_verification.get("env") != expected_promote_verification_env
        or any(mask in promote_verification_text for mask in ["|| true", "|| :", "set +e"])
        or promote_positions.get("Reverify tested candidate provenance and revisions", len(promote_steps))
        >= promote_positions.get("Promote tested candidates to default-branch aliases", -1)
        or not all(
            marker in promote_verification_text
            for marker in [
                "Manifest.Digest",
                'gh attestation verify "oci://${source}"',
                "--bundle-from-oci",
                "--repo dosquartsdedocs/unaltraweb",
                "--signer-workflow dosquartsdedocs/unaltraweb/.github/workflows/docker-image.yml",
                '--source-digest "$GITHUB_SHA"',
                "org.opencontainers.image.revision",
                'if [ "$revision" != "$GITHUB_SHA" ]',
            ]
        )
    ):
        errors.append("docker-image.yml: branch promotion must reverify provenance, SHA tag, and revision")

    tested = _named_step(docker_test, "Record tested candidate digests")
    expected_outputs = {
        "runtime_digest": "${{ steps.tested.outputs.runtime_digest }}",
        "mcp_digest": "${{ steps.tested.outputs.mcp_digest }}",
        "manual_pdf_digest": "${{ steps.tested.outputs.manual_pdf_digest }}",
    }
    tested_text = str(tested.get("run", ""))
    expected_tested_env = {
        "MANUAL_PDF_DIGEST": "${{ needs.build-candidates.outputs.manual_pdf_digest }}",
        "MCP_DIGEST": "${{ needs.build-candidates.outputs.mcp_digest }}",
        "RUNTIME_DIGEST": "${{ needs.build-candidates.outputs.runtime_digest }}",
    }
    tested_position = test_step_positions.get("Record tested candidate digests", -1)
    if (
        docker_test.get("outputs") != expected_outputs
        or tested.get("id") != "tested"
        or tested.get("if") is not None
        or tested.get("env") != expected_tested_env
        or last_exact_test is None
        or tested_position <= last_exact_test
        or not all(
            marker in tested_text
            for marker in [
                "GITHUB_OUTPUT",
                "GITHUB_STEP_SUMMARY",
                "runtime_digest",
                "mcp_digest",
                "manual_pdf_digest",
            ]
        )
    ):
        errors.append("docker-image.yml: test-candidates may expose digests only after every candidate test passes")

    release = _named_step(docker_release, "Read release version and candidate receipt")
    release_text = str(release.get("run", ""))
    if (
        'receipt["components"].get(component_id)' not in release_text
        or 'component["reference"]' in release_text
        or "source_commit" not in release_text
    ):
        errors.append("docker-image.yml: release tags may promote only immutable digests recorded in the candidate receipt")
    release_verification = _named_step(docker_release, "Verify recorded candidate provenance and source binding")
    release_verification_text = str(release_verification.get("run", ""))
    if (
        "continue-on-error" in release_verification
        or any(mask in release_verification_text for mask in ["|| true", "|| :", "set +e"])
        or release_verification.get("env", {}).get("SOURCE_COMMIT")
        != "${{ steps.release.outputs.source_commit }}"
        or not all(
            marker in release_verification_text
            for marker in [
                "Manifest.Digest",
                'gh attestation verify "oci://${source}"',
                "--bundle-from-oci",
                "--repo dosquartsdedocs/unaltraweb",
                "--signer-workflow dosquartsdedocs/unaltraweb/.github/workflows/docker-image.yml",
                '--source-digest "$SOURCE_COMMIT"',
                'docker pull "$source"',
                "org.opencontainers.image.revision",
                'if [ "$revision" != "$SOURCE_COMMIT" ]',
            ]
        )
    ):
        errors.append("docker-image.yml: tag promotion must verify signed provenance bound to receipt source_commit")

    release_promotions = {
        "Promote reviewed runtime candidate": "runtime",
        "Promote reviewed MCP candidate": "mcp",
        "Promote reviewed manual PDF candidate": "manual_pdf",
    }
    release_steps = [step for step in docker_release.get("steps", []) if isinstance(step, dict)]
    expected_release_step_names = [
        "Checkout",
        "Set up Docker Buildx",
        "Read release version and candidate receipt",
        "Log in to GHCR",
        "Verify recorded candidate provenance and source binding",
        *release_promotions,
    ]
    if [str(step.get("name")) for step in release_steps] != expected_release_step_names:
        errors.append("docker-image.yml: promote-release step inventory differs from the reviewed boundary")
    release_step_positions = {
        str(step.get("name")): index for index, step in enumerate(release_steps) if step.get("name")
    }
    verification_position = release_step_positions.get(
        "Verify recorded candidate provenance and source binding", len(release_steps)
    )
    for name, component in release_promotions.items():
        step = _named_step(docker_release, name)
        run = str(step.get("run", ""))
        if (
            step.get("if") != f"steps.release.outputs.{component} != ''"
            or step.get("env", {}).get("SOURCE") != f"${{{{ steps.release.outputs.{component} }}}}"
            or "imagetools create" not in run
            or "--prefer-index=false" not in run
            or "Manifest.Digest" not in run
            or 'expected="${SOURCE##*@}"' not in run
            or any(mask in run for mask in ["|| true", "|| :", "set +e"])
            or release_step_positions.get(name, -1) <= verification_position
        ):
            errors.append(f"docker-image.yml:{name}: version aliases must use only its recorded candidate digest")

    project_compute = workflows.get("project-compute-image.yml", {})
    project_preflight = project_compute.get("jobs", {}).get("preflight", {})
    provider_checkout = _named_step(project_preflight, "Checkout workflow release gate")
    provider_settings = provider_checkout.get("with", {})
    if (
        provider_settings.get("repository") != "${{ job.workflow_repository }}"
        or provider_settings.get("ref") != "${{ job.workflow_sha }}"
    ):
        errors.append("project-compute-image.yml: provider checkout must use the defining reusable workflow repository and SHA")
    candidate_gate = _named_step(project_preflight, "Validate candidate core distribution")
    if (
        candidate_gate.get("if") != "github.ref_type == 'branch'"
        or "distribution-check" not in str(candidate_gate.get("run", ""))
        or "distribution-release-check" in str(candidate_gate.get("run", ""))
    ):
        errors.append("project-compute-image.yml: default-branch candidates must use only distribution-check")
    release_gate = _named_step(project_preflight, "Require release-ready core distribution")
    if (
        release_gate.get("if") != "github.ref_type == 'tag'"
        or "distribution-release-check" not in str(release_gate.get("run", ""))
        or release_gate.get("env", {}).get("GITHUB_DEFAULT_BRANCH") != "main"
    ):
        errors.append("project-compute-image.yml: vX.Y.Z publication must use distribution-release-check with the core default branch")

    codeql = workflows.get("codeql.yml", {})
    codeql_on = codeql.get("on", {})
    for event in ["push", "pull_request", "schedule"]:
        if event not in codeql_on:
            errors.append(f"codeql.yml: missing automatic {event} trigger")
    codeql_text = json.dumps(codeql)
    for language in ["javascript-typescript", "python", "ruby"]:
        if language not in codeql_text:
            errors.append(f"codeql.yml: missing {language} analysis")

    ci = workflows.get("ci.yml", {})
    errors.extend(ci_scope_errors(ci))
    errors.extend(triage_report_errors(workflows.get("metrics-update.yml"), "metrics-update.yml"))
    ci_on = ci.get("on", {})
    for event in ["push", "pull_request"]:
        if event not in ci_on:
            errors.append(f"ci.yml: missing automatic {event} trigger")
    ci_text = json.dumps(ci)
    for job_name in ["python", "distribution"]:
        checkout = _named_step(ci.get("jobs", {}).get(job_name, {}), "Checkout")
        if checkout.get("with", {}).get("fetch-depth") != 0:
            errors.append(f"ci.yml:{job_name}: checkout must fetch history for reviewed core SHA validation")
    for marker in [
        "compileall", "unittest discover", "git diff --check", "distribution-check",
        "wheel-check", "gem-check", "reproducible-site-check", "mcp-smoke-prebuilt", "docs-build",
    ]:
        if marker not in ci_text:
            errors.append(f"ci.yml: missing required check {marker}")
    ci_docker = ci.get("jobs", {}).get("docker", {})
    published_pdf_gate = _named_step(ci.get("jobs", {}).get("distribution", {}), "Test published PDF deployment provenance")
    if published_pdf_gate != {
        "name": "Test published PDF deployment provenance",
        "env": {
            "UNALTRAWEB_DEPLOY_PROVENANCE_DOCKER": "1",
            "UNALTRAWEB_DEPLOY_PROVENANCE_SOURCE_SHA": "${{ github.event.pull_request.head.sha || github.sha }}",
        },
        "run": "PYTHONPATH=test python -m unittest test_deploy_provenance.PublishedDeployProvenanceTests",
    }:
        errors.append("ci.yml: published PDF deployment provenance must run unconditionally with real Docker")
    ruby_tests = str(_named_step(ci_docker, "Test all Ruby files").get("run") or "")
    if not all(
        marker in ruby_tests
        for marker in ["$PWD:/work:ro", "globstar", "test/**/*_test.rb", "bundle exec ruby"]
    ):
        errors.append("ci.yml: Docker runtime must run every Ruby test from a read-only source mount")
    manual_pdf_tests = str(_named_step(ci_docker, "Test all manual PDF integrations").get("run") or "")
    if "-m unittest discover -s test/manual_pdf -p 'test_*_integration.py'" not in manual_pdf_tests:
        errors.append("ci.yml: manual PDF image must run every test_*_integration.py suite")
    mcp_smoke = _named_step(ci_docker, "Smoke test MCP")
    mcp_smoke_run = str(mcp_smoke.get("run") or "")
    if (
        mcp_smoke.get("env") != {
            "MCP_IMAGE": "unaltraweb-mcp:ci",
            "MCP_SMOKE_MANUAL_PDF_IMAGE": "unaltraweb-manual-pdf:ci",
        }
        or "continue-on-error" in mcp_smoke
        or not all(
            marker in mcp_smoke_run
            for marker in [
                "mcp-smoke-prebuilt",
                'MCP_IMAGE="$MCP_IMAGE"',
                'MCP_SMOKE_MANUAL_PDF_IMAGE="$MCP_SMOKE_MANUAL_PDF_IMAGE"',
            ]
        )
    ):
        errors.append("ci.yml: MCP smoke must pair MCP and manual PDF images built from the same checkout")

    package = workflows.get("package-prepare.yml", {})
    package_text = json.dumps(package)
    for marker in ["distribution-check", "wheel-check", "gem-check", "sha256sum", "actions/upload-artifact@"]:
        if marker not in package_text:
            errors.append(f"package-prepare.yml: missing release preparation step {marker}")
    for forbidden in ["gem push", "twine upload", "gh release create", "docker push"]:
        if forbidden in package_text:
            errors.append(f"package-prepare.yml: forbidden publication command {forbidden}")
    if "${{ github.sha }}" not in package_text or '"overwrite": false' not in package_text:
        errors.append("package-prepare.yml: artifact must be SHA-named and immutable")
    if package.get("permissions", {}).get("contents") != "read" or len(package.get("permissions", {})) != 1:
        errors.append("package-prepare.yml: candidate preparation must have read-only repository permissions")

    package_publish = workflows.get("package-publish.yml")
    if package_publish is None:
        errors.append("missing trusted language-package publication workflow: package-publish.yml")
    else:
        if set(package_publish) != {"name", "on", "permissions", "concurrency", "jobs"}:
            errors.append("package-publish.yml: workflow contains authority outside the reviewed structure")
        publish_on = package_publish.get("on", {})
        if set(publish_on) != {"workflow_dispatch"}:
            errors.append("package-publish.yml: package publication must be workflow_dispatch-only")
        publish_inputs = publish_on.get("workflow_dispatch", {}).get("inputs", {})
        expected_publish_inputs = {
            "publisher_sha": {"required": True, "type": "string"},
            "release_tag": {"required": True, "type": "string"},
            "release_tag_object": {"required": True, "type": "string"},
            "receipt_sha256": {"required": True, "type": "string"},
            "package_run_id": {"required": True, "type": "string"},
            "publish_target": {
                "required": True,
                "type": "choice",
                "default": "all",
                "options": ["all", "pypi", "rubygems"],
            },
        }
        if not isinstance(publish_inputs, dict) or set(publish_inputs) != set(expected_publish_inputs):
            errors.append("package-publish.yml: dispatch input inventory differs from policy")
        else:
            for input_name, expected in expected_publish_inputs.items():
                actual = publish_inputs.get(input_name, {})
                if any(actual.get(key) != value for key, value in expected.items()):
                    errors.append(f"package-publish.yml: {input_name} input differs from policy")
        if package_publish.get("permissions") != {}:
            errors.append("package-publish.yml: workflow must grant no default permissions")
        if package_publish.get("concurrency") != {
            "group": "package-publish-${{ inputs.release_tag }}",
            "cancel-in-progress": False,
        }:
            errors.append("package-publish.yml: publication must use release-scoped non-cancelling concurrency")

        publish_jobs = package_publish.get("jobs", {})
        if set(publish_jobs) != {"verify", "publish-pypi", "publish-rubygems"}:
            errors.append("package-publish.yml: workflow must contain only verify and two registry jobs")
        verify_job = publish_jobs.get("verify", {})
        verify_policy_sha256 = hashlib.sha256(
            json.dumps(verify_job, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if verify_policy_sha256 != PACKAGE_PUBLISH_VERIFY_POLICY_SHA256:
            errors.append("package-publish.yml: verification job differs from the exact reviewed structure")
        if set(verify_job) != {"runs-on", "timeout-minutes", "permissions", "steps"}:
            errors.append("package-publish.yml: verification job structure differs from policy")
        if verify_job.get("runs-on") != "ubuntu-24.04" or verify_job.get("timeout-minutes") != 15:
            errors.append("package-publish.yml: verification job must use the reviewed hosted runner boundary")
        if verify_job.get("permissions") != {"actions": "read", "contents": "read"}:
            errors.append("package-publish.yml: verification job must have only actions/content read access")
        verify_steps = verify_job.get("steps", [])
        verify_names = [str(step.get("name") or "") for step in verify_steps if isinstance(step, dict)]
        expected_verify_names = [
            "Validate publication request",
            "Checkout reviewed publisher",
            "Checkout exact release tag",
            "Validate exact release checkout",
            "Authorize package candidate run",
            "Download recorded package artifact",
            "Verify and stage recorded package candidates",
            "Upload verified wheel",
            "Upload verified gem",
        ]
        if verify_names != expected_verify_names:
            errors.append("package-publish.yml: verification step inventory or order differs from policy")
        verify_text = json.dumps(verify_job)
        for marker in [
            "refs/heads/${DEFAULT_BRANCH}",
            "PUBLISHER_SHA",
            "GITHUB_SHA",
            "RELEASE_TAG_OBJECT",
            "RECEIPT_SHA256",
            "verify_package_publish.py release",
            "--receipt-sha256",
            "/actions/runs/${PACKAGE_RUN_ID}",
            "/actions/runs/${PACKAGE_RUN_ID}/artifacts?per_page=100",
            "release-candidates.json",
            "verify_package_publish.py authorize",
            "verify_package_publish.py stage",
            "artifact-ids",
            "overwrite",
        ]:
            if marker not in verify_text:
                errors.append(f"package-publish.yml: missing unprivileged package verification gate {marker}")
        for forbidden in ["id-token", "gem push", "twine upload", "gh-action-pypi-publish", "configure-rubygems-credentials"]:
            if forbidden in verify_text:
                errors.append(f"package-publish.yml: verification job contains publication authority {forbidden}")
        verify_run_text = _run_text(verify_job)
        for forbidden in ["pip install", "make -C release-source", "make --no-print-directory -C release-source", "release-source/scripts/"]:
            if forbidden in verify_run_text:
                errors.append(f"package-publish.yml: verification job must not execute release source: {forbidden}")

        publisher_checkout = _named_step(verify_job, "Checkout reviewed publisher")
        release_checkout = _named_step(verify_job, "Checkout exact release tag")
        if publisher_checkout.get("with") != {
            "ref": "${{ github.sha }}",
            "path": ".package-publisher",
            "persist-credentials": False,
        }:
            errors.append("package-publish.yml: publisher checkout must use the reviewed workflow SHA")
        if release_checkout.get("with") != {
            "fetch-depth": 0,
            "ref": "refs/tags/${{ inputs.release_tag }}",
            "path": "release-source",
            "persist-credentials": False,
        }:
            errors.append("package-publish.yml: release checkout must use the exact tag with full history")
        expected_release_validation = (
            "python3 .package-publisher/scripts/verify_package_publish.py release \\\n"
            "  --repository-dir release-source \\\n"
            "  --receipt release-source/release-candidates.json \\\n"
            "  --release-tag \"$RELEASE_TAG\" \\\n"
            "  --tag-object \"$RELEASE_TAG_OBJECT\" \\\n"
            "  --receipt-sha256 \"$RECEIPT_SHA256\" \\\n"
            "  --default-branch \"$DEFAULT_BRANCH\""
        )
        if str(_named_step(verify_job, "Validate exact release checkout").get("run") or "").strip() != expected_release_validation:
            errors.append("package-publish.yml: release validation must use only the reviewed publisher verifier")
        download_candidate = _named_step(verify_job, "Download recorded package artifact")
        if download_candidate.get("with") != {
            "artifact-ids": "${{ steps.authorize.outputs.artifact-id }}",
            "github-token": "${{ github.token }}",
            "repository": "${{ github.repository }}",
            "run-id": "${{ inputs.package_run_id }}",
            "path": "incoming",
            "merge-multiple": True,
        }:
            errors.append("package-publish.yml: candidate download must use the authorized artifact ID and run")
        expected_stage = (
            "python3 .package-publisher/scripts/verify_package_publish.py stage \\\n"
            "  --receipt release-source/release-candidates.json \\\n"
            "  --release-tag \"$RELEASE_TAG\" \\\n"
            "  --receipt-sha256 \"$RECEIPT_SHA256\" \\\n"
            "  --candidate-dir incoming \\\n"
            "  --output-dir verified"
        )
        if str(_named_step(verify_job, "Verify and stage recorded package candidates").get("run") or "").strip() != expected_stage:
            errors.append("package-publish.yml: candidate staging command differs from policy")
        expected_verified_uploads = {
            "Upload verified wheel": {
                "name": "verified-pypi-${{ inputs.release_tag }}-${{ github.run_id }}",
                "path": "verified/pypi/",
                "if-no-files-found": "error",
                "compression-level": 0,
                "overwrite": False,
                "retention-days": 7,
            },
            "Upload verified gem": {
                "name": "verified-rubygems-${{ inputs.release_tag }}-${{ github.run_id }}",
                "path": "verified/rubygems/",
                "if-no-files-found": "error",
                "compression-level": 0,
                "overwrite": False,
                "retention-days": 7,
            },
        }
        for step_name, expected_with in expected_verified_uploads.items():
            if _named_step(verify_job, step_name).get("with") != expected_with:
                errors.append(f"package-publish.yml: {step_name} must preserve the verified same-run artifact")

        expected_registry_jobs = {
            "publish-pypi": {
                "needs": "verify",
                "if": "${{ inputs.publish_target == 'all' || inputs.publish_target == 'pypi' }}",
                "runs-on": "ubuntu-24.04",
                "timeout-minutes": 10,
                "environment": "pypi",
                "permissions": {"actions": "read", "id-token": "write"},
                "steps": [
                    {
                        "name": "Download verified wheel",
                        "uses": "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093",
                        "with": {
                            "name": "verified-pypi-${{ inputs.release_tag }}-${{ github.run_id }}",
                            "path": "dist",
                        },
                    },
                    {
                        "name": "Publish exact wheel to PyPI",
                        "uses": PYPI_PUBLISH_IMAGE,
                        "env": {
                            "INPUT_USER": "__token__",
                            "INPUT_PASSWORD": "",
                            "INPUT_REPOSITORY_URL": "https://upload.pypi.org/legacy/",
                            "INPUT_PACKAGES_DIR": "dist",
                            "INPUT_VERIFY_METADATA": "true",
                            "INPUT_SKIP_EXISTING": "false",
                            "INPUT_VERBOSE": "true",
                            "INPUT_PRINT_HASH": "true",
                            "INPUT_ATTESTATIONS": "true",
                        },
                    },
                ],
            },
            "publish-rubygems": {
                "needs": "verify",
                "if": "${{ inputs.publish_target == 'all' || inputs.publish_target == 'rubygems' }}",
                "runs-on": "ubuntu-24.04",
                "timeout-minutes": 10,
                "environment": "rubygems",
                "permissions": {"actions": "read", "id-token": "write"},
                "steps": [
                    {
                        "name": "Download verified gem",
                        "uses": "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093",
                        "with": {
                            "name": "verified-rubygems-${{ inputs.release_tag }}-${{ github.run_id }}",
                            "path": "gem-dist",
                        },
                    },
                    {
                        "name": "Configure short-lived RubyGems credentials",
                        "uses": "rubygems/configure-rubygems-credentials@dc5a8d8553e6ee01fc26761a49e99e733d17954a",
                    },
                    {
                        "name": "Publish exact gem to RubyGems",
                        "shell": "bash",
                        "run": (
                            "set -euo pipefail\n"
                            "shopt -s nullglob\n"
                            "candidates=(gem-dist/*.gem)\n"
                            "if [[ \"${#candidates[@]}\" -ne 1 ]]; then\n"
                            "  printf 'Expected exactly one verified gem, found %s\\n' \"${#candidates[@]}\" >&2\n"
                            "  exit 1\n"
                            "fi\n"
                            "gem push --host https://rubygems.org \"${candidates[0]}\"\n"
                        ),
                    },
                ],
            },
        }
        for job_name, expected_job in expected_registry_jobs.items():
            if publish_jobs.get(job_name) != expected_job:
                errors.append(f"package-publish.yml:{job_name}: privileged registry job differs from exact policy")

    deploy = workflows.get("site-deploy.yml")
    if deploy is None:
        errors.append("missing reusable latest site workflow: site-deploy.yml")
    else:
        deploy_text = json.dumps(deploy)
        errors.extend(f"site-deploy.yml: {error}" for error in reusable_deploy_input_errors(deploy))
        for marker in [
            "refs/heads/main",
            "github.sha",
            "latest",
            "public-paths",
            "git",
            "ls-files",
            "unaltraweb-manual-pdf@sha256:",
            "MANUAL_PDF_IMAGE",
            "SOURCE_DATE_EPOCH",
            "git show --no-patch --format=%ct",
            "docker pull",
            "docker image inspect",
            "org.opencontainers.image.revision",
        ]:
            if marker not in deploy_text:
                errors.append(f"site-deploy.yml: missing latest publication gate {marker}")
        if deploy.get("permissions", {}).get("contents") != "read":
            errors.append("site-deploy.yml: reusable workflow must default to contents: read")
        deploy_build = deploy.get("jobs", {}).get("build", {})
        provenance_step = _named_step(deploy_build, "Verify manual PDF image provenance")
        if provenance_step.get("env") != {
            "WORKFLOW_REPOSITORY": "${{ job.workflow_repository }}",
            "WORKFLOW_SHA": "${{ job.workflow_sha }}",
        }:
            errors.append("site-deploy.yml: PDF worker provenance must use the defining job workflow identity")
        provenance_text = str(provenance_step.get("run") or "")
        for marker in ["MANUAL_PDF_IMAGE", "WORKFLOW_REPOSITORY", "WORKFLOW_SHA", "docker pull", "docker image inspect", "org.opencontainers.image.revision"]:
            if marker not in provenance_text:
                errors.append(f"site-deploy.yml: PDF worker provenance check missing {marker}")
        if '[[ "$image_revision" != "$expected_pdf_revision" ]]' not in provenance_text:
            errors.append("site-deploy.yml: PDF worker revision label must be compared with its recorded producer SHA")
        provenance_sha256 = hashlib.sha256(
            json.dumps({key: value for key, value in provenance_step.items() if key != "if"}, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if (provenance_sha256 != DEPLOY_PDF_PROVENANCE_POLICY_SHA256
                or provenance_step.get("if") != "${{ inputs.manual-pdf-delivery == 'local-build' }}"):
            errors.append("site-deploy.yml: PDF digest/producer gate differs from the exact reviewed structure")
        errors.extend(external_manual_delivery_errors(deploy))
        try:
            contract = json.loads((ROOT / "src/unaltraweb_mcp/component-contract.json").read_text())
            records = contract["deployment_contract"]["manual_pdf_workers"]
            if sum(row.get("reference") == integration["manual_pdf_image"] for row in records) != 1:
                errors.append("site-deploy.yml: selected PDF worker has no reviewed digest/producer record")
        except (OSError, ValueError, KeyError, TypeError):
            errors.append("site-deploy.yml: missing or invalid provider deployment records")
        if "docker pull" in provenance_text and "docker image inspect" in provenance_text and provenance_text.index("docker pull") > provenance_text.index("docker image inspect"):
            errors.append("site-deploy.yml: PDF worker digest must be pulled before its revision label is inspected")
        if "${{ github.workflow_sha }}" in deploy_text or "${{ github.workflow_repository }}" in deploy_text:
            errors.append("site-deploy.yml: reusable provider identity must not come from the caller's github workflow context")
        build_step_names = [str(step.get("name") or "") for step in deploy_build.get("steps", []) if isinstance(step, dict)]
        if "Verify manual PDF image provenance" not in build_step_names or "Reject versioned manual publication outputs" not in build_step_names:
            errors.append("site-deploy.yml: PDF worker provenance must run before publication output processing")
        elif build_step_names.index("Verify manual PDF image provenance") > build_step_names.index("Reject versioned manual publication outputs"):
            errors.append("site-deploy.yml: PDF worker provenance must run before publication output processing")
        for name in ("prepare-inputs", "prepare-inputs-sha256"):
            declaration = deploy.get("on", {}).get("workflow_call", {}).get("inputs", {}).get(name, {})
            if declaration.get("type") != "string" or declaration.get("required") is not False or declaration.get("default") != "":
                errors.append("site-deploy.yml: optional pinned early preparation input pair is missing")
        early = _named_step(deploy_build, "Prepare pinned manual inputs before checks")
        checkout = _named_step(deploy_build, "Checkout provider-owned input preparation")
        if (checkout.get("uses") != "actions/checkout@11d5960a326750d5838078e36cf38b85af677262"
                or checkout.get("with") != {"repository": "${{ job.workflow_repository }}", "ref": "${{ job.workflow_sha }}",
                                            "path": ".unaltraweb-inputs-core", "persist-credentials": False}
                or checkout.get("if") != "${{ inputs.prepare-inputs != '' }}"):
            errors.append("site-deploy.yml: input preparation must use the defining immutable provider revision")
        if (early.get("if") != "${{ inputs.prepare-inputs != '' }}" or "continue-on-error" in early
                or early.get("env") != {"PREPARE_INPUTS": "${{ inputs.prepare-inputs }}", "PREPARE_INPUTS_SHA256": "${{ inputs.prepare-inputs-sha256 }}", "WORKFLOW_SHA": "${{ job.workflow_sha }}"}
                or not all(marker in str(early.get("run", "")) for marker in ("unaltraweb_mcp.input_preparation", '--config "$PREPARE_INPUTS"', '--sha256 "$PREPARE_INPUTS_SHA256"', "--fetch"))):
            errors.append("site-deploy.yml: early preparation must be explicit, hash-bound and fail closed")
        early_position = build_step_names.index("Prepare pinned manual inputs before checks") if "Prepare pinned manual inputs before checks" in build_step_names else len(build_step_names)
        if early_position == len(build_step_names) or any(early_position >= build_step_names.index(name)
               for name in ("Check computation freshness", "Check Vega visualization freshness", "Check published manual PDFs", "Sync manual PDFs")
               if name in build_step_names):
            errors.append("site-deploy.yml: input preparation must precede all freshness and PDF controls")

    stable = workflows.get("site-release.yml")
    if stable is None:
        errors.append("missing reusable stable manual workflow: site-release.yml")
    else:
        stable_text = json.dumps(stable)
        if set(stable) != {"name", "on", "permissions", "concurrency", "jobs"}:
            errors.append("site-release.yml: stable workflow contains authority outside the reviewed structure")
        stable_on = stable.get("on", {})
        if set(stable_on) != {"workflow_call"}:
            errors.append("site-release.yml: stable publication must be workflow_call-only")
        workflow_call = stable_on.get("workflow_call", {})
        if set(workflow_call) != {"inputs", "secrets"} or workflow_call.get("secrets") != {
            name: {"required": False} for name in (
                "candidate_s3_access_key_id", "candidate_s3_secret_access_key", "candidate_s3_session_token"
            )
        }:
            errors.append("site-release.yml: stable workflow_call may only declare reviewed inputs and optional project S3 secrets")
        stable_inputs = workflow_call.get("inputs", {})
        expected_stable_inputs = {
            "selector",
            "reviewed_sha",
            "candidate_manifest_sha256",
            "core_sha",
            "manual_pdf_image",
            "site_build_image",
            "vegavisuals_sha",
            "ruby_version",
            "python_version",
            "prepare_inputs",
            "prepare_inputs_sha256",
        }
        if set(stable_inputs) != expected_stable_inputs:
            errors.append("site-release.yml: stable workflow input inventory differs from the reviewed contract")
        for name in ("prepare_inputs", "prepare_inputs_sha256"):
            declaration = stable_inputs.get(name, {})
            if declaration.get("type") != "string" or declaration.get("required") is not False or declaration.get("default") != "":
                errors.append("site-release.yml: optional pinned early preparation input pair is missing")
        for input_name in ["selector", "reviewed_sha", "candidate_manifest_sha256", "core_sha", "manual_pdf_image", "site_build_image"]:
            if stable_inputs.get(input_name, {}).get("required") is not True:
                errors.append(f"site-release.yml: {input_name} must be required")
        jobs = stable.get("jobs", {})
        if set(jobs) != {"prepare", "publish"}:
            errors.append("site-release.yml: stable workflow must contain only prepare and publish jobs")
        prepare = jobs.get("prepare", {})
        publish = jobs.get("publish", {})
        if stable.get("permissions") != {"contents": "read"}:
            errors.append("site-release.yml: stable workflow must default to only contents: read")
        if prepare.get("permissions") != {"contents": "read"}:
            errors.append("site-release.yml: preparation job must have only contents: read")
        expected_concurrency = {
            "group": "stable-manual-${{ github.repository }}-${{ inputs.selector }}",
            "cancel-in-progress": False,
        }
        if stable.get("concurrency") != expected_concurrency:
            errors.append("site-release.yml: stable publication must use the reviewed non-cancelling concurrency key")
        prepare_text = json.dumps(prepare)
        for forbidden in ["gh release create", "gh release edit", "contents: write"]:
            if forbidden in prepare_text:
                errors.append(f"site-release.yml: preparation job contains publication authority: {forbidden}")
        for marker in [
            "manual-release-prepare",
            "actions/upload-artifact@",
            "SHA256SUMS",
            "reviewed_sha",
            "candidate_manifest_sha256",
            "core_sha",
            "manual_pdf_image",
            "site_build_image",
            "LOCAL_CORE",
            "SOURCE_DATE_EPOCH",
            "source_date_epoch",
            "unaltraweb-mcp@sha256:",
            "UNALTRAWEB_MCP_IMAGE_REFERENCE",
            "SITE_BUILD_PYTHON_VERSION",
            "platform.python_version()",
            "visualization-check",
            "VEGAVISUALS_PATH",
            "VEGAVISUALS_DIR",
            "--network none",
            "dst=/reviewed-core,readonly",
        ]:
            if marker not in stable_text:
                errors.append(f"site-release.yml: missing stable release evidence {marker}")
        request_step = _named_step(prepare, "Validate stable release request")
        request_text = str(request_step.get("run") or "")
        request_env = request_step.get("env", {})
        if (
            request_env.get("WORKFLOW_SHA") != "${{ job.workflow_sha }}"
            or request_env.get("WORKFLOW_REF") != "${{ job.workflow_ref }}"
            or request_env.get("WORKFLOW_REPOSITORY") != "${{ job.workflow_repository }}"
        ):
            errors.append("site-release.yml: stable request must bind core authority to the defining reusable workflow")
        for marker in ["CORE_SHA", "WORKFLOW_SHA", "WORKFLOW_REF", "WORKFLOW_REPOSITORY", "WORKFLOW_FILE_PATH"]:
            if marker not in request_text:
                errors.append(f"site-release.yml: stable request identity check missing {marker}")
        early = _named_step(prepare, "Prepare pinned manual inputs before checks")
        if (early.get("if") is not None or "continue-on-error" in early
                or early.get("env") != {"PREPARE_INPUTS": "${{ inputs.prepare_inputs }}", "PREPARE_INPUTS_SHA256": "${{ inputs.prepare_inputs_sha256 }}"}
                or not all(marker in str(early.get("run", "")) for marker in ("unaltraweb_mcp.input_preparation", '--sha256 "$PREPARE_INPUTS_SHA256"', "--fetch"))):
            errors.append("site-release.yml: early preparation must be explicit, hash-bound and fail closed")
        names = [step.get("name") for step in prepare.get("steps", []) if isinstance(step, dict)]
        if "Prepare pinned manual inputs before checks" not in names or names.index("Prepare pinned manual inputs before checks") >= names.index("Verify Vega visualization outputs"):
            errors.append("site-release.yml: input preparation must precede Vega and PDF controls")

        storage_cli = 'PYTHONPATH="$UNALTRAWEB_CORE_DIR/src" python -m unaltraweb_mcp.candidate_storage'
        github_if = "${{ steps.storage.outputs.transport == 'github-actions' }}"
        s3_if = "${{ steps.storage.outputs.transport == 's3-private' }}"
        s3_secrets = {f"UNALTRAWEB_S3_{key}": "${{ secrets.candidate_s3_" + key.lower() + " }}" for key in ("ACCESS_KEY_ID", "SECRET_ACCESS_KEY", "SESSION_TOKEN")}
        expected_transfer_steps = [
            {"name": "Freeze project candidate storage policy", "id": "storage", "run": storage_cli + ' plan --project "$GITHUB_WORKSPACE" --output "$RUNNER_TEMP/candidate-storage.json" --github-output "$GITHUB_OUTPUT"'},
            {"name": "Install optional candidate storage SDK", "if": s3_if, "run": 'python -m pip install -r "$UNALTRAWEB_CORE_DIR/scripts/manual/candidate-storage-s3-requirements.txt"'},
            {"name": "Seal exact release candidate transfer", "id": "seal", "run": storage_cli + ' seal --policy "$RUNNER_TEMP/candidate-storage.json" --assets "$RUNNER_TEMP/release-assets" --output "$RUNNER_TEMP/release-transfer" --github-output "$GITHUB_OUTPUT"'},
            {"name": "Upload immutable release candidate", "id": "candidate_upload", "if": github_if,
             "uses": "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", "with": {
                 "name": "stable-manual-${{ inputs.selector }}-${{ inputs.reviewed_sha }}-${{ github.run_id }}-${{ github.run_attempt }}",
                 "path": "${{ runner.temp }}/release-transfer", "if-no-files-found": "error",
                 "retention-days": "${{ steps.storage.outputs.retention_days }}", "overwrite": False}},
            {"name": "Require exact prepared GitHub artifact ID", "if": github_if,
             "env": {"ARTIFACT_ID": "${{ steps.candidate_upload.outputs.artifact-id }}"}, "run": '[[ "$ARTIFACT_ID" =~ ^[1-9][0-9]{0,19}$ ]]'},
            {"name": "Read back exact GitHub candidate", "if": github_if,
             "uses": "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093", "with": {
                 "artifact-ids": "${{ steps.candidate_upload.outputs.artifact-id }}", "merge-multiple": True, "path": "${{ runner.temp }}/release-readback"}},
            {"name": "Verify GitHub transfer readback", "if": github_if, "env": {"TRANSFER_SHA256": "${{ steps.seal.outputs.sha256 }}"},
             "run": storage_cli + ' verify --policy "$RUNNER_TEMP/candidate-storage.json" --package "$RUNNER_TEMP/release-readback" --sha256 "$TRANSFER_SHA256"'},
            {"name": "Upload and read back private S3 candidate", "if": s3_if,
             "env": {"TRANSFER_SHA256": "${{ steps.seal.outputs.sha256 }}", **s3_secrets},
             "run": storage_cli + ' s3-upload --policy "$RUNNER_TEMP/candidate-storage.json" --package "$RUNNER_TEMP/release-transfer" --sha256 "$TRANSFER_SHA256"'},
        ]
        for expected in expected_transfer_steps:
            if _named_step(prepare, expected["name"]) != expected:
                errors.append("site-release.yml: candidate transfer differs from exact versioned storage policy: " + expected["name"])
        positions = {step.get("name"): index for index, step in enumerate(prepare.get("steps", [])) if isinstance(step, dict)}
        if not (positions.get("Freeze project candidate storage policy", 10000) < positions.get("Verify stable site-build image runtime", -1)
                < positions.get("Seal exact release candidate transfer", -1)):
            errors.append("site-release.yml: candidate policy must be frozen before untrusted builds and seal after builds")
        for step in prepare.get("steps", []):
            if isinstance(step, dict) and "secrets." in json.dumps(step) and step.get("name") != "Upload and read back private S3 candidate":
                errors.append("site-release.yml: S3 credentials must be scoped only to the private transfer step")

        expected_publish = {
            "needs": "prepare",
            "runs-on": "ubuntu-latest",
            "environment": "stable-release",
            "permissions": {"contents": "write"},
            "env": {
                "CORE_SHA": "${{ inputs.core_sha }}",
                "CANDIDATE_MANIFEST_SHA256": "${{ inputs.candidate_manifest_sha256 }}",
                "MANUAL_PDF_IMAGE": "${{ inputs.manual_pdf_image }}",
                "PYTHON_VERSION": "${{ inputs.python_version }}",
                "REVIEWED_SHA": "${{ inputs.reviewed_sha }}",
                "RUBY_VERSION": "${{ inputs.ruby_version }}",
                "SELECTOR": "${{ inputs.selector }}",
                "SITE_BUILD_IMAGE": "${{ inputs.site_build_image }}",
                "VEGAVISUALS_SHA": "${{ inputs.vegavisuals_sha }}",
                "STORAGE_POLICY_JSON": "${{ needs.prepare.outputs.policy_json }}",
                "TRANSFER_SHA256": "${{ needs.prepare.outputs.transfer_sha256 }}",
                "TRANSFER_ENVELOPE_BYTES": "${{ needs.prepare.outputs.envelope_bytes }}",
            },
            "steps": [
                {
                    "name": "Checkout reviewed release verifier",
                    "uses": "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
                    "with": {
                        "repository": "${{ job.workflow_repository }}",
                        "ref": "${{ job.workflow_sha }}",
                        "path": ".unaltraweb-release-core",
                        "persist-credentials": False,
                    },
                },
                {
                    "name": "Setup privileged verifier Python",
                    "uses": "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
                    "with": {"python-version": "${{ inputs.python_version }}"},
                },
                {
                    "name": "Require exact prepared GitHub artifact ID",
                    "if": "${{ needs.prepare.outputs.transport == 'github-actions' }}",
                    "env": {"ARTIFACT_ID": "${{ needs.prepare.outputs.github_artifact_id }}"},
                    "run": '[[ "$ARTIFACT_ID" =~ ^[1-9][0-9]{0,19}$ ]]',
                },
                {
                    "name": "Download prepared candidate",
                    "if": "${{ needs.prepare.outputs.transport == 'github-actions' }}",
                    "uses": "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093",
                    "with": {"artifact-ids": "${{ needs.prepare.outputs.github_artifact_id }}", "merge-multiple": True, "path": "${{ runner.temp }}/release-transfer"},
                },
                {
                    "name": "Install privileged optional candidate SDK",
                    "if": "${{ needs.prepare.outputs.transport == 's3-private' }}",
                    "run": "python -m pip install -r .unaltraweb-release-core/scripts/manual/candidate-storage-s3-requirements.txt",
                },
                {
                    "name": "Download exact private S3 candidate",
                    "if": "${{ needs.prepare.outputs.transport == 's3-private' }}",
                    "env": s3_secrets,
                    "run": 'PYTHONPATH=.unaltraweb-release-core/src python -m unaltraweb_mcp.candidate_storage s3-download --policy-json-env STORAGE_POLICY_JSON --sha256 "$TRANSFER_SHA256" --envelope-bytes "$TRANSFER_ENVELOPE_BYTES" --output "$RUNNER_TEMP/release-transfer"',
                },
                {
                    "name": "Verify and receive native release assets",
                    "run": 'PYTHONPATH=.unaltraweb-release-core/src python -m unaltraweb_mcp.candidate_storage receive --policy-json-env STORAGE_POLICY_JSON --package "$RUNNER_TEMP/release-transfer" --sha256 "$TRANSFER_SHA256" --output release-assets',
                },
                {
                    "name": "Publish verified stable release",
                    "env": {
                        "GH_TOKEN": "${{ github.token }}",
                        "WORKFLOW_FILE_PATH": "${{ job.workflow_file_path }}",
                        "WORKFLOW_REF": "${{ job.workflow_ref }}",
                        "WORKFLOW_REPOSITORY": "${{ job.workflow_repository }}",
                        "WORKFLOW_SHA": "${{ job.workflow_sha }}",
                    },
                    "run": "exec bash .unaltraweb-release-core/scripts/manual/publish_release.sh",
                },
            ],
        }
        if publish != expected_publish:
            errors.append("site-release.yml: privileged publication job differs from the exact reviewed structure")

    source_path = ROOT / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/source-checks.yml.tmpl"
    try:
        source_control = load_workflow(source_path)
    except Exception as exc:
        errors.append(f"scaffold source-checks.yml: invalid YAML: {exc}")
    else:
        errors.extend(triage_report_errors(source_control, "source-checks.yml.tmpl"))

    scaffold_path = ROOT / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl"
    try:
        scaffold = load_scaffold_deploy(scaffold_path, integration)
    except Exception as exc:
        errors.append(f"scaffold deploy.yml: invalid YAML: {exc}")
    else:
        scaffold_on = scaffold.get("on", {})
        if set(scaffold_on) != {"workflow_dispatch"}:
            errors.append("scaffold deploy.yml: latest deployment must be workflow_dispatch-only")
        dispatch_inputs = scaffold_on.get("workflow_dispatch", {}).get("inputs", {})
        if dispatch_inputs.get("reviewed_sha", {}).get("required") is not True:
            errors.append("scaffold deploy.yml: reviewed_sha must be required")
        scaffold_text = json.dumps(scaffold)
        for marker in ["refs/heads/main", "github.sha", "reviewed_sha"]:
            if marker not in scaffold_text:
                errors.append(f"scaffold deploy.yml: missing reviewed-main gate {marker}")
        if '"contents": "write"' in scaffold_text:
            errors.append("scaffold deploy.yml: latest Pages caller must not receive contents: write")
        reusable_jobs = _job_uses(scaffold)
        if len(reusable_jobs) != 1:
            errors.append("scaffold deploy.yml: expected exactly one reusable deployment job")
        else:
            job_name, uses = reusable_jobs[0]
            action, separator, revision = uses.rpartition("@")
            if not separator or action != integration["site_deploy_workflow"] or not FULL_SHA.fullmatch(revision):
                errors.append(f"scaffold deploy.yml:{job_name}: reusable workflow must use an immutable unaltraweb SHA")
            elif revision != integration["site_deploy_workflow_sha"]:
                errors.append(f"scaffold deploy.yml:{job_name}: reusable workflow SHA has not been reviewed")
            reusable_job = scaffold.get("jobs", {}).get(job_name, {})
            if reusable_job.get("needs") != "validate":
                errors.append("scaffold deploy.yml: reusable deployment must depend on caller-side reviewed-main validation")
            settings = reusable_job.get("with", {})
            expected_settings = {
                "reviewed_sha": "${{ inputs.reviewed_sha }}",
                "manual-pdf-image": integration["manual_pdf_image"],
                "manual-pdf-delivery": "local-build",
                "check-manual-pdf": False,
                "sync-manual-pdf": True,
                "vegavisuals-sha": integration["vegavisuals_sha"],
            }
            if settings != expected_settings:
                errors.append("scaffold deploy.yml: caller must use the exact reviewed source and PDF input shape")
    return errors


def main() -> int:
    errors = validate_workflows()
    print(json.dumps({"ok": not errors, "errors": errors}, indent=2, sort_keys=True))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
