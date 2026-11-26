from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.validate_workflows import JOB_ENV_RUNNER_CONTEXT, load_workflow, site_check_build_errors, validate_workflows
from scripts.validate_workflows import ci_scope_errors, triage_report_errors


class WorkflowTests(unittest.TestCase):
    def test_repository_workflows_satisfy_static_policy(self) -> None:
        self.assertEqual(validate_workflows(), [])

    def test_loader_preserves_on_and_rejects_duplicate_keys(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "workflow.yml"
            path.write_text("on:\n  push:\njobs: {}\n", encoding="utf-8")
            self.assertIn("on", load_workflow(path))
            path.write_text("name: first\nname: second\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
                load_workflow(path)

    def test_job_environment_runner_context_pattern_uses_only_the_context_root(self) -> None:
        self.assertIsNotNone(JOB_ENV_RUNNER_CONTEXT.search("${{ runner.temp }}/docker"))
        self.assertIsNotNone(JOB_ENV_RUNNER_CONTEXT.search("${{ format('{0}', runner['temp']) }}"))
        self.assertIsNone(JOB_ENV_RUNNER_CONTEXT.search("${{ vars.runner }}"))
        self.assertIsNone(JOB_ENV_RUNNER_CONTEXT.search("${{ inputs.runner }}"))

    def copied_repository(self, root: Path) -> Path:
        workflows = root / ".github/workflows"
        scaffold = root / "src/unaltraweb_mcp/scaffolds/common/.github/workflows"
        shutil.copytree(ROOT / ".github/workflows", workflows)
        shutil.copytree(ROOT / "src/unaltraweb_mcp/scaffolds/common/.github/workflows", scaffold)
        contract_target = root / "src/unaltraweb_mcp/component-contract.json"
        contract_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "src/unaltraweb_mcp/component-contract.json", contract_target)
        return workflows

    def validate_copy(self, root: Path) -> list[str]:
        workflows = self.copied_repository(root)
        with patch("scripts.validate_workflows.ROOT", root):
            return validate_workflows(workflows)

    def stable_mutation_errors(self, replacements: list[tuple[str, str]]) -> list[str]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            stable = workflows / "site-release.yml"
            text = stable.read_text(encoding="utf-8")
            for old, new in replacements:
                self.assertIn(old, text)
                text = text.replace(old, new, 1)
            stable.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                return validate_workflows(workflows)

    def docker_mutation_errors(self, replacements: list[tuple[str, str]]) -> list[str]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            docker = workflows / "docker-image.yml"
            text = docker.read_text(encoding="utf-8")
            for old, new in replacements:
                self.assertIn(old, text)
                text = text.replace(old, new, 1)
            docker.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                return validate_workflows(workflows)

    def package_publish_mutation_errors(self, replacements: list[tuple[str, str]]) -> list[str]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            publisher = workflows / "package-publish.yml"
            text = publisher.read_text(encoding="utf-8")
            for old, new in replacements:
                self.assertIn(old, text)
                text = text.replace(old, new, 1)
            publisher.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                return validate_workflows(workflows)

    def test_scaffold_publication_policy_rejects_mutable_pin_and_missing_pdf_flags(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            caller = root / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl"
            text = caller.read_text(encoding="utf-8")
            text = text.replace("@__SITE_DEPLOY_WORKFLOW_SHA__", "@main")
            text = text.replace("      sync-manual-pdf: true\n", "")
            caller.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("immutable unaltraweb SHA" in error for error in errors))
        self.assertTrue(any("exact reviewed source and PDF input shape" in error for error in errors))

    def test_scaffold_publication_policy_uses_the_validated_repository_contract(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            contract_path = root / "src/unaltraweb_mcp/component-contract.json"
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
            contract["consumer_integration"]["core_sha"] = "main"
            contract["consumer_integration"]["site_deploy_workflow_sha"] = "main"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("immutable unaltraweb SHA" in error for error in errors), errors)

    def test_scaffold_publication_policy_rejects_missing_or_altered_review_inputs(self) -> None:
        mutations = [
            ("      reviewed_sha: ${{ inputs.reviewed_sha }}\n", ""),
            (
                "      reviewed_sha: ${{ inputs.reviewed_sha }}\n",
                "      reviewed_sha: ${{ github.sha }}\n",
            ),
            ('      manual-pdf-image: "__MANUAL_PDF_IMAGE__"\n', ""),
            ("__MANUAL_PDF_IMAGE__", "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:" + "0" * 64),
            ('      vegavisuals-sha: "__VEGAVISUALS_SHA__"\n', ""),
            ("__VEGAVISUALS_SHA__", "0" * 40),
        ]
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                with tempfile.TemporaryDirectory() as raw:
                    root = Path(raw)
                    workflows = self.copied_repository(root)
                    caller = root / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl"
                    text = caller.read_text(encoding="utf-8")
                    self.assertIn(old, text)
                    caller.write_text(text.replace(old, new, 1), encoding="utf-8")
                    with patch("scripts.validate_workflows.ROOT", root):
                        errors = validate_workflows(workflows)

                self.assertTrue(any("exact reviewed source and PDF input shape" in error for error in errors))

    def test_publication_policy_rejects_non_main_latest_and_misplaced_write_permission(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            caller = root / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl"
            caller.write_text(
                caller.read_text(encoding="utf-8").replace("refs/heads/main", "refs/heads/trunk"),
                encoding="utf-8",
            )
            stable = workflows / "site-release.yml"
            stable.write_text(
                stable.read_text(encoding="utf-8").replace("      contents: read\n", "      contents: write\n", 1),
                encoding="utf-8",
            )
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("missing reviewed-main gate refs/heads/main" in error for error in errors))
        self.assertTrue(any("preparation job must have only contents: read" in error for error in errors))

    def test_ci_scope_keeps_pr_main_and_manual_runs_on_the_full_suite(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        self.assertEqual(workflow["on"], {
            "push": {"branches": ["main"]}, "pull_request": None, "workflow_dispatch": None,
        })
        self.assertEqual(ci_scope_errors(workflow), [])
        self.assertEqual(workflow["jobs"]["python"]["strategy"], {
            "fail-fast": False, "matrix": {"python-version": ["3.10", "3.13"]},
        })
        self.assertEqual(workflow["jobs"]["docker"]["needs"], ["python", "distribution", "gem"])


    def test_ci_scope_rejects_removed_filtered_or_expanded_admission(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        self.assertEqual(ci_scope_errors(workflow), [])
        events = workflow["on"]
        mutations = [None, *({key: value for key, value in events.items() if key != removed} for removed in events)]
        mutations += [
            {**events, "push": None},
            {**events, "push": {"branches": ["main", "feature"]}},
            {**events, "push": {"branches": ["main"], "paths-ignore": ["docs/**"]}},
            {**events, "pull_request": {"branches": ["main"]}},
            {**events, "pull_request": {"paths": ["src/**"]}},
            {**events, "workflow_dispatch": {"inputs": {"skip_native": {"type": "boolean"}}}},
            {**events, "pull_request_target": None},
        ]
        for events in mutations:
            with self.subTest(events=events):
                changed = copy.deepcopy(workflow)
                changed["on"] = events
                self.assertTrue(any("scheduling must keep" in error for error in ci_scope_errors(changed)))


    def test_ci_scope_rejects_suite_matrix_dependency_or_authority_reductions(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        self.assertEqual(ci_scope_errors(workflow), [])
        for job in workflow["jobs"]:
            with self.subTest(removed_job=job):
                changed = copy.deepcopy(workflow)
                del changed["jobs"][job]
                self.assertTrue(any("full suite must retain" in error for error in ci_scope_errors(changed)))
        for strategy in (
            {"fail-fast": False, "matrix": {"python-version": ["3.13"]}},
            {"fail-fast": False, "matrix": {"python-version": ["3.10", "3.13"], "exclude": [{"python-version": "3.10"}]}},
            {"fail-fast": True, "matrix": {"python-version": ["3.10", "3.13"]}},
        ):
            with self.subTest(strategy=strategy):
                changed = copy.deepcopy(workflow)
                changed["jobs"]["python"]["strategy"] = strategy
                self.assertTrue(any("Python matrix must retain" in error for error in ci_scope_errors(changed)))
        changed = copy.deepcopy(workflow)
        changed["jobs"]["docker"]["needs"] = ["python"]
        self.assertTrue(any("Docker must depend" in error for error in ci_scope_errors(changed)))
        changed = copy.deepcopy(workflow)
        changed["permissions"] = {"contents": "write"}
        self.assertTrue(any("only contents: read" in error for error in ci_scope_errors(changed)))


    def test_ci_scope_rejects_job_and_step_skips_or_ignored_failures(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        self.assertEqual(ci_scope_errors(workflow), [])
        for job_name, job in workflow["jobs"].items():
            for field, value in (("if", False), ("continue-on-error", True), ("permissions", {"contents": "write"})):
                with self.subTest(job=job_name, field=field):
                    changed = copy.deepcopy(workflow)
                    changed["jobs"][job_name][field] = value
                    self.assertTrue(any("job boundary cannot skip" in error for error in ci_scope_errors(changed)))
            for index, step in enumerate(job["steps"]):
                for field, value in (("if", False), ("continue-on-error", True)):
                    with self.subTest(job=job_name, step=step["name"], field=field):
                        changed = copy.deepcopy(workflow)
                        changed["jobs"][job_name]["steps"][index][field] = value
                        self.assertTrue(any("step conditions and failure handling" in error for error in ci_scope_errors(changed)))
            # Each removal case targets an actual required verification.
            required = {"Compile Python", "Run unit tests", "Test all Ruby files", "Test all manual PDF integrations"}
            for index, step in enumerate(job["steps"]):
                if step["name"] in required:
                    with self.subTest(removed_check=step["name"]):
                        changed = copy.deepcopy(workflow)
                        del changed["jobs"][job_name]["steps"][index]
                        self.assertTrue(any("required suite step" in error for error in ci_scope_errors(changed)))


    def test_metrics_triage_upload_keeps_failure_reports_and_seven_days(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/metrics-update.yml")
        self.assertEqual(triage_report_errors(workflow, "metrics-update.yml"), [])
        steps = workflow["jobs"]["metrics"]["steps"]
        index = next(i for i, step in enumerate(steps) if step["name"] == "Upload diagnostics")
        report = steps[index]
        self.assertEqual(report["with"]["retention-days"], 7)
        self.assertEqual(report["if"], "${{ always() }}")
        self.assertEqual(report["with"]["path"], "_data/metrics.yml\ntmp/metrics-report.json\ntmp/metrics-unmatched.tsv\n")
        for field, value in (("retention-days", None), ("retention-days", 14), ("path", "tmp/summary.json"), ("if-no-files-found", "error")):
            with self.subTest(field=field, value=value):
                changed = copy.deepcopy(workflow)
                changed["jobs"]["metrics"]["steps"][index]["with"][field] = value
                self.assertTrue(triage_report_errors(changed, "metrics-update.yml"))
        for field, value in (("if", "success()"), (("uses"), "actions/upload-artifact@v4"), ("continue-on-error", True)):
            with self.subTest(field=field):
                changed = copy.deepcopy(workflow)
                changed["jobs"]["metrics"]["steps"][index][field] = value
                self.assertTrue(triage_report_errors(changed, "metrics-update.yml"))
        for reports in ([], [report, report]):
            changed = copy.deepcopy(workflow)
            changed["jobs"]["metrics"]["steps"][index:index + 1] = reports
            self.assertTrue(triage_report_errors(changed, "metrics-update.yml"))


    def test_scheduling_and_both_triage_policies_are_wired_into_validation(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            ci = workflows / "ci.yml"
            text = ci.read_text(encoding="utf-8")
            self.assertIn("  workflow_dispatch:\n", text)
            ci.write_text(text.replace("  workflow_dispatch:\n", "", 1), encoding="utf-8")
            for path in (workflows / "metrics-update.yml", root / "src/unaltraweb_mcp/scaffolds/common/.github/workflows/source-checks.yml.tmpl"):
                text = path.read_text(encoding="utf-8")
                self.assertIn("          retention-days: 7\n", text)
                path.write_text(text.replace("          retention-days: 7\n", "          retention-days: 14\n", 1), encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)
        self.assertTrue(any("ci.yml: scheduling must keep" in error for error in errors), errors)
        for name in ("metrics-update.yml", "source-checks.yml.tmpl"):
            self.assertTrue(any(name + ": triage upload must retain" in error for error in errors), errors)


    def test_ci_policy_requires_all_ruby_and_manual_pdf_integration_suites(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            ci = workflows / "ci.yml"
            text = ci.read_text(encoding="utf-8")
            text = text.replace("test/**/*_test.rb", "test/plugins/**/*_test.rb")
            text = text.replace("test_*_integration.py", "test_bibliography_filter_integration.py")
            ci.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("every Ruby test from a read-only source mount" in error for error in errors))
        self.assertTrue(any("every test_*_integration.py suite" in error for error in errors))

    def test_ci_policy_fetches_history_for_reviewed_core_validation(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            ci = workflows / "ci.yml"
            text = ci.read_text(encoding="utf-8")
            self.assertGreaterEqual(text.count("          fetch-depth: 0\n"), 2)
            ci.write_text(text.replace("          fetch-depth: 0\n", "", 1), encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("checkout must fetch history for reviewed core SHA validation" in error for error in errors), errors)

    def test_ci_policy_pairs_mcp_smoke_images_from_the_same_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            ci = workflows / "ci.yml"
            text = ci.read_text(encoding="utf-8")
            self.assertIn("MCP_SMOKE_MANUAL_PDF_IMAGE: unaltraweb-manual-pdf:ci", text)
            ci.write_text(
                text.replace(
                    "MCP_SMOKE_MANUAL_PDF_IMAGE: unaltraweb-manual-pdf:ci",
                    "MCP_SMOKE_MANUAL_PDF_IMAGE: ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf:0.3.0",
                    1,
                ),
                encoding="utf-8",
            )
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("images built from the same checkout" in error for error in errors), errors)

    def test_package_publish_policy_rejects_oidc_in_the_verification_job(self) -> None:
        errors = self.package_publish_mutation_errors(
            [("      contents: read\n    steps:\n", "      contents: read\n      id-token: write\n    steps:\n")]
        )

        self.assertTrue(any("verification job must have only actions/content read access" in error for error in errors), errors)
        self.assertTrue(any("verification job contains publication authority id-token" in error for error in errors), errors)

    def test_package_publish_policy_rejects_extra_privileged_steps_or_permissions(self) -> None:
        errors = self.package_publish_mutation_errors(
            [
                (
                    "    permissions:\n      actions: read\n      id-token: write\n    steps:\n      - name: Download verified wheel\n",
                    "    permissions:\n      actions: read\n      contents: write\n      id-token: write\n    steps:\n"
                    "      - name: Checkout mutable source\n"
                    "        uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262\n"
                    "        with:\n"
                    "          persist-credentials: false\n"
                    "      - name: Download verified wheel\n",
                )
            ]
        )

        self.assertTrue(any("publish-pypi: privileged registry job differs from exact policy" in error for error in errors), errors)

    def test_package_publish_policy_requires_exact_run_and_staging_gates(self) -> None:
        errors = self.package_publish_mutation_errors(
            [
                ("/actions/runs/${PACKAGE_RUN_ID}/artifacts?per_page=100", "/actions/artifacts"),
                ("  --candidate-dir incoming \\\n", "  --candidate-dir unverified \\\n"),
            ]
        )

        self.assertTrue(any("missing unprivileged package verification gate" in error for error in errors), errors)
        self.assertTrue(any("candidate staging command differs from policy" in error for error in errors), errors)

    def test_package_publish_policy_rejects_verification_bypasses_and_release_execution(self) -> None:
        mutations = [
            (
                "      - name: Validate exact release checkout\n        env:\n",
                "      - name: Validate exact release checkout\n        continue-on-error: true\n        env:\n",
            ),
            (
                "            --github-output \"$GITHUB_OUTPUT\"\n",
                "            --github-output \"$GITHUB_OUTPUT\"\n"
                "          bash release-source/evil.sh\n",
            ),
        ]
        for old, new in mutations:
            with self.subTest(old=old):
                errors = self.package_publish_mutation_errors([(old, new)])
                self.assertTrue(any("verification job differs from the exact reviewed structure" in error for error in errors), errors)

    def test_package_publish_policy_requires_reviewed_registry_image_digest(self) -> None:
        errors = self.package_publish_mutation_errors(
            [
                (
                    "docker://ghcr.io/pypa/gh-action-pypi-publish@sha256:a68d05519f6d7e47372aeaddab80b851b69afa89be179ec41775c72c4e3ab2d5",
                    "docker://ghcr.io/pypa/gh-action-pypi-publish:v1.14.2",
                )
            ]
        )

        self.assertTrue(any("container action must use an immutable digest" in error for error in errors), errors)
        self.assertTrue(any("publish-pypi: privileged registry job differs from exact policy" in error for error in errors), errors)

    def test_core_docker_policy_rejects_rebuild_after_exact_image_tests(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Record tested candidate digests\n",
                    "      - name: Rebuild after exact tests\n"
                    "        if: github.ref_type == 'branch'\n"
                    "        run: docker build -t forbidden-rebuild .\n\n"
                    "      - name: Record tested candidate digests\n",
                )
            ]
        )

        self.assertTrue(any("test-candidates: tested candidates must be promoted without rebuild" in error for error in errors))

    def test_core_docker_policy_rejects_candidate_execution_with_package_write(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Record built candidate digests\n",
                    "      - name: Execute candidate with publication credentials\n"
                    "        run: docker run --rm ghcr.io/dosquartsdedocs/unaltraweb@sha256:deadbeef true\n\n"
                    "      - name: Record built candidate digests\n",
                )
            ]
        )

        self.assertTrue(any("package-write jobs must never execute candidate images" in error for error in errors))

    def test_core_docker_policy_requires_signed_attestation_after_every_build(self) -> None:
        errors = self.docker_mutation_errors(
            [("      - name: Attest runtime candidate build provenance\n", "      - name: Skip runtime attestation\n")]
        )

        self.assertTrue(any("immediately followed by exact signed provenance" in error for error in errors))

    def test_core_docker_policy_requires_exact_attestation_action_pin(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "actions/attest-build-provenance@4d101475d8b20a2381f78447822ac1eab6504dd8",
                    "actions/attest-build-provenance@v4.2.2",
                )
            ]
        )

        self.assertTrue(any("actions/attest-build-provenance must use reviewed SHA" in error for error in errors))
        self.assertTrue(any("action must use a full commit SHA" in error for error in errors))

    def test_core_docker_policy_rejects_write_authority_in_test_job(self) -> None:
        errors = self.docker_mutation_errors([("      packages: read\n", "      packages: write\n")])

        self.assertTrue(any("test-candidates: job boundary, dependency, or permissions" in error for error in errors))

    def test_core_docker_policy_rejects_an_unscoped_test_registry_secret(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Log in to GHCR for read-only verification\n"
                    "        uses: docker/login-action@c94ce9fb468520275223c153574b00df6fe4bcc9 # v3\n"
                    "        with:\n"
                    "          registry: ghcr.io\n"
                    "          username: ${{ github.actor }}\n"
                    "          password: ${{ secrets.GITHUB_TOKEN }}\n",
                    "      - name: Log in to GHCR for read-only verification\n"
                    "        uses: docker/login-action@c94ce9fb468520275223c153574b00df6fe4bcc9 # v3\n"
                    "        with:\n"
                    "          registry: ghcr.io\n"
                    "          username: ${{ github.actor }}\n"
                    "          password: ${{ secrets.GHCR_WRITE_TOKEN }}\n",
                )
            ]
        )

        self.assertTrue(any("GHCR login must use only the read-scoped repository token" in error for error in errors))

    def test_core_docker_policy_requires_logout_before_candidate_execution(self) -> None:
        errors = self.docker_mutation_errors([("          docker logout ghcr.io\n", "          true\n")])

        self.assertTrue(any("GHCR credentials must be destroyed before candidate execution" in error for error in errors))

    def test_core_docker_policy_rejects_runner_context_in_job_environment(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "  test-candidates:\n"
                    "    if: github.ref_type == 'branch'\n"
                    "    needs: build-candidates\n"
                    "    runs-on: ubuntu-latest\n"
                    "    timeout-minutes: 120\n",
                    "  test-candidates:\n"
                    "    if: github.ref_type == 'branch'\n"
                    "    needs: build-candidates\n"
                    "    runs-on: ubuntu-latest\n"
                    "    timeout-minutes: 120\n"
                    "    env:\n"
                    "      DOCKER_CONFIG: ${{ runner.temp }}/unaltraweb-test-docker\n",
                )
            ]
        )

        self.assertTrue(any("job-level env cannot use the runner context" in error for error in errors))

    def test_core_docker_policy_rejects_github_token_in_candidate_execution(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Test all Ruby files in exact runtime\n        env:\n",
                    "      - name: Test all Ruby files in exact runtime\n"
                    "        env:\n"
                    "          GH_TOKEN: ${{ github.token }}\n",
                )
            ]
        )

        self.assertTrue(any("candidate execution must not receive GitHub credentials" in error for error in errors))

    def test_core_docker_policy_rejects_broad_build_push_tags(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "          tags: ghcr.io/dosquartsdedocs/unaltraweb:sha-${{ github.sha }}\n",
                    "          tags: |\n"
                    "            ghcr.io/dosquartsdedocs/unaltraweb:sha-${{ github.sha }}\n"
                    "            ghcr.io/dosquartsdedocs/unaltraweb:main\n",
                )
            ]
        )

        self.assertTrue(any("build-push tags must not contain broad aliases" in error for error in errors))

    def test_core_docker_policy_rejects_broad_aliases_before_exact_tests(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Test all Ruby files in exact runtime\n",
                    "      - name: Promote aliases before tests\n"
                    "        run: docker buildx imagetools create --tag \"ghcr.io/dosquartsdedocs/unaltraweb:main\" --tag \"ghcr.io/dosquartsdedocs/unaltraweb:latest\" \"ghcr.io/dosquartsdedocs/unaltraweb@${{ needs.build-candidates.outputs.runtime_digest }}\"\n\n"
                    "      - name: Test all Ruby files in exact runtime\n",
                )
            ]
        )

        self.assertTrue(any("main/latest aliases may be assigned only after test-candidates" in error for error in errors))

    def test_core_docker_policy_rejects_non_blocking_exact_tests(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "      - name: Smoke test exact MCP\n        env:\n",
                    "      - name: Smoke test exact MCP\n"
                    "        continue-on-error: true\n"
                    "        env:\n",
                )
            ]
        )

        self.assertTrue(any("Smoke test exact MCP" in error for error in errors))

    def test_core_docker_policy_pairs_exact_mcp_and_manual_pdf_candidates(self) -> None:
        errors = self.docker_mutation_errors(
            [
                (
                    "          MCP_SMOKE_MANUAL_PDF_IMAGE: ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@${{ needs.build-candidates.outputs.manual_pdf_digest }}\n",
                    "",
                )
            ]
        )

        self.assertTrue(any("Smoke test exact MCP" in error for error in errors), errors)

    def test_core_docker_policy_requires_sha_no_clobber_and_revision_checks(self) -> None:
        errors = self.docker_mutation_errors(
            [
                ("      - name: Require unused candidate SHA tags\n", "      - name: Candidate SHA tags\n"),
                ('if [ "$revision" != "$GITHUB_SHA" ]', 'if [ "$revision" != "$IMAGE_SHA" ]'),
            ]
        )

        self.assertTrue(any("fail closed before overwriting any SHA candidate" in error for error in errors))
        self.assertTrue(any("exact digests require signed provenance and revision checks" in error for error in errors))

    def test_core_docker_stable_promotion_requires_signed_source_binding(self) -> None:
        errors = self.docker_mutation_errors(
            [('--source-digest "$SOURCE_COMMIT"', '--source-digest "$GITHUB_SHA"')]
        )

        self.assertTrue(any("tag promotion must verify signed provenance bound to receipt source_commit" in error for error in errors))

    def test_core_docker_stable_promotion_uses_only_receipt_digests(self) -> None:
        errors = self.docker_mutation_errors(
            [('source = candidate["reference"] if candidate else ""', 'source = component["reference"]')]
        )

        self.assertTrue(any("may promote only immutable digests recorded in the candidate receipt" in error for error in errors))

    def test_stable_policy_requires_local_candidate_evidence_and_reviewed_core_path(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            stable = workflows / "site-release.yml"
            text = stable.read_text(encoding="utf-8")
            text = text.replace(
                "      candidate_manifest_sha256:\n        description: SHA-256 of the locally validated release-manifest.json candidate.\n        required: true",
                "      candidate_manifest_sha256:\n        description: SHA-256 of the locally validated release-manifest.json candidate.\n        required: false",
            )
            text = text.replace("            -e LOCAL_CORE=/reviewed-core\n", "")
            stable.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("candidate_manifest_sha256 must be required" in error for error in errors))
        self.assertTrue(any("missing stable release evidence LOCAL_CORE" in error for error in errors))

    def test_latest_policy_requires_digest_pinned_pdf_worker(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            deploy = workflows / "site-deploy.yml"
            text = deploy.read_text(encoding="utf-8")
            text = text.replace(
                "      manual-pdf-image:\n        description: Digest-pinned unaltraweb manual PDF worker image.\n        required: true",
                "      manual-pdf-image:\n        description: Digest-pinned unaltraweb manual PDF worker image.\n        required: false",
            )
            text = text.replace("unaltraweb-manual-pdf@sha256:", "unaltraweb-manual-pdf:")
            deploy.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("manual-pdf-image must be required" in error for error in errors))
        self.assertTrue(any("missing latest publication gate unaltraweb-manual-pdf@sha256:" in error for error in errors))

    def test_latest_policy_requires_the_vega_input_interface_used_by_the_caller(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            deploy = workflows / "site-deploy.yml"
            text = deploy.read_text(encoding="utf-8")
            declaration = (
                "      vegavisuals-sha:\n"
                "        description: Full reviewed vegavisuals commit SHA; required when the site has .vegavisuals.yml.\n"
                "        required: false\n"
                "        type: string\n"
                "        default: \"\"\n"
            )
            self.assertIn(declaration, text)
            deploy.write_text(text.replace(declaration, "", 1), encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("vegavisuals-sha input differs from the reviewed caller interface" in error for error in errors), errors)

    def test_latest_policy_binds_pdf_worker_to_the_defining_providers_record(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            deploy = workflows / "site-deploy.yml"
            text = deploy.read_text(encoding="utf-8")
            text = text.replace("WORKFLOW_SHA: ${{ job.workflow_sha }}", "WORKFLOW_SHA: ${{ github.workflow_sha }}", 1)
            text = text.replace("org.opencontainers.image.revision", "org.opencontainers.image.version", 1)
            text = text.replace('[[ "$image_revision" != "$expected_pdf_revision" ]]', '[[ "$image_revision" != "$CURRENT_SHA" ]]', 1)
            deploy.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("defining job workflow identity" in error for error in errors))
        self.assertTrue(any("provenance check missing org.opencontainers.image.revision" in error for error in errors))
        self.assertTrue(any("revision label must be compared with its recorded producer SHA" in error for error in errors))
        self.assertTrue(any("must not come from the caller" in error for error in errors))

    def test_latest_policy_rejects_disabled_or_unreviewed_pdf_gate(self) -> None:
        for old, new in (
            ("      - name: Verify manual PDF image provenance\n", "      - name: Verify manual PDF image provenance\n        if: false\n"),
            ("      - name: Verify manual PDF image provenance\n", "      - name: Verify manual PDF image provenance\n        continue-on-error: true\n"),
            ('print(selected[sys.argv[1]])', 'print("0" * 40)'),
        ):
            with self.subTest(new=new), tempfile.TemporaryDirectory() as raw:
                root = Path(raw)
                workflows = self.copied_repository(root)
                path = workflows / "site-deploy.yml"
                original = path.read_text(encoding="utf-8")
                self.assertIn(old, original)
                path.write_text(original.replace(old, new, 1), encoding="utf-8")
                with patch("scripts.validate_workflows.ROOT", root):
                    errors = validate_workflows(workflows)
                self.assertTrue(any("PDF digest/producer gate differs" in error for error in errors), errors)

    def test_latest_policy_requires_the_bom_worker_to_have_a_reviewed_record(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            path = root / "src/unaltraweb_mcp/component-contract.json"
            contract = json.loads(path.read_text())
            contract["consumer_integration"]["manual_pdf_image"] = "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:" + "1" * 64
            path.write_text(json.dumps(contract))
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)
        self.assertTrue(any("selected PDF worker has no reviewed digest/producer record" in error for error in errors), errors)

    def test_ci_cannot_disable_the_actual_published_worker_regression(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            path = workflows / "ci.yml"
            path.write_text(path.read_text().replace('UNALTRAWEB_DEPLOY_PROVENANCE_DOCKER: "1"', 'UNALTRAWEB_DEPLOY_PROVENANCE_DOCKER: "0"'))
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)
        self.assertTrue(any("unconditionally with real Docker" in error for error in errors), errors)

    def test_project_compute_uses_provider_identity_and_channel_specific_gates(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            project_compute = workflows / "project-compute-image.yml"
            text = project_compute.read_text(encoding="utf-8")
            text = text.replace("repository: ${{ job.workflow_repository }}", "repository: dosquartsdedocs/unaltraweb", 1)
            text = text.replace("ref: ${{ job.workflow_sha }}", "ref: ${{ github.workflow_sha }}", 1)
            text = text.replace(
                "      - name: Validate candidate core distribution\n        if: github.ref_type == 'branch'",
                "      - name: Validate candidate core distribution\n        if: github.ref_type == 'tag'",
                1,
            )
            project_compute.write_text(text, encoding="utf-8")
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)

        self.assertTrue(any("provider checkout must use the defining reusable workflow" in error for error in errors))
        self.assertTrue(any("default-branch candidates must use only distribution-check" in error for error in errors))

    def test_stable_policy_rejects_disabled_or_caller_selected_privileged_verifier(self) -> None:
        errors = self.stable_mutation_errors(
            [
                (
                    "          repository: ${{ job.workflow_repository }}\n          ref: ${{ job.workflow_sha }}",
                    "          repository: dosquartsdedocs/unaltraweb\n          ref: ${{ inputs.core_sha }}",
                ),
                (
                    "        run: exec bash .unaltraweb-release-core/scripts/manual/publish_release.sh",
                    "        run: ':'",
                ),
            ]
        )

        self.assertTrue(any("exact reviewed structure" in error for error in errors))

    def test_stable_policy_requires_defining_workflow_ref_identity(self) -> None:
        errors = self.stable_mutation_errors(
            [("WORKFLOW_REF: ${{ job.workflow_ref }}", "WORKFLOW_REF: ${{ github.workflow_ref }}")]
        )

        self.assertTrue(any("bind core authority" in error for error in errors))

    def test_early_preparation_cannot_run_after_freshness_or_use_caller_tooling(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            workflows = self.copied_repository(root)
            path = workflows / "site-deploy.yml"
            text = path.read_text()
            text = text.replace("      - name: Prepare pinned manual inputs before checks\n", "      - name: Preparation removed from early gate\n", 1)
            text = text.replace("repository: ${{ job.workflow_repository }}", "repository: ${{ github.repository }}", 1)
            path.write_text(text)
            with patch("scripts.validate_workflows.ROOT", root):
                errors = validate_workflows(workflows)
        self.assertTrue(any("precede all freshness" in error for error in errors), errors)
        self.assertTrue(any("defining immutable provider" in error for error in errors), errors)
        errors = self.stable_mutation_errors([(' --sha256 "$PREPARE_INPUTS_SHA256" --fetch', ' --sha256 "$UNREVIEWED" --fetch')])
        self.assertTrue(any("hash-bound" in error for error in errors), errors)

    def test_candidate_storage_policy_rejects_overwrite_fallback_and_unbound_readback(self) -> None:
        for old, new in [
            ("          overwrite: false", "          overwrite: true"),
            ("          retention-days: ${{ steps.storage.outputs.retention_days }}", "          retention-days: 90"),
            ("artifact-ids: ${{ steps.candidate_upload.outputs.artifact-id }}", "name: latest-candidate"),
            ("          merge-multiple: true", "          merge-multiple: false"),
            ("        run: PYTHONPATH=\"$UNALTRAWEB_CORE_DIR/src\" python -m unaltraweb_mcp.candidate_storage verify", "        run: ':' # bypass verify"),
        ]:
            with self.subTest(new=new):
                errors = self.stable_mutation_errors([(old, new)])
                self.assertTrue(any("candidate transfer differs" in error for error in errors), errors)

    def test_stable_policy_rejects_conditional_or_extended_publication_job(self) -> None:
        errors = self.stable_mutation_errors(
            [
                (
                    "      - name: Publish verified stable release\n",
                    "      - name: Publish verified stable release\n        continue-on-error: true\n",
                )
            ]
        )
        self.assertTrue(any("exact reviewed structure" in error for error in errors))

        errors = self.stable_mutation_errors(
            [
                (
                    "jobs:\n  prepare:",
                    "defaults:\n  run:\n    shell: bash {0}\n\njobs:\n  prepare:",
                )
            ]
        )
        self.assertTrue(any("authority outside the reviewed structure" in error for error in errors))

    def test_stable_policy_rejects_masked_verification_and_early_write_authority(self) -> None:
        command = "        run: exec bash .unaltraweb-release-core/scripts/manual/publish_release.sh"
        mutations = [
            [
                (
                    command,
                    "        run: |\n"
                    "          exec bash .unaltraweb-release-core/scripts/manual/publish_release.sh || :",
                )
            ],
            [
                (
                    command,
                    "        run: |\n"
                    "          printf '%s' '{\"draft\":false}' | gh api --method PATCH repos/example/releases/1 --input -\n"
                    "          exec bash .unaltraweb-release-core/scripts/manual/publish_release.sh",
                )
            ],
            [("GH_TOKEN: ${{ github.token }}", "GH_TOKEN: ${{ github['token'] }}")],
        ]
        for replacements in mutations:
            with self.subTest(replacements=replacements):
                errors = self.stable_mutation_errors(replacements)
                self.assertTrue(any("exact reviewed structure" in error for error in errors))

    def test_stable_policy_rejects_additional_write_job(self) -> None:
        errors = self.stable_mutation_errors(
            [
                (
                    "  publish:\n",
                    "  unauthorized:\n"
                    "    runs-on: ubuntu-latest\n"
                    "    permissions:\n"
                    "      contents: write\n"
                    "    steps:\n"
                    "      - run: gh api --method PATCH repos/example/releases/1\n\n"
                    "  publish:\n",
                )
            ]
        )
        self.assertTrue(any("only prepare and publish jobs" in error for error in errors))

    def test_core_docker_shell_steps_have_valid_bash_syntax(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/docker-image.yml")
        for job_name, job in workflow["jobs"].items():
            for step in job.get("steps", []):
                script = step.get("run") if isinstance(step, dict) else None
                if not isinstance(script, str):
                    continue
                completed = subprocess.run(
                    ["bash", "-n"],
                    input=script,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    f"{job_name}/{step.get('name')}: {completed.stderr}",
                )

    def test_stable_shell_steps_have_valid_bash_syntax(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/site-release.yml")
        for job_name, job in workflow["jobs"].items():
            for step in job.get("steps", []):
                script = step.get("run") if isinstance(step, dict) else None
                if not isinstance(script, str):
                    continue
                completed = subprocess.run(
                    ["bash", "-n"],
                    input=script,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    f"{job_name}/{step.get('name')}: {completed.stderr}",
                )
        publisher = subprocess.run(
            ["bash", "-n", str(ROOT / "scripts/manual/publish_release.sh")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(publisher.returncode, 0, publisher.stderr)

    def test_package_publish_shell_steps_have_valid_bash_syntax(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/package-publish.yml")
        for job_name, job in workflow["jobs"].items():
            for step in job.get("steps", []):
                script = step.get("run") if isinstance(step, dict) else None
                if not isinstance(script, str):
                    continue
                completed = subprocess.run(
                    ["bash", "-n"],
                    input=script,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    f"{job_name}/{step.get('name')}: {completed.stderr}",
                )


class SiteCheckBuildTests(unittest.TestCase):
    def workflow(self) -> dict:
        return load_workflow(ROOT / ".github/workflows/site-check-build.yml")

    def program(self, name: str) -> dict:
        step = next(step for step in self.workflow()["jobs"]["check-build"]["steps"] if step["name"] == name)
        lines = step["run"].splitlines()
        self.assertEqual(lines[0], "python3 -I -B - <<'PY'")
        self.assertEqual(lines[-1], "PY")
        namespace = {"__name__": "host_control_test"}
        # Definitions only: __main__ never runs; no container or site application.
        exec(compile("\n".join(lines[1:-1]), name, "exec"), namespace)
        return namespace

    def staged_git_source(self, stage: Path, mode: str = "100644", *, corrupt: bool = False) -> tuple:
        namespace = self.program("Check and build prepared source without publication")
        data = b"#!/bin/sh\nexit 0\n"
        oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        namespace["command"] = Mock(side_effect=[
            b"a" * 40, b"b" * 40,
            f"{mode} blob {oid} {len(data)}\ttools/check.sh\0".encode(),
            b"!" * len(data) if corrupt else data,
        ])
        # Actual YAML function and Git-format records, but no real Git repository/process.
        with patch.object(namespace["subprocess"], "run",
                          side_effect=AssertionError("Git/Docker/apps must stay mocked in this host fixture")):
            tree, inventory = namespace["stage_source"](Path("/selected-checkout"), stage, "a" * 40)
        self.assertEqual(namespace["command"].call_count, 4)
        return namespace, tree, inventory, data

    def request(self, profile: str = "unaltreselfie") -> dict:
        env = dict(self.workflow()["jobs"]["check-build"]["env"])
        env.update(SOURCE_SHA="a" * 40, CALLER_SHA="a" * 40, CALLER_EVENT="workflow_dispatch",
                   CALLER_REF="refs/heads/content/146-batch", SITE_PROFILE=profile,
                   PROVIDER_REPOSITORY="dosquartsdedocs/unaltraweb", PROVIDER_SHA="b" * 40,
                   PROVIDER_PATH=".github/workflows/site-check-build.yml",
                   PROVIDER_REF="dosquartsdedocs/unaltraweb/.github/workflows/site-check-build.yml@" + "b" * 40)
        return env

    def native_api(self, project: Path, profile: str) -> tuple[Mock, Mock]:
        (project / "Makefile").write_bytes(b"package-owned Makefile\n")
        (project / ".unaltraweb").mkdir()
        (project / ".unaltraweb/input-preparation.json").write_text('{"schema_version":1,"inputs":[]}\n')
        api = Mock()
        api.site_config.return_value = {"unaltraweb": {"site_profile": profile}}
        api.site_profile.return_value = profile
        api._managed_scaffold_payloads.return_value = {Path("Makefile"): b"package-owned Makefile\n"}
        for name in ("site_check", "build_site", "html_audit"):
            getattr(api, name).return_value = {"ok": True}
        return api, Mock()

    def container_program(self) -> dict:
        outer = self.program("Check and build prepared source without publication")
        namespace = {"__name__": "host_control_test"}
        exec(compile(outer["CONTAINER_PROGRAM"], "native-site-control", "exec"), namespace)
        return namespace

    def test_check_build_workflow_exists_without_a_publisher(self) -> None:
        path = ROOT / ".github/workflows/site-check-build.yml"
        self.assertTrue(path.is_file(), "The reusable check/build-only boundary is missing")
        workflow = load_workflow(path)
        self.assertEqual(set(workflow["on"]), {"workflow_call"})
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(set(workflow["jobs"]), {"check-build"})

    def test_review01_provider_context_uses_available_scope_in_actual_yaml(self) -> None:
        job = self.workflow()["jobs"]["check-build"]
        expected = {
            "PROVIDER_REPOSITORY": "${{ job.workflow_repository }}",
            "PROVIDER_SHA": "${{ job.workflow_sha }}",
            "PROVIDER_REF": "${{ job.workflow_ref }}",
            "PROVIDER_PATH": "${{ job.workflow_file_path }}",
        }
        self.assertTrue(set(expected).isdisjoint(job["env"]), "job context is unavailable at job.env")
        steps = {step["id"]: step for step in job["steps"]}
        self.assertEqual(steps["request"].get("env"), expected)
        self.assertEqual(steps["execute"].get("env"), {"PROVIDER_SHA": expected["PROVIDER_SHA"]})

    def test_review01_context_scope_policy_does_not_depend_on_closed_job_hash(self) -> None:
        for context, expression in [
            ("job", "${{ job.workflow_sha }}"),
            ("job", "${{ format('{0}', job['workflow_sha']) }}"),
            ("job", "${{ toJSON(job) }}"),
            ("runner", "${{ runner.temp }}"),
            ("steps", "${{ steps.request.outcome }}"),
            ("env", "${{ env.SOURCE_SHA }}"),
            ("jobs", "${{ jobs.check.outputs.state }}"),
        ]:
            with self.subTest(context=context, expression=expression):
                workflow = self.workflow()
                job = workflow["jobs"]["check-build"]
                job["env"]["INVALID_CONTEXT"] = expression
                digest = hashlib.sha256(json.dumps(job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                with patch("scripts.validate_workflows.CHECK_BUILD_JOB_POLICY_SHA256", digest):
                    errors = site_check_build_errors(workflow)
                self.assertTrue(any(f"job-level env cannot use the {context} context" in error for error in errors),
                                errors)

    def test_review01_job_env_scope_keeps_literals_and_available_context_roots(self) -> None:
        for expression in ["literal job.workflow_sha", "${{ vars.job }}", "${{ inputs.runner }}",
                           "${{ format('job.workflow_sha and runner.temp', inputs.source_sha) }}"]:
            with self.subTest(expression=expression):
                workflow = self.workflow()
                job = workflow["jobs"]["check-build"]
                job["env"]["AVAILABLE_CONTEXT"] = expression
                digest = hashlib.sha256(json.dumps(job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                with patch("scripts.validate_workflows.CHECK_BUILD_JOB_POLICY_SHA256", digest):
                    self.assertEqual(site_check_build_errors(workflow), [])

    def test_review01_provider_step_wiring_is_not_replaced_by_resealing(self) -> None:
        for step_id in ("request", "execute"):
            with self.subTest(step=step_id):
                workflow = self.workflow()
                job = workflow["jobs"]["check-build"]
                step = next(step for step in job["steps"] if step["id"] == step_id)
                step.setdefault("env", {})["PROVIDER_SHA"] = "${{ inputs.source_sha }}"
                digest = hashlib.sha256(json.dumps(job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                with patch("scripts.validate_workflows.CHECK_BUILD_JOB_POLICY_SHA256", digest):
                    errors = site_check_build_errors(workflow)
                self.assertTrue(any("official provider step environment" in error for error in errors), errors)

    def test_review01_stage_source_preserves_git_modes_and_executable_permission(self) -> None:
        for mode, expected in [("100644", 0o644), ("100755", 0o755)]:
            for mask in (0o002, 0o077):
                with self.subTest(mode=mode, umask=mask), tempfile.TemporaryDirectory() as raw:
                    stage = Path(raw)
                    old_mask = os.umask(mask)
                    try:
                        _, tree, inventory, data = self.staged_git_source(stage, mode)
                    finally:
                        os.umask(old_mask)
                    target = stage / "tools/check.sh"
                    self.assertEqual(tree, "b" * 40)
                    self.assertEqual(target.read_bytes(), data)
                    self.assertEqual(stat.S_IMODE(target.stat().st_mode), expected)
                    self.assertEqual(os.access(target, os.X_OK), expected == 0o755)
                    self.assertEqual(inventory, {"tools/check.sh": {
                        "sha256": hashlib.sha256(data).hexdigest(), "mode": format(expected, "04o"),
                    }})

    def test_review01_post_build_mode_only_source_change_is_rejected(self) -> None:
        for changed_mode in (0o755, 0o600, 0o4644):
            with self.subTest(mode=changed_mode), tempfile.TemporaryDirectory() as raw:
                stage = Path(raw)
                namespace, _, inventory, data = self.staged_git_source(stage)
                target = stage / "tools/check.sh"
                target.chmod(0o644)
                (stage / "_site").mkdir()
                (stage / "_site/index.html").write_text("<html>host fixture</html>")
                fingerprint = namespace["site_fingerprint"]
                self.assertEqual(len(fingerprint(stage, inventory)), 64)
                target.chmod(changed_mode)
                self.assertEqual(target.read_bytes(), data)
                with self.assertRaisesRegex(ValueError, "authoritative source"):
                    fingerprint(stage, inventory)

    def test_review01_generated_site_fingerprint_inventories_observed_modes(self) -> None:
        fingerprint = self.program("Check and build prepared source without publication")["site_fingerprint"]
        with tempfile.TemporaryDirectory() as raw:
            stage = Path(raw)
            (stage / "_site").mkdir()
            target = stage / "_site/index.html"
            target.write_bytes(b"<html>host fixture</html>")
            target.chmod(0o644)
            before = fingerprint(stage, {})
            target.chmod(0o755)
            self.assertNotEqual(fingerprint(stage, {}), before)

    def test_review01_git_blob_identity_guard_still_rejects_same_length_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as raw, self.assertRaisesRegex(ValueError, "Source blob identity differs"):
            self.staged_git_source(Path(raw), corrupt=True)

    def test_manual_exact_source_and_provider_for_each_profile(self) -> None:
        validate = self.program("Validate explicit manual caller")["validate_request"]
        for profile in ("unaltreselfie", "unaltreprojecte", "unaltredocs", "unaltremanual"):
            with self.subTest(profile=profile):
                validate(self.request(profile))
        for key, value in [
            ("CALLER_EVENT", "push"), ("CALLER_EVENT", "pull_request"), ("CALLER_EVENT", "schedule"),
            ("CALLER_REF", "refs/tags/v0.9.0"), ("SOURCE_SHA", "main"), ("SOURCE_SHA", "0" * 40),
            ("SOURCE_SHA", "A" * 40), ("CALLER_SHA", "c" * 40), ("SITE_PROFILE", "all"),
            ("SITE_PROFILE", "unaltremanual; touch injected"), ("PROVIDER_REPOSITORY", "other/provider"),
            ("PROVIDER_SHA", "main"), ("PROVIDER_SHA", "0" * 40),
            ("PROVIDER_REF", "dosquartsdedocs/unaltraweb/.github/workflows/site-check-build.yml@main"),
            ("PROVIDER_PATH", ".github/workflows/site-deploy.yml"),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate({**self.request(), key: value})

    def test_original_operations_are_called_for_four_profiles_without_render_or_updates(self) -> None:
        check_build = self.container_program()["check_build"]
        for profile in ("unaltreselfie", "unaltreprojecte", "unaltredocs", "unaltremanual"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as raw:
                project = Path(raw)
                api, prepare = self.native_api(project, profile)
                result = check_build(project, profile, api, prepare)
                self.assertEqual(result["state"], "checked")
                self.assertEqual(set(result["operations"].values()), {"checked"})
                prepare.assert_called_once_with(
                    project, ".unaltraweb/input-preparation.json",
                    hashlib.sha256((project / ".unaltraweb/input-preparation.json").read_bytes()).hexdigest(),
                    check_only=True,
                )
                api.site_check.assert_called_once_with(project, Path("/opt/unaltraweb"))
                api.build_site.assert_called_once_with(project, Path("/opt/unaltraweb"),
                                                      site_profile=profile, release_selector="latest")
                api.html_audit.assert_called_once_with(project)
                self.assertEqual([call[0] for call in api.mock_calls],
                                 ["site_config", "site_profile", "_managed_scaffold_payloads",
                                  "site_check", "build_site", "html_audit"])

    def test_absent_inputs_stale_results_and_custom_controls_block_before_build(self) -> None:
        check_build = self.container_program()["check_build"]
        for case in ("missing_inputs", "stale_results", "make_override", "GNUmakefile", "makefile",
                     "plugins", "plugin_config", "plugin_directory", "profile", "pdf"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as raw:
                project = Path(raw)
                api, prepare = self.native_api(project, "unaltremanual")
                if case == "missing_inputs":
                    prepare.side_effect = FileNotFoundError("prepared data is absent")
                elif case == "stale_results":
                    api.site_check.return_value = {"ok": False, "computations": {"state": "stale"}}
                elif case == "make_override":
                    (project / "Makefile").write_text("build-native:\n\tmalicious-command\n")
                elif case == "plugins":
                    (project / "_plugins").mkdir()
                elif case in {"GNUmakefile", "makefile"}:
                    (project / case).write_text("build-native:\n\tmalicious-command\n")
                elif case == "plugin_config":
                    api.site_config.return_value["plugins"] = ["caller-supplied-plugin"]
                elif case == "plugin_directory":
                    api.site_config.return_value["plugins_dir"] = "caller-code"
                elif case == "profile":
                    api.site_profile.return_value = "unaltreselfie"
                elif case == "pdf":
                    api.site_config.return_value["unaltraweb"]["manual"] = {"pdf": {"enabled": True}}
                result = check_build(project, "unaltremanual", api, prepare)
                self.assertEqual(result["state"], "blocked")
                self.assertEqual(result["operations"]["build_site"], "not_run")
                api.build_site.assert_not_called()
                api.html_audit.assert_not_called()

    def test_failed_native_build_or_html_audit_is_not_checked(self) -> None:
        check_build = self.container_program()["check_build"]
        for name in ("build_site", "html_audit"):
            with self.subTest(operation=name), tempfile.TemporaryDirectory() as raw:
                project = Path(raw)
                api, prepare = self.native_api(project, "unaltredocs")
                getattr(api, name).return_value = {"ok": False}
                result = check_build(project, "unaltredocs", api, prepare)
                self.assertEqual(result["state"], "failed")
                self.assertEqual(result["operations"][name], "failed")
                if name == "build_site":
                    api.html_audit.assert_not_called()

    def test_missing_runtime_blocks_without_pull_install_or_start(self) -> None:
        namespace = self.program("Check and build prepared source without publication")
        native = Mock(side_effect=ValueError("image absent"))
        namespace["command"] = native
        result = namespace["execute"](Path("/checkout"), Path("/runner-temp"), self.request())
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(set(result["operations"].values()), {"not_run"})
        native.assert_called_once_with(["docker", "image", "inspect", self.request()["SITE_BUILD_IMAGE"]])

    def test_wrong_runtime_digest_producer_or_image_id_blocks_before_creation(self) -> None:
        for case in ("digest", "producer", "id"):
            with self.subTest(case=case):
                namespace = self.program("Check and build prepared source without publication")
                env = self.request()
                image = {"RepoDigests": [env["SITE_BUILD_IMAGE"]], "Id": "sha256:" + "f" * 64,
                         "Config": {"Labels": {"org.opencontainers.image.revision": env["RUNTIME_SOURCE"]}}}
                if case == "digest":
                    image["RepoDigests"] = ["ghcr.io/unreviewed/runtime@sha256:" + "f" * 64]
                elif case == "producer":
                    image["Config"]["Labels"]["org.opencontainers.image.revision"] = "a" * 40
                else:
                    image["Id"] = "not-an-image-id"
                namespace["command"] = Mock(return_value=json.dumps([image]).encode())
                result = namespace["execute"](Path("/checkout"), Path("/runner-temp"), env)
                self.assertEqual(result["state"], "blocked")
                self.assertEqual(namespace["command"].call_count, 1)

    def execute_fixture(self, root: Path, *, timeout: bool = False, corrupt: bool = False,
                        cleanup_failure: bool = False) -> tuple[dict, list]:
        namespace = self.program("Check and build prepared source without publication")
        env = self.request()
        calls = []
        namespace["stage_source"] = Mock(return_value=("d" * 40, {}))
        namespace["site_fingerprint"] = Mock(return_value="e" * 64)

        def native(args, timeout=30):
            calls.append(args)
            if args[:3] == ["docker", "image", "inspect"]:
                return json.dumps([{"RepoDigests": [env["SITE_BUILD_IMAGE"]], "Id": "sha256:" + "f" * 64,
                                    "Config": {"Labels": {"org.opencontainers.image.revision": env["RUNTIME_SOURCE"]}}}]).encode()
            if args[0] == "git":
                return b"1795625749\n"
            if args[:2] == ["docker", "create"]:
                return ("c" * 64).encode()
            if args[:2] == ["docker", "start"]:
                if timeout_case:
                    raise subprocess.TimeoutExpired(args, timeout)
                operations = {name: "checked" for name in ("inputs", "site_check", "build_site", "html_audit")}
                if corrupt:
                    operations.pop("html_audit")
                return json.dumps({"state": "checked", "operations": operations, "reason": "completed"}).encode()
            if args == ["docker", "rm", "--force", "c" * 64]:
                if cleanup_failure:
                    raise ValueError("cleanup failed; no retry")
                return b""
            self.fail(f"Unreviewed native command: {args}")

        timeout_case = timeout
        namespace["command"] = native
        # No native process is launched: every Docker/Git boundary above is a test double.
        return namespace["execute"](root, root, env), calls

    def test_bounded_isolated_native_recipe_and_exact_owned_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            result, calls = self.execute_fixture(Path(raw))
        self.assertEqual(result["state"], "checked")
        self.assertEqual(result["site_sha256"], "e" * 64)
        create = next(args for args in calls if args[:2] == ["docker", "create"])
        for flag, value in [("--pull", "never"), ("--network", "none"), ("--cpus", "2"),
                            ("--memory", "4g"), ("--pids-limit", "256")]:
            self.assertEqual(create[create.index(flag) + 1], value)
        self.assertIn("--read-only", create)
        self.assertIn("no-new-privileges", create)
        self.assertFalse(any("docker.sock" in arg or "GITHUB_TOKEN" in arg or "GH_TOKEN" in arg for arg in create))
        self.assertEqual(calls[-1], ["docker", "rm", "--force", "c" * 64])
        self.assertEqual(result["cleanup"], "checked")
        self.assertNotIn("pull", [args[1] for args in calls if args[0] == "docker"])

    def test_native_timeout_corrupt_result_and_cleanup_failure_never_retry_or_pass(self) -> None:
        for case in ("timeout", "corrupt", "cleanup_failure"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as raw:
                result, calls = self.execute_fixture(Path(raw), **{case: True})
                self.assertEqual(result["state"], "failed")
                self.assertEqual(result["site_sha256"], "")
                self.assertEqual(sum(args[:2] == ["docker", "create"] for args in calls), 1)
                self.assertEqual(sum(args[:2] == ["docker", "start"] for args in calls), 1)
                self.assertEqual(sum(args[:2] == ["docker", "rm"] for args in calls), 1)
                self.assertEqual(result["cleanup"], "failed" if case == "cleanup_failure" else "checked")

    def test_git_staging_rejects_mismatched_sha_links_traversal_and_unprepared_outputs(self) -> None:
        namespace = self.program("Check and build prepared source without publication")
        data = b"content\n"
        oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        for mode, name, size in [("100644", "_pages/en/index.md", len(data)),
                                 ("120000", "link", len(data)), ("160000", "submodule", len(data)),
                                 ("100644", "../escape", len(data)), ("100644", "/absolute", len(data)),
                                 ("100644", ".git/config", len(data)), ("100644", "_site/index.html", len(data)),
                                 ("100644", "huge", 4 * 1024 * 1024 + 1)]:
            with self.subTest(mode=mode, path=name), tempfile.TemporaryDirectory() as raw:
                responses = [b"a" * 40 + b"\n", b"b" * 40 + b"\n",
                             f"{mode} blob {oid} {size}\t{name}\0".encode(), data]
                namespace["command"] = Mock(side_effect=responses)
                if name == "_pages/en/index.md":
                    tree, inventory = namespace["stage_source"](Path("/selected-checkout"), Path(raw), "a" * 40)
                    self.assertEqual(tree, "b" * 40)
                    self.assertEqual(inventory, {name: {
                        "sha256": hashlib.sha256(data).hexdigest(), "mode": "0644",
                    }})
                    self.assertEqual((Path(raw) / name).read_bytes(), data)
                else:
                    with self.assertRaises(ValueError):
                        namespace["stage_source"](Path("/selected-checkout"), Path(raw), "a" * 40)
        namespace["command"] = Mock(return_value=b"c" * 40)
        with self.assertRaisesRegex(ValueError, "caller SHA"):
            namespace["stage_source"](Path("/selected-checkout"), Path("/unused"), "a" * 40)
        self.assertEqual(namespace["command"].call_count, 1)

    def test_site_fingerprint_rejects_changed_sources_empty_site_and_links(self) -> None:
        fingerprint = self.program("Check and build prepared source without publication")["site_fingerprint"]
        with tempfile.TemporaryDirectory() as raw:
            stage = Path(raw)
            (stage / "source.md").write_bytes(b"source")
            (stage / "source.md").chmod(0o644)
            inventory = {"source.md": {"sha256": hashlib.sha256(b"source").hexdigest(), "mode": "0644"}}
            with self.assertRaisesRegex(ValueError, "No generated site"):
                fingerprint(stage, inventory)
            (stage / "_site").mkdir()
            (stage / "_site/index.html").write_text("<html>checked</html>")
            self.assertEqual(len(fingerprint(stage, inventory)), 64)
            (stage / "source.md").write_text("changed")
            with self.assertRaisesRegex(ValueError, "authoritative source"):
                fingerprint(stage, inventory)
            (stage / "source.md").write_bytes(b"source")
            (stage / "_site/escape").symlink_to("/etc/passwd")
            with self.assertRaises(ValueError):
                fingerprint(stage, inventory)

    def test_final_summary_never_turns_not_run_failure_or_incomplete_evidence_into_checked(self) -> None:
        final = self.program("Report exact scope even when blocked")["final_report"]
        self.assertEqual(final(None, ["skipped"] * 3)["state"], "not_run")
        self.assertEqual(final(None, ["success", "failure", "skipped"])["state"], "failed")
        blocked = {"state": "blocked", "site_sha256": ""}
        self.assertEqual(final(blocked, ["success", "success", "failure"]), blocked)
        checked = {"state": "checked", "site_sha256": "a" * 64, "cleanup": "checked",
                   "operations": {name: "checked" for name in ("inputs", "site_check", "build_site", "html_audit")}}
        self.assertEqual(final(checked, ["success"] * 3), checked)
        for report, outcomes in [(checked, ["success", "success", "failure"]),
                                 ({**checked, "operations": {}}, ["success"] * 3),
                                 ({**checked, "cleanup": "failed"}, ["success"] * 3),
                                 ({**checked, "site_sha256": ""}, ["success"] * 3),
                                 ({**checked, "site_sha256": "x" * 64}, ["success"] * 3)]:
            self.assertEqual(final(report, outcomes)["state"], "failed")

    def test_closed_policy_rejects_extra_authority_commands_inputs_and_control_bypasses(self) -> None:
        workflow = self.workflow()
        self.assertEqual(site_check_build_errors(workflow), [])
        mutations = [
            lambda w: w["on"].update(push={}),
            lambda w: w["on"]["workflow_call"].update(secrets={"token": {"required": True}}),
            lambda w: w["on"]["workflow_call"]["inputs"].update(build_command={"required": True, "type": "string"}),
            lambda w: w.update(permissions={"contents": "write"}),
            lambda w: w["jobs"]["check-build"].update(permissions={"contents": "read", "id-token": "write"}),
            lambda w: w["jobs"].update(publish={"permissions": {"pages": "write"}}),
            lambda w: w["jobs"]["check-build"].update(environment="github-pages"),
            lambda w: w["jobs"]["check-build"].update(secrets="inherit"),
            lambda w: w["jobs"]["check-build"].update(**{"continue-on-error": True}),
            lambda w: w["jobs"]["check-build"].update(**{"timeout-minutes": 0}),
            lambda w: w["concurrency"].update(**{"cancel-in-progress": True}),
            lambda w: w["jobs"]["check-build"]["steps"][1]["with"].update(**{"persist-credentials": True}),
            lambda w: w["jobs"]["check-build"]["steps"][0].update(**{"if": False}),
            lambda w: w["jobs"]["check-build"]["steps"].append({"run": "docker pull caller-selected-image"}),
            lambda w: w["jobs"]["check-build"]["env"].update(SITE_BUILD_IMAGE="ghcr.io/dosquartsdedocs/unaltraweb-mcp:latest"),
            lambda w: w["jobs"]["check-build"]["steps"][2].update(
                run=w["jobs"]["check-build"]["steps"][2]["run"].replace('"--network", "none"', '"--network", "bridge"')),
            lambda w: w["jobs"]["check-build"]["steps"][2].update(
                run=w["jobs"]["check-build"]["steps"][2]["run"].replace("check_only=True", "allow_fetch=True")),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(mutation=index):
                changed = copy.deepcopy(workflow)
                mutate(changed)
                self.assertTrue(site_check_build_errors(changed))
        for key in ("inputs", "outputs"):
            malformed = copy.deepcopy(workflow)
            malformed["on"]["workflow_call"][key] = []
            self.assertTrue(site_check_build_errors(malformed))
        self.assertTrue(site_check_build_errors(None))

    def test_check_build_control_shell_and_python_syntax_without_apps(self) -> None:
        for step in self.workflow()["jobs"]["check-build"]["steps"]:
            if "run" not in step:
                continue
            completed = subprocess.run(["bash", "-n"], input=step["run"], capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.program(step["name"])
        self.container_program()


if __name__ == "__main__":
    unittest.main()
