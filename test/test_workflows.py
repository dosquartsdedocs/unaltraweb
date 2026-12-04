from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.validate_workflows import JOB_ENV_RUNNER_CONTEXT, load_workflow, validate_workflows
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


    def test_ci_native_readback_has_only_exact_read_permissions_and_context(self) -> None:
        """HOST contracts only; no GitHub token/API transfer is executed."""
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        self.assertEqual(ci_scope_errors(workflow), [])
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        python = workflow["jobs"]["python"]
        self.assertEqual(python["permissions"], {"contents": "read", "actions": "read"})
        for job_name, job in workflow["jobs"].items():
            if job_name != "python":
                self.assertNotIn("permissions", job)
        steps = {step["name"]: step for step in python["steps"]}
        readback = steps["Read back synthetic native candidate by exact ID"]
        self.assertEqual(readback["uses"], "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093")
        self.assertEqual(readback["with"], {
            "artifact-ids": "${{ steps.synthetic_upload.outputs.artifact-id }}",
            "github-token": "${{ github.token }}",
            "repository": "${{ github.repository }}",
            "run-id": "${{ github.run_id }}",
            "merge-multiple": True,
            "path": "${{ runner.temp }}/synthetic-release-readback",
        })
        upload = steps["Upload synthetic native candidate"]["with"]
        self.assertEqual(upload["retention-days"], 1)
        self.assertIs(upload["overwrite"], False)
        self.assertEqual(steps["Verify real Actions v4 native candidate bytes"]["env"],
                         {"TRANSFER_SHA256": "${{ steps.synthetic.outputs.sha256 }}"})

    def test_ci_native_readback_rejects_missing_or_expanded_python_permissions(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        permissions = (
            None, {}, {"actions": "read"}, {"contents": "read"}, "read-all", "write-all",
            {"contents": "write", "actions": "read"},
            {"contents": "read", "actions": "write"},
            {"contents": "read", "actions": "admin"},
            {"contents": "read", "actions": "read", "id-token": "write"},
            {"contents": "read", "actions": "read", "packages": "read"},
            {"contents": "read", "actions": "read", "security-events": "write"},
        )
        for value in permissions:
            with self.subTest(permissions=value):
                changed = copy.deepcopy(workflow)
                changed["jobs"]["python"]["permissions"] = value
                self.assertTrue(any("job boundary cannot skip" in error for error in ci_scope_errors(changed)))
        changed = copy.deepcopy(workflow)
        del changed["jobs"]["python"]["permissions"]
        self.assertTrue(any("job boundary cannot skip" in error for error in ci_scope_errors(changed)))

    def test_ci_native_read_authority_cannot_expand_other_jobs_or_global_scope(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        for job_name in ("distribution", "gem", "docker"):
            for value in ({"contents": "read"}, {"contents": "read", "actions": "read"}, "read-all"):
                with self.subTest(job=job_name, permissions=value):
                    changed = copy.deepcopy(workflow)
                    changed["jobs"][job_name]["permissions"] = value
                    self.assertTrue(any("job boundary cannot skip" in error for error in ci_scope_errors(changed)))
        changed = copy.deepcopy(workflow)
        changed["permissions"] = {"contents": "read", "actions": "read"}
        self.assertTrue(any("only contents: read" in error for error in ci_scope_errors(changed)))

    def test_ci_native_readback_rejects_token_run_repository_and_ID_fallbacks(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        name = "Read back synthetic native candidate by exact ID"
        original = next(step for step in workflow["jobs"]["python"]["steps"] if step["name"] == name)["with"]
        variants = [("omitted-" + field, {key: value for key, value in original.items() if key != field})
                    for field in original]
        for field, value in (
            ("github-token", ""), ("github-token", None),
            ("github-token", "${{ secrets.PAT }}"), ("github-token", "${{ secrets.GITHUB_TOKEN }}"),
            ("repository", "another/repository"), ("repository", "${{ github.event.pull_request.head.repo.full_name }}"),
            ("run-id", "123"), ("run-id", "${{ github.event.workflow_run.id }}"),
            ("artifact-ids", ""), ("artifact-ids", "latest"),
            ("artifact-ids", "${{ steps.other.outputs.artifact-id }}"),
            ("merge-multiple", False), ("merge-multiple", 1), ("path", "unverified"),
        ):
            variants.append((field + "=" + str(value), {**original, field: value}))
        by_name = {key: value for key, value in original.items() if key != "artifact-ids"}
        variants.extend([
            ("name-instead-of-ID", {**by_name, "name": "latest"}),
            ("pattern-instead-of-ID", {**by_name, "pattern": "*"}),
            ("extra-name-fallback", {**original, "name": "synthetic-native-latest"}),
            ("extra-fallback", {**original, "fallback": "latest"}),
            ("missing-mapping", None),
        ])
        for label, settings in variants:
            with self.subTest(mutation=label):
                changed = copy.deepcopy(workflow)
                step = next(step for step in changed["jobs"]["python"]["steps"] if step["name"] == name)
                step["with"] = settings
                self.assertTrue(any("synthetic native controls" in error for error in ci_scope_errors(changed)))

    def test_ci_native_controls_reject_hash_verifier_retention_and_source_changes(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        prepare = "Prepare synthetic native candidate for Actions v4"
        upload = "Upload synthetic native candidate"
        readback = "Read back synthetic native candidate by exact ID"
        verify = "Verify real Actions v4 native candidate bytes"
        mutations = (
            (prepare, ("run",), "python another-producer.py"),
            (prepare, ("id",), "other"),
            (upload, ("with", "retention-days"), 7),
            (upload, ("with", "retention-days"), True),
            (upload, ("with", "overwrite"), True),
            (upload, ("with", "overwrite"), 0),
            (upload, ("with", "name"), "synthetic-native-latest"),
            (upload, ("with", "path"), "another-control"),
            (upload, ("with", "if-no-files-found"), "ignore"),
            (upload, ("uses",), "actions/upload-artifact@v4"),
            (readback, ("uses",), "actions/download-artifact@v4"),
            (readback, ("env",), {"GH_TOKEN": "${{ secrets.PAT }}"}),
            (verify, ("env", "TRANSFER_SHA256"), "0" * 64),
            (verify, ("env",), {}),
            (verify, ("run",), ":"),
            (verify, ("run",), 'python scripts/test_candidate_transfer.py verify --path "$RUNNER_TEMP/synthetic-release-readback"'),
            (verify, ("continue-on-error",), True),
            (verify, ("if",), False),
        )
        for name, fields, value in mutations:
            with self.subTest(step=name, fields=fields, value=value):
                changed = copy.deepcopy(workflow)
                target = next(step for step in changed["jobs"]["python"]["steps"] if step["name"] == name)
                for field in fields[:-1]:
                    target = target[field]
                target[fields[-1]] = value
                self.assertTrue(any("synthetic native controls" in error for error in ci_scope_errors(changed)))

    def test_ci_native_controls_cannot_be_removed_duplicated_or_reordered(self) -> None:
        workflow = load_workflow(ROOT / ".github/workflows/ci.yml")
        names = ("Prepare synthetic native candidate for Actions v4", "Upload synthetic native candidate",
                 "Read back synthetic native candidate by exact ID", "Verify real Actions v4 native candidate bytes")
        for name in names:
            for mutation in ("removed", "duplicated"):
                with self.subTest(step=name, mutation=mutation):
                    changed = copy.deepcopy(workflow)
                    steps = changed["jobs"]["python"]["steps"]
                    if mutation == "removed":
                        changed["jobs"]["python"]["steps"] = [step for step in steps if step["name"] != name]
                    else:
                        steps.append(copy.deepcopy(next(step for step in steps if step["name"] == name)))
                    self.assertTrue(any("synthetic native controls" in error for error in ci_scope_errors(changed)))
        changed = copy.deepcopy(workflow)
        steps = changed["jobs"]["python"]["steps"]
        indexes = [index for index, step in enumerate(steps) if step["name"] in names]
        steps[indexes[0]], steps[indexes[1]] = steps[indexes[1]], steps[indexes[0]]
        self.assertTrue(any("synthetic native controls" in error for error in ci_scope_errors(changed)))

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
        for field, value in (("if", "success()"), ("uses", "actions/upload-artifact@v4"), ("continue-on-error", True)):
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
            ("      - name: Verify manual PDF image provenance\n        if: ${{ inputs.manual-pdf-delivery == 'local-build' }}\n",
             "      - name: Verify manual PDF image provenance\n        if: false\n"),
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
                # Exercise a valid workflow with a disabled gate, not duplicate YAML.
                self.assertIsInstance(load_workflow(path), dict)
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


if __name__ == "__main__":
    unittest.main()
