from __future__ import annotations

import io
import json
import os
import copy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scripts import validate_distribution as distribution_validator
from scripts import test_wheel_install as wheel_installer
from unaltraweb_mcp import __version__, cli, site_tools
from unaltraweb_mcp.distribution import (
    companion_dependency_requirements,
    component_contract_semantic_errors,
    component_reference,
    distribution_contract,
    is_mutable_reference,
    validate_component_contract,
)
from unaltraweb_mcp.consumer_advisory import consumer_integration, distribution_doctor
from scripts.validate_distribution import (
    load_release_candidate_receipt_errors,
    publish_ref_errors,
    release_candidate_receipt_errors,
    release_tag_status_errors,
)


class DistributionTests(unittest.TestCase):
    def test_wheel_implicit_subprocess_excludes_inherited_source_pythonpath(self) -> None:
        inherited = {"PYTHONPATH": "/factory/src", "PATH": "/native/bin"}
        completed = subprocess.CompletedProcess(["fixture-command"], 0, stdout="ok", stderr="")
        with patch.dict(wheel_installer.os.environ, inherited, clear=True):
            with patch.object(wheel_installer.subprocess, "run", return_value=completed) as child:
                self.assertIs(wheel_installer.run(["fixture-command"], cwd=wheel_installer.ROOT), completed)
                self.assertNotIn("PYTHONPATH", child.call_args.kwargs["env"])
                self.assertEqual(os.environ["PYTHONPATH"], inherited["PYTHONPATH"])

    def test_wheel_clean_baseline_preserves_innocent_data_and_flags(self) -> None:
        expected = {
            "PATH": "/native/bin",
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": "/owned/tmp",
            "UNALTRAWEB_TEST_FLAG": "keep-exact-origin-assertions",
        }
        inherited = {**expected, "PYTHONPATH": "/factory/src"}
        with patch.dict(wheel_installer.os.environ, inherited, clear=True):
            baseline = wheel_installer.subprocess_environment()
            self.assertEqual(baseline, expected)
            self.assertIsNot(baseline, os.environ)
            self.assertEqual(dict(os.environ), inherited)

    def test_wheel_explicit_negative_subprocess_environment_is_not_sanitized(self) -> None:
        inherited = {"PYTHONPATH": "/caller/src", "PIP_NO_INDEX": "1", "PATH": "/native/bin"}
        for explicit in (
            {"PYTHONPATH": "/negative/source", "PIP_NO_INDEX": "0", "NEGATIVE_CASE": "on"},
            {},
        ):
            with self.subTest(environment=explicit):
                original = explicit.copy()
                completed = subprocess.CompletedProcess(["negative-fixture"], 2, stdout="", stderr="refused")
                with patch.dict(wheel_installer.os.environ, inherited, clear=True):
                    with patch.object(wheel_installer.subprocess, "run", return_value=completed) as child:
                        self.assertIs(
                            wheel_installer.run(
                                ["negative-fixture"], cwd=wheel_installer.ROOT, env=explicit, expected=2
                            ),
                            completed,
                        )
                        self.assertIs(child.call_args.kwargs["env"], explicit)
                        self.assertEqual(explicit, original)

    def test_wheel_source_copy_excludes_only_root_operational_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "root"
            operational = root / "sandbox" / "coordination"
            operational.mkdir(parents=True)
            fifo = operational / "lease.fifo"
            os.mkfifo(fifo, 0o620)
            before = fifo.lstat()
            source_files = {
                "README.md": b"ordinary source bytes\n",
                "src/package.py": b"VALUE = b'unchanged'\n",
                "src/data.bin": b"\x00\xff\x01",
            }
            for name, content in source_files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            copied = Path(raw) / "copied"
            with patch.object(wheel_installer, "ROOT", root):
                shutil.copytree(root, copied, ignore=wheel_installer.source_copy_ignore)
            self.assertFalse((copied / "sandbox").exists())
            after = fifo.lstat()
            self.assertTrue(stat.S_ISFIFO(after.st_mode))
            self.assertEqual(
                (after.st_dev, after.st_ino, after.st_mode, after.st_mtime_ns, after.st_ctime_ns),
                (before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns),
            )
            for name, content in source_files.items():
                self.assertEqual((copied / name).read_bytes(), content)
                self.assertEqual((root / name).read_bytes(), content)

    def test_wheel_source_copy_preserves_nested_source_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "root"
            nested = root / "src" / "package" / "sandbox" / "fixture.bin"
            nested.parent.mkdir(parents=True)
            content = b"nested source sandbox\x00\xff\n"
            nested.write_bytes(content)
            copied = Path(raw) / "copied"
            with patch.object(wheel_installer, "ROOT", root):
                shutil.copytree(root, copied, ignore=wheel_installer.source_copy_ignore)
            self.assertEqual((copied / nested.relative_to(root)).read_bytes(), content)
            self.assertEqual(nested.read_bytes(), content)

    def test_wheel_source_copy_still_refuses_fifo_outside_root_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "root"
            fifo = root / "src" / "ordinary.fifo"
            fifo.parent.mkdir(parents=True)
            os.mkfifo(fifo, 0o600)
            before = fifo.lstat()
            copied = Path(raw) / "copied"
            with patch.object(wheel_installer, "ROOT", root):
                with self.assertRaisesRegex(shutil.Error, "is a named pipe") as caught:
                    shutil.copytree(root, copied, ignore=wheel_installer.source_copy_ignore)
            errors = caught.exception.args[0]
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0][0], str(fifo))
            self.assertEqual(errors[0][1], str(copied / "src" / "ordinary.fifo"))
            self.assertIn("is a named pipe", errors[0][2])
            after = fifo.lstat()
            self.assertTrue(stat.S_ISFIFO(after.st_mode))
            self.assertEqual(
                (after.st_dev, after.st_ino, after.st_mode, after.st_mtime_ns, after.st_ctime_ns),
                (before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns),
            )

    def test_provider_contract_rejects_duplicate_authority_and_boolean_schema(self) -> None:
        from unaltraweb_mcp.distribution import _strict_json
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "contract.json"
            path.write_text('{"deployment_contract":{},"deployment_contract":{}}')
            with self.assertRaisesRegex(ValueError, "duplicate component contract key"):
                _strict_json(path)
        schema = json.loads((Path(__file__).resolve().parents[1] / "src/unaltraweb_mcp/component-contract.schema.json").read_text())
        contract = distribution_contract()
        contract["schema_version"] = True
        with self.assertRaises(RuntimeError):
            validate_component_contract(contract, schema)

    def test_generated_workflow_has_an_independent_reviewed_pin(self) -> None:
        integration = consumer_integration()
        integration.update(core_sha="1" * 40, site_deploy_workflow_sha="2" * 40)
        with tempfile.TemporaryDirectory() as raw, patch("unaltraweb_mcp.site_tools.consumer_integration", return_value=integration):
            project = Path(raw) / "manual"
            site_tools.new_web(project, site_profile_value="unaltremanual")
            self.assertIn('ref: "' + "1" * 40 + '"', (project / "Gemfile").read_text())
            self.assertIn("@" + "2" * 40, (project / ".github/workflows/deploy.yml").read_text())
            self.assertNotIn("@" + "1" * 40, (project / ".github/workflows/deploy.yml").read_text())

    def test_legacy_integration_defaults_workflow_pin_to_core(self) -> None:
        contract = distribution_contract()
        del contract["consumer_integration"]["site_deploy_workflow_sha"]
        contract.pop("deployment_contract")
        self.assertEqual(component_contract_semantic_errors(contract), [])
        with patch("unaltraweb_mcp.distribution._contract", return_value=contract):
            self.assertEqual(consumer_integration()["site_deploy_workflow_sha"], contract["consumer_integration"]["core_sha"])

    def test_deployment_records_bind_the_selected_worker_and_exact_migration(self) -> None:
        for mutation in ("missing-worker", "duplicate-worker", "zero-producer", "ambiguous-migration"):
            with self.subTest(mutation=mutation):
                contract = distribution_contract()
                deployment = contract["deployment_contract"]
                if mutation == "missing-worker":
                    deployment["manual_pdf_workers"] = []
                elif mutation == "duplicate-worker":
                    deployment["manual_pdf_workers"].append(deployment["manual_pdf_workers"][0])
                elif mutation == "zero-producer":
                    deployment["manual_pdf_workers"][0]["producer_sha"] = "0" * 40
                else:
                    deployment["caller_migrations"].append(deployment["caller_migrations"][0])
                self.assertTrue(component_contract_semantic_errors(contract))

    def test_ready_tuple_checks_the_selected_workflow_and_its_own_records(self) -> None:
        from scripts.validate_workflows import load_workflow
        root = Path(__file__).resolve().parents[1]
        workflow = load_workflow(root / ".github/workflows/site-deploy.yml")
        contract = distribution_contract()
        self.assertEqual(distribution_validator.selected_deployment_errors(contract, workflow, contract), [])
        older = copy.deepcopy(workflow)
        step = next(row for row in older["jobs"]["build"]["steps"] if row.get("name") == "Verify manual PDF image provenance")
        step["run"] = 'test "$image_revision" = "$WORKFLOW_SHA"\n'
        self.assertTrue(distribution_validator.selected_deployment_errors(contract, older, contract))
        wrong_source = copy.deepcopy(contract)
        for record in wrong_source["deployment_contract"]["manual_pdf_workers"]:
            record["producer_sha"] = "1" * 40
        self.assertTrue(distribution_validator.selected_deployment_errors(contract, workflow, wrong_source))

    def test_selected_external_workflow_checks_exact_condition_and_surrounding_controls(self) -> None:
        from scripts.validate_workflows import load_workflow
        root = Path(__file__).resolve().parents[1]
        workflow = load_workflow(root / ".github/workflows/site-deploy.yml")
        contract = distribution_contract()
        self.assertEqual(distribution_validator.selected_deployment_errors(contract, workflow, contract), [])
        for mutation in ("missing-if", "false-if", "always-if", "changed-run", "extra-gate-field",
                         "missing-readback", "missing-mode-input"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(workflow)
                steps = changed["jobs"]["build"]["steps"]
                step = next(row for row in steps if row.get("name") == "Verify manual PDF image provenance")
                if mutation == "missing-if":
                    del step["if"]
                elif mutation in {"false-if", "always-if"}:
                    step["if"] = "${{ false }}" if mutation == "false-if" else "${{ always() }}"
                elif mutation == "changed-run":
                    step["run"] += "\ntrue\n"
                elif mutation == "extra-gate-field":
                    step["continue-on-error"] = True
                elif mutation == "missing-readback":
                    selected = next(row for row in steps if row.get("name") == "Verify external manual downloads before Pages")
                    selected["run"] = selected["run"].replace("--verify-public", "")
                else:
                    del changed["on"]["workflow_call"]["inputs"]["manual-pdf-delivery"]
                self.assertTrue(distribution_validator.selected_deployment_errors(contract, changed, contract))

    def test_selected_legacy_provenance_keeps_its_literal_complete_gate(self) -> None:
        from scripts.validate_workflows import load_workflow_text
        root = Path(__file__).resolve().parents[1]
        old = "5d3f6190320b3bc28377eb6cc99e640e77d0bf45"
        workflow = load_workflow_text(subprocess.check_output(
            ["git", "show", old + ":.github/workflows/site-deploy.yml"], cwd=root, text=True))
        provider = json.loads(subprocess.check_output(
            ["git", "show", old + ":src/unaltraweb_mcp/component-contract.json"], cwd=root, text=True))
        contract = distribution_contract()
        self.assertEqual(distribution_validator.selected_deployment_errors(contract, workflow, provider), [])
        for condition in ("${{ false }}", "${{ inputs.manual-pdf-delivery == 'local-build' }}"):
            with self.subTest(condition=condition):
                changed = copy.deepcopy(workflow)
                step = next(row for row in changed["jobs"]["build"]["steps"]
                            if row.get("name") == "Verify manual PDF image provenance")
                step["if"] = condition
                self.assertTrue(distribution_validator.selected_deployment_errors(contract, changed, provider))

    def test_publish_preflight_reuses_only_digest_pinned_released_pdf(self) -> None:
        contract = distribution_contract()
        contract["wheel_contract"]["factory_required_mcp"].remove("manual-practice-compose")  # Legacy release gate under test.
        contract["components"]["manual_pdf"].update(version="0.5.0", release="v0.5.0", release_status="released", reference=consumer_integration()["manual_pdf_image"])
        kwargs = {"ref_type": "branch", "ref_name": "main", "default_branch": "main", "component_ids": ["runtime", "mcp", "manual_pdf"]}
        self.assertEqual(publish_ref_errors(contract, **kwargs), [])
        for status, reference in (
            ("ready", contract["components"]["manual_pdf"]["reference"]),
            ("released", "ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf:0.5.0"),
            ("released", "ghcr.io/dosquartsdedocs/elsewhere@sha256:" + "1" * 64),
        ):
            changed = copy.deepcopy(contract)
            changed["components"]["manual_pdf"].update(release_status=status, reference=reference)
            self.assertTrue(publish_ref_errors(changed, **kwargs))

    def test_released_worker_versions_are_preserved_without_relaxing_new_candidates(self) -> None:
        contract = distribution_contract()
        self.assertEqual(distribution_validator.component_version_errors(contract), [])
        for name in ("compute_python", "compute_r", "web_capture", "manual_pdf"):
            changed = copy.deepcopy(contract)
            worker = changed["components"][name]
            worker.update(version="0.1.0", release="v0.1.0", release_status="released", reference=worker["image_repository"] + "@sha256:" + "1" * 64)
            if name == "manual_pdf":
                changed["consumer_integration"]["manual_pdf_image"] = worker["reference"]
                changed["deployment_contract"]["manual_pdf_workers"].append({"reference": worker["reference"], "producer_sha": "1" * 40})
            self.assertEqual(distribution_validator.component_version_errors(changed), [])
            self.assertEqual(component_contract_semantic_errors(changed), [])
            for status in ("pending", "ready", "unavailable"):
                worker["release_status"] = status
                self.assertIn(
                    f"{name} version does not match release {contract['release']['version']}",
                    distribution_validator.component_version_errors(changed),
                )
            worker.update(release_status="released", reference=f"{worker['image_repository']}:0.1.0")
            self.assertIn(f"{name} released container reference must use an immutable digest",
                          component_contract_semantic_errors(changed))
        changed = copy.deepcopy(contract)
        changed["components"]["runtime"].update(version="0.1.0", release_status="released")
        self.assertIn(f"runtime version does not match release {contract['release']['version']}",
                      distribution_validator.component_version_errors(changed))

    def test_hashed_companion_wheels_are_bound_to_provider_release_and_version(self) -> None:
        contract = distribution_contract()
        self.assertEqual(component_contract_semantic_errors(contract), [])
        for name in ("diavisuals", "vegavisuals"):
            selected = contract["components"][name]
            reference = selected["reference"]
            self.assertFalse(is_mutable_reference(reference))
            self.assertEqual(companion_dependency_requirements(name)["uv_spec"], f"{name}[mcp] @ {reference}")
            invalid_references = [
                reference.split("#")[0],
                reference.replace("github.com", "example.invalid"),
                reference.replace(f"/download/{selected['release']}/", "/download/v99.0.0/"),
                reference.replace(f"/{name}-{selected['version']}-", f"/{name}-99.0.0-"),
                reference.split("#")[0] + "#sha256=" + "0" * 64,
                reference + "\n",
            ]
            for invalid in invalid_references:
                with self.subTest(name=name, reference=invalid):
                    changed = copy.deepcopy(contract)
                    changed["components"][name]["reference"] = invalid
                    self.assertIn(
                        f"{name} companion reference does not match its repository and release",
                        component_contract_semantic_errors(changed),
                    )
            legacy = {**selected, "reference": f"{selected['repository']}.git@{selected['release']}"}
            with patch("unaltraweb_mcp.distribution.component", return_value=legacy):
                self.assertEqual(companion_dependency_requirements(name)["uv_spec"], f"{name}[mcp] @ git+{legacy['reference']}")

    def test_component_contract_covers_the_modular_release(self) -> None:
        contract = distribution_contract()

        self.assertEqual(contract["schema_version"], 1)
        self.assertEqual(contract["release"]["version"], __version__)
        projected = consumer_integration()
        self.assertEqual(contract["consumer_integration"], {key: value for key, value in projected.items() if key != "core_gem_version"})
        self.assertRegex(projected["core_gem_version"], r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertRegex(contract["consumer_integration"]["core_sha"], r"^[0-9a-f]{40}$")
        self.assertRegex(contract["consumer_integration"]["vegavisuals_sha"], r"^[0-9a-f]{40}$")
        self.assertRegex(
            contract["consumer_integration"]["manual_pdf_image"],
            r"^ghcr\.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:[0-9a-f]{64}$",
        )
        self.assertEqual(
            set(contract["components"]),
            {"gem", "wheel", "runtime", "mcp", "compute_python", "compute_r", "web_capture", "manual_pdf", "diavisuals", "vegavisuals", "qgis_practice_verifier"},
        )
        self.assertEqual(
            {name for name, value in contract["components"].items() if value["included_in_wheel"]},
            {"wheel"},
        )
        self.assertTrue(all(value["repository"].startswith("https://") for value in contract["components"].values()))
        self.assertEqual(contract["receipt_contract"]["input_inventory"], "exact")
        self.assertEqual(
            contract["receipt_contract"]["vegavisuals_dependencies"],
            ["manifest.inputs", "visualizations[].inputs", "spec.data.url"],
        )
        self.assertEqual(contract["receipt_contract"]["diavisuals_dependencies"], [])
        self.assertEqual(
            {contract["components"][name]["release_status"] for name in ["diavisuals", "vegavisuals"]},
            {"released"},
        )
        self.assertTrue(all(
            component.get("image_repository", "").startswith("ghcr.io/dosquartsdedocs/")
            for component in contract["components"].values()
            if component["kind"] == "container"
        ))

    def test_doctor_reports_healthy_limited_wheel_mode(self) -> None:
        contract = distribution_contract()
        expected_pending = sorted(
            component_id
            for component_id, component in contract["components"].items()
            if component["release_status"] == "pending"
        )
        result = distribution_doctor()

        self.assertTrue(result["ok"])
        self.assertTrue(result["offline"])
        self.assertTrue(result["limited"])
        self.assertEqual(result["release_ready"], not expected_pending)
        self.assertEqual(result["pending_releases"], expected_pending)
        self.assertEqual(result["unavailable_releases"], [])
        self.assertEqual(result["receipt_contract"]["input_inventory"], "exact")
        self.assertEqual(result["consumer_integration"], consumer_integration())
        self.assertEqual(result["mode"], "wheel")
        self.assertIn("UW-DIST-WHEEL-MODE", {item["code"] for item in result["findings"]})
        if expected_pending:
            self.assertIn("UW-DIST-RELEASE-PENDING", {item["code"] for item in result["findings"]})
        else:
            self.assertNotIn("UW-DIST-RELEASE-PENDING", {item["code"] for item in result["findings"]})
        self.assertNotIn("UW-DIST-COMPANION-RELEASE-PENDING", {item["code"] for item in result["findings"]})
        for finding in result["findings"]:
            self.assertEqual(
                {"code", "severity", "expected", "actual", "remediation"},
                {key for key in finding if key != "component"},
            )

    def test_doctor_treats_unavailable_external_releases_as_not_release_ready(self) -> None:
        contract = distribution_contract()
        contract["components"]["vegavisuals"]["release_status"] = "unavailable"
        expected_pending = sorted(
            component_id
            for component_id, component in contract["components"].items()
            if component["release_status"] == "pending"
        )

        with patch("unaltraweb_mcp.distribution.distribution_contract", return_value=contract):
            result = distribution_doctor()

        self.assertTrue(result["ok"])
        self.assertFalse(result["release_ready"])
        self.assertEqual(result["pending_releases"], expected_pending)
        self.assertEqual(result["unavailable_releases"], ["vegavisuals"])
        self.assertIn("UW-DIST-COMPANION-RELEASE-UNAVAILABLE", {item["code"] for item in result["findings"]})

    def test_doctor_treats_reviewed_candidates_as_release_ready(self) -> None:
        contract = distribution_contract()
        for component in contract["components"].values():
            if component["release_status"] == "pending":
                component["release_status"] = "ready"

        with patch("unaltraweb_mcp.distribution.distribution_contract", return_value=contract):
            result = distribution_doctor()

        self.assertTrue(result["ok"])
        self.assertTrue(result["release_ready"])
        self.assertEqual(result["pending_releases"], [])
        self.assertNotIn("UW-DIST-RELEASE-PENDING", {item["code"] for item in result["findings"]})

    def test_doctor_inspects_only_features_selected_by_project_config(self) -> None:
        version = distribution_contract()["release"]["version"]
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project)
            (project / "_config.yml").write_text(
                "theme: unaltraweb\nunaltraweb:\n  site_profile: unaltremanual\n  manual:\n    pdf:\n      enabled: true\n",
                encoding="utf-8",
            )
            (project / "Gemfile").write_text(f'gem "unaltraweb", "= {version}"\n', encoding="utf-8")
            (project / "Gemfile.lock").write_text(f"DEPENDENCIES\n  unaltraweb (= {version})\n", encoding="utf-8")
            (project / "Makefile").write_text(f"MCP_IMAGE ?= {component_reference('mcp')}\n", encoding="utf-8")
            (project / ".unaltraweb").mkdir()
            (project / ".unaltraweb/computations.yml").write_text(
                "version: 1\nengines:\n  python:\n    image: registry.example/manual:main\n",
                encoding="utf-8",
            )
            (project / ".vegavisuals.yml").write_text("visualizations: []\n", encoding="utf-8")
            (project / "assets").mkdir()
            (project / "assets/home.capture.yml").write_text("id: home\n", encoding="utf-8")

            result = distribution_doctor(project=project)

        self.assertTrue(result["ok"])
        self.assertEqual(result["project"]["profile"], "unaltremanual")
        self.assertTrue(result["project"]["features"]["manual_computations"])
        self.assertTrue(result["project"]["features"]["web_captures"])
        self.assertTrue(result["project"]["features"]["manual_pdf"])
        self.assertTrue(result["project"]["features"]["vegavisuals"])
        self.assertIn("manual_pdf", result["selected_components"])
        self.assertIn("UW-DIST-PROJECT-MUTABLE-PIN", {item["code"] for item in result["findings"]})

    def test_new_manual_selects_factory_owned_python_and_r_workers(self) -> None:
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project) / "manual"
            site_tools.new_web(project, site_profile_value="unaltremanual")

            result = distribution_doctor(project=project)

        self.assertTrue(result["ok"], result["findings"])
        self.assertTrue(result["project"]["features"]["manual_computations"])
        self.assertIn("compute_python", result["selected_components"])
        self.assertIn("compute_r", result["selected_components"])
        self.assertEqual(result["docker"]["images"]["compute_python"], component_reference("compute_python"))
        self.assertEqual(result["docker"]["images"]["compute_r"], component_reference("compute_r"))

    def test_project_doctor_associates_git_pins_with_unaltraweb(self) -> None:
        version = distribution_contract()["release"]["version"]
        integration = consumer_integration()
        wrong_sha = "0" * 40
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project)
            (project / "_config.yml").write_text(
                "theme: unaltraweb\nunaltraweb:\n  site_profile: unaltredocs\n",
                encoding="utf-8",
            )
            (project / "Gemfile").write_text(
                "source \"https://rubygems.org\"\n\n"
                "group :jekyll_plugins do\n"
                f"  gem \"decoy\", \"= 1.0.0\",\n      git: \"{integration['core_repository']}\",\n      ref: \"{integration['core_sha']}\"\n"
                f"  gem \"unaltraweb\", \"= {version}\",\n      git: \"https://github.com/example/wrong.git\",\n      ref: \"{wrong_sha}\"\n"
                "end\n",
                encoding="utf-8",
            )
            (project / "Gemfile.lock").write_text(
                "GIT\n"
                f"  remote: {integration['core_repository']}\n  revision: {integration['core_sha']}\n  ref: {integration['core_sha']}\n"
                "  specs:\n    decoy (1.0.0)\n\n"
                "GIT\n"
                f"  remote: https://github.com/example/wrong.git\n  revision: {wrong_sha}\n  ref: {wrong_sha}\n"
                f"  specs:\n    unaltraweb ({version})\n\n"
                f"DEPENDENCIES\n  unaltraweb (= {version})!\n",
                encoding="utf-8",
            )
            (project / "Makefile").write_text(f"MCP_IMAGE ?= {component_reference('mcp')}\n", encoding="utf-8")

            result = distribution_doctor(project=project)

        finding = next(item for item in result["findings"] if item["code"] == "UW-DIST-PROJECT-GEM-PIN")
        self.assertEqual(finding["severity"], "warning")
        self.assertEqual(finding["actual"]["repository"], "https://github.com/example/wrong.git")
        self.assertEqual(finding["actual"]["lock_repository"], "https://github.com/example/wrong.git")

    def test_project_doctor_accepts_an_exact_one_line_gem_declaration(self) -> None:
        integration = consumer_integration()
        version = integration["core_gem_version"]
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project)
            site_tools.new_web(project, site_profile_value="unaltredocs")
            (project / "Gemfile").write_text(
                f'gem "unaltraweb", "= {version}", git: "{integration["core_repository"]}", ref: "{integration["core_sha"]}"\n',
                encoding="utf-8",
            )

            result = distribution_doctor(project=project)

        finding = next(item for item in result["findings"] if item["code"] == "UW-DIST-PROJECT-GEM-PIN")
        self.assertEqual(finding["severity"], "info", finding)

    def test_consumer_gem_version_matches_actual_immutable_git_contract(self) -> None:
        from scripts.validate_distribution import selected_core_gem_errors
        contract = distribution_contract()
        root = Path(__file__).resolve().parents[1]
        def source(revision):
            result = subprocess.run(["git", "show", revision + ":src/unaltraweb_mcp/component-contract.json"],
                                    cwd=root, check=True, capture_output=True, text=True)
            return json.loads(result.stdout)
        self.assertEqual(selected_core_gem_errors(contract, source(consumer_integration()["core_sha"])), [])
        self.assertTrue(selected_core_gem_errors(contract, source("3332e0b93933f12317e05f1ce8d38ce80046feab")))

    def test_project_doctor_rejects_a_mismatched_bundler_git_ref(self) -> None:
        integration = consumer_integration()
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project)
            site_tools.new_web(project, site_profile_value="unaltredocs")
            lock_path = project / "Gemfile.lock"
            lock_text = lock_path.read_text(encoding="utf-8")
            lock_path.write_text(
                lock_text.replace(f"  ref: {integration['core_sha']}", "  ref: main", 1),
                encoding="utf-8",
            )

            result = distribution_doctor(project=project)

        finding = next(item for item in result["findings"] if item["code"] == "UW-DIST-PROJECT-GEM-PIN")
        self.assertEqual(finding["severity"], "warning")
        self.assertEqual(finding["actual"]["lock_ref"], "main")

    def test_project_doctor_ignores_spoofed_gemfile_pins_in_comments(self) -> None:
        version = distribution_contract()["release"]["version"]
        integration = consumer_integration()
        wrong_sha = "0" * 40
        with tempfile.TemporaryDirectory() as raw_project:
            project = Path(raw_project)
            site_tools.new_web(project, site_profile_value="unaltredocs")
            (project / "Gemfile").write_text(
                "source \"https://rubygems.org\"\n\n"
                "group :jekyll_plugins do\n"
                f"  gem \"unaltraweb\", \"= {version}\",\n"
                f"      # git: \"{integration['core_repository']}\", ref: \"{integration['core_sha']}\"\n"
                "      git: \"https://github.com/example/wrong.git\",\n"
                f"      ref: \"{wrong_sha}\"\n"
                "end\n",
                encoding="utf-8",
            )

            result = distribution_doctor(project=project)

        finding = next(item for item in result["findings"] if item["code"] == "UW-DIST-PROJECT-GEM-PIN")
        self.assertEqual(finding["severity"], "warning")
        self.assertEqual(finding["actual"]["repository"], "https://github.com/example/wrong.git")
        self.assertEqual(finding["actual"]["gemfile_revision"], wrong_sha)

    def test_factory_doctor_enforces_companion_lifecycle_and_capabilities(self) -> None:
        root = Path(__file__).resolve().parents[1]

        result = distribution_doctor(factory=root)
        companion_findings = [item for item in result["findings"] if item.get("component") in {"diavisuals", "vegavisuals"}]

        self.assertTrue(result["ok"], companion_findings)
        codes = {item["code"] for item in companion_findings}
        self.assertIn("UW-DIST-COMPANION-LIFECYCLE", codes)
        self.assertIn("UW-DIST-COMPANION-INSTALL-SPEC", codes)
        self.assertIn("UW-DIST-COMPANION-CAPABILITIES", codes)
        self.assertTrue(all(item["severity"] == "info" for item in companion_findings))

    def test_docker_doctor_only_inspects_local_images(self) -> None:
        root = Path(__file__).resolve().parents[1]
        commands: list[list[str]] = []

        def completed(command, **_kwargs):
            commands.append(command)
            if command[1] == "version":
                return subprocess.CompletedProcess(command, 0, "27.0.0\n", "")
            return subprocess.CompletedProcess(command, 1, "", "No such image")

        with patch("unaltraweb_mcp.distribution.shutil.which", return_value="/usr/bin/docker"), patch(
            "unaltraweb_mcp.distribution.run_process", side_effect=completed
        ):
            result = distribution_doctor(factory=root, check_docker=True)

        self.assertTrue(result["ok"], result["findings"])
        self.assertTrue(result["docker"]["checked"])
        self.assertTrue(any(command[1:3] == ["image", "inspect"] for command in commands))
        self.assertTrue(all("pull" not in command and "build" not in command for command in commands))

    def test_cli_package_inspection_does_not_require_factory(self) -> None:
        with tempfile.TemporaryDirectory(), patch.dict(os.environ, {}, clear=True), patch(
            "unaltraweb_mcp.cli.find_factory_dir", return_value=None
        ):
            output = io.StringIO()
            with redirect_stdout(output):
                returncode = cli.main(["mcp", "list-tools"])
            inventory = json.loads(output.getvalue())
            self.assertEqual(returncode, 0)
            self.assertIn("distribution_doctor", inventory["tools"])

            with self.assertRaisesRegex(SystemExit, "requires the unaltraweb factory checkout"):
                cli.main(["mcp", "prompts"])

    def test_factory_discovery_rejects_an_unrelated_factory_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            unrelated = root / "diavisuals"
            empty = root / "installed-wheel"
            unrelated.mkdir()
            empty.mkdir()
            manifest = unrelated / "mcp-factory.yml"
            manifest.write_text("name: diavisuals\n", encoding="utf-8")

            with patch.dict(os.environ, {"UNALTRAWEB_FACTORY_DIR": str(unrelated)}, clear=True), patch(
                "unaltraweb_mcp.cli.Path.cwd", return_value=unrelated
            ), patch("unaltraweb_mcp.cli.source_root", return_value=empty):
                self.assertIsNone(cli.find_factory_dir())
                manifest.write_text("name: unaltraweb\n", encoding="utf-8")
                self.assertEqual(cli.find_factory_dir(), unrelated.resolve())

    def test_cli_build_site_propagates_failed_ok_status(self) -> None:
        output = io.StringIO()
        with patch("unaltraweb_mcp.cli.factory_dir", return_value=Path("/tmp/factory")), patch(
            "unaltraweb_mcp.cli.tools.build_site",
            return_value={"ok": False, "returncode": 0, "error": "HTML audit failed"},
        ), redirect_stdout(output):
            returncode = cli.main(["--project", "/tmp/site", "mcp", "build-site"])

        self.assertEqual(returncode, 1)
        self.assertFalse(json.loads(output.getvalue())["ok"])

    def test_wheel_contract_inventory_matches_every_cli_mcp_command(self) -> None:
        parser = cli.build_parser()
        top_subparsers = next(action for action in parser._actions if hasattr(action, "choices") and action.choices)
        mcp_parser = top_subparsers.choices["mcp"]
        mcp_subparsers = next(action for action in mcp_parser._actions if hasattr(action, "choices") and action.choices)
        actual = set(mcp_subparsers.choices)
        contract = distribution_contract()["wheel_contract"]

        self.assertEqual(set(top_subparsers.choices), cli.PACKAGE_ONLY_COMMANDS | cli.FACTORY_REQUIRED_COMMANDS | {"mcp"})
        self.assertEqual(set(contract["package_only_commands"]), cli.PACKAGE_ONLY_COMMANDS)
        self.assertEqual(set(contract["factory_required_commands"]), cli.FACTORY_REQUIRED_COMMANDS)
        self.assertEqual(actual, cli.ALL_MCP_COMMANDS)
        self.assertEqual(set(contract["package_only_mcp"]), cli.PACKAGE_ONLY_MCP_COMMANDS)
        self.assertEqual(set(contract["factory_required_mcp"]), cli.FACTORY_REQUIRED_MCP_COMMANDS)
        self.assertEqual(set(contract["package_only_mcp"]) | set(contract["factory_required_mcp"]), actual)

    def test_component_contract_schema_and_semantics_are_enforced(self) -> None:
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "src/unaltraweb_mcp/component-contract.schema.json").read_text(encoding="utf-8"))
        contract = distribution_contract()
        validate_component_contract(contract, schema)
        self.assertEqual(component_contract_semantic_errors(contract), [])
        self.assertIn("release-candidates.json", (root / ".dockerignore").read_text(encoding="utf-8").splitlines())

        extra = copy.deepcopy(contract)
        extra["components"]["wheel"]["unexpected"] = True
        with self.assertRaisesRegex(RuntimeError, "not allowed"):
            validate_component_contract(extra, schema)

        newline_pin = copy.deepcopy(contract)
        newline_pin["consumer_integration"]["core_sha"] += "\n"
        with self.assertRaisesRegex(RuntimeError, "at most 40 characters"):
            validate_component_contract(newline_pin, schema)

        ready = copy.deepcopy(contract)
        ready["components"]["runtime"]["release_status"] = "ready"
        validate_component_contract(ready, schema)

        inconsistent = copy.deepcopy(contract)
        inconsistent["components"]["wheel"]["reference"] = "unaltraweb-mcp==9.9.9"
        self.assertIn("wheel wheel reference does not match its version", component_contract_semantic_errors(inconsistent))

        released_container = copy.deepcopy(contract)
        released_container["components"]["runtime"]["release_status"] = "released"
        self.assertIn(
            "runtime released container reference must use an immutable digest",
            component_contract_semantic_errors(released_container),
        )
        released_container["components"]["runtime"]["reference"] = "ghcr.io/dosquartsdedocs/unaltraweb@sha256:" + "a" * 64
        self.assertNotIn(
            "runtime released container reference must use an immutable digest",
            component_contract_semantic_errors(released_container),
        )
        released_container["components"]["runtime"]["reference"] = "ghcr.io/dosquartsdedocs/unaltraweb@sha256:invalid"
        self.assertIn(
            "runtime container reference does not match its version",
            component_contract_semantic_errors(released_container),
        )
        released_container["components"]["runtime"]["reference"] = (
            "ghcr.io/dosquartsdedocs/unaltraweb@sha256:\nsource=ghcr.io/attacker/runtime@sha256:" + "a" * 64
        )
        self.assertIn(
            "runtime container reference does not match its version",
            component_contract_semantic_errors(released_container),
        )

        released_mcp = copy.deepcopy(contract)
        released_mcp["components"]["mcp"]["release_status"] = "released"
        self.assertIn(
            "mcp release status must remain ready because its publication digest is recorded externally",
            component_contract_semantic_errors(released_mcp),
        )

        ready_companion = copy.deepcopy(contract)
        ready_companion["components"]["diavisuals"]["release_status"] = "ready"
        self.assertIn(
            "diavisuals companion must be released before coordinated publication",
            component_contract_semantic_errors(ready_companion),
        )

        malformed_repository = copy.deepcopy(contract)
        malformed_repository["components"]["runtime"]["image_repository"] += "\n"
        self.assertIn(
            "runtime container must declare a valid image repository",
            component_contract_semantic_errors(malformed_repository),
        )

        inconsistent_consumer = copy.deepcopy(contract)
        inconsistent_consumer["consumer_integration"]["core_repository"] = "https://github.com/example/core.git"
        self.assertIn(
            "consumer integration core repository must match the gem provider",
            component_contract_semantic_errors(inconsistent_consumer),
        )

        inconsistent_pdf = copy.deepcopy(contract)
        inconsistent_pdf["components"]["manual_pdf"]["image_repository"] = "ghcr.io/dosquartsdedocs/other-pdf"
        self.assertIn(
            "consumer integration manual PDF image must match the manual PDF provider",
            component_contract_semantic_errors(inconsistent_pdf),
        )

        invalid_workflow = copy.deepcopy(contract)
        invalid_workflow["consumer_integration"]["site_deploy_workflow"] = "example/core/.github/workflows/site-deploy.yml"
        self.assertIn(
            "consumer integration deploy workflow must belong to the core provider",
            component_contract_semantic_errors(invalid_workflow),
        )

        malformed_values = [
            ("core_sha", "0" * 40, "consumer integration core SHA must be a nonzero full lowercase commit SHA"),
            ("core_sha", contract["consumer_integration"]["core_sha"] + "\n", "consumer integration core SHA must be a nonzero full lowercase commit SHA"),
            ("manual_pdf_image", contract["consumer_integration"]["manual_pdf_image"] + "\n", "consumer integration manual PDF image must match the manual PDF provider"),
            ("vegavisuals_sha", "0" * 40, "consumer integration Vega revision must be a nonzero full lowercase commit SHA"),
            ("vegavisuals_sha", contract["consumer_integration"]["vegavisuals_sha"] + "\n", "consumer integration Vega revision must be a nonzero full lowercase commit SHA"),
        ]
        for field, value, message in malformed_values:
            with self.subTest(field=field, value=value):
                malformed = copy.deepcopy(contract)
                malformed["consumer_integration"][field] = value
                self.assertIn(message, component_contract_semantic_errors(malformed))

    def test_release_pin_classifier_rejects_mutable_channels(self) -> None:
        self.assertTrue(is_mutable_reference("ghcr.io/example/worker:main"))
        self.assertTrue(is_mutable_reference("https://github.com/example/tool.git@refs/heads/main"))
        self.assertTrue(is_mutable_reference("ghcr.io/example/worker"))
        self.assertTrue(is_mutable_reference("registry.example:5000/team/worker"))
        self.assertTrue(is_mutable_reference("registry.example:5000/team/worker:latest"))
        self.assertFalse(is_mutable_reference("ghcr.io/example/worker:0.3.0"))
        self.assertFalse(is_mutable_reference("registry.example:5000/team/worker:0.3.0"))
        self.assertFalse(is_mutable_reference("ghcr.io/example/worker@sha256:" + "a" * 64))
        self.assertTrue(is_mutable_reference("ghcr.io/example/worker@sha256:invalid"))
        self.assertTrue(is_mutable_reference("ghcr.io/example/worker:"))

    def test_distribution_validator_passes_repository_contract(self) -> None:
        root = Path(__file__).resolve().parents[1]
        contract = distribution_contract()
        expected_pending = sorted(
            component_id
            for component_id, component in contract["components"].items()
            if component["release_status"] == "pending"
        )
        expected_unavailable = sorted(
            component_id
            for component_id, component in contract["components"].items()
            if component["release_status"] == "unavailable"
        )
        completed = subprocess.run(
            [sys.executable, str(root / "scripts/validate_distribution.py")],
            cwd=root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        result = json.loads(completed.stdout)
        self.assertTrue(result["ok"])
        if distribution_validator.practice_verifier.publication_errors(contract):
            expected_pending = sorted(set(expected_pending) | {distribution_validator.practice_verifier.COMPONENT})
        self.assertEqual(result["release_ready"], not expected_pending and not expected_unavailable)
        self.assertEqual(result["pending_releases"], expected_pending)
        self.assertEqual(result["unavailable_releases"], expected_unavailable)

    def test_publish_ref_must_match_the_distribution_release(self) -> None:
        contract = distribution_contract()
        contract["wheel_contract"]["factory_required_mcp"].remove("manual-practice-compose")  # Independent legacy version/ref gates.
        release_tag = contract["release"]["tag"]
        candidate_ids = ["gem", "wheel", "runtime", "mcp", "manual_pdf"]
        pending = copy.deepcopy(contract)
        for component_id in candidate_ids:
            pending["components"][component_id]["release_status"] = "pending"

        pending_tag_errors = publish_ref_errors(
            pending,
            ref_type="tag",
            ref_name=release_tag,
            default_branch="main",
            component_ids=["runtime", "mcp"],
        )
        self.assertTrue(any("gem must be release-ready" in error for error in pending_tag_errors))
        self.assertTrue(any("runtime must be release-ready" in error for error in pending_tag_errors))
        self.assertEqual(
            pending_tag_errors[-len(candidate_ids):],
            release_tag_status_errors(pending, ref_type="tag", ref_name=release_tag),
        )
        self.assertEqual(publish_ref_errors(
            contract,
            ref_type="branch",
            ref_name="main",
            default_branch="main",
            component_ids=["runtime"],
        ), [])
        self.assertIn("publish ref must be", publish_ref_errors(
            contract,
            ref_type="tag",
            ref_name="v9.9.9",
            default_branch="main",
            component_ids=["runtime"],
        )[-1])

        released = copy.deepcopy(contract)
        for component_id, component in released["components"].items():
            component["release_status"] = "released"
            if component["kind"] == "container":
                component["reference"] = f"ghcr.io/dosquartsdedocs/{component_id}@sha256:" + "a" * 64
        self.assertEqual(publish_ref_errors(
            released,
            ref_type="tag",
            ref_name=release_tag,
            default_branch="main",
            component_ids=["runtime", "mcp"],
        ), [])

        released["components"]["runtime"]["release_status"] = "unavailable"
        self.assertIn("runtime must be release-ready", publish_ref_errors(
            released,
            ref_type="tag",
            ref_name=release_tag,
            default_branch="main",
            component_ids=["runtime"],
        )[-1])

        ready = copy.deepcopy(contract)
        for component in ready["components"].values():
            component["release_status"] = "ready"
        self.assertEqual(publish_ref_errors(
            ready,
            ref_type="tag",
            ref_name=release_tag,
            default_branch="main",
            component_ids=["runtime", "mcp"],
        ), [])

    def test_release_readiness_tracks_the_immutable_metadata_commit(self) -> None:
        contract = copy.deepcopy(distribution_contract())
        contract["wheel_contract"]["factory_required_mcp"].remove("manual-practice-compose")
        for component_id, component in contract["components"].items():
            component["release_status"] = "ready" if component_id in {"runtime", "mcp"} else "released"
        digest = "a" * 64
        receipt = {
            "schema_version": 1,
            "release": contract["release"]["tag"],
            "source_commit": "",
            "components": {
                component_id: {
                    "reference": f"{contract['components'][component_id]['image_repository']}@sha256:{digest}"
                }
                for component_id in ["runtime", "mcp"]
            },
        }

        with tempfile.TemporaryDirectory() as raw:
            repository = Path(raw)

            def git(*arguments: str) -> str:
                completed = subprocess.run(
                    ["git", *arguments],
                    cwd=repository,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=True,
                )
                return completed.stdout.strip()

            git("init", "--initial-branch=main")
            git("config", "user.name", "Release Test")
            git("config", "user.email", "release@example.invalid")
            git("config", "commit.gpgsign", "false")
            git("config", "core.hooksPath", "/dev/null")
            (repository / "source.txt").write_text("release source\n", encoding="utf-8")
            git("add", "source.txt")
            git("commit", "-m", "Prepare release source")
            receipt["source_commit"] = git("rev-parse", "HEAD")
            (repository / "release-candidates.json").write_text(json.dumps(receipt), encoding="utf-8")
            git("add", "release-candidates.json")
            git("commit", "-m", "Record release candidates")
            git("update-ref", "refs/remotes/origin/main", "HEAD")

            environment = {
                "GITHUB_REF_TYPE": "tag",
                "GITHUB_REF_NAME": contract["release"]["tag"],
                "GITHUB_DEFAULT_BRANCH": "main",
            }
            argument_sets = [
                ["--require-release-ready"],
                [
                    "--validate-publish-ref",
                    "--components",
                    "runtime,mcp",
                ],
            ]

            def run_validator(arguments: list[str]) -> tuple[int, dict]:
                output = io.StringIO()
                with patch.object(distribution_validator, "ROOT", repository), patch.object(
                    distribution_validator, "validate", return_value=[]
                ), patch.object(
                    distribution_validator, "distribution_contract", return_value=contract
                ), patch.dict(os.environ, environment), redirect_stdout(output):
                    returncode = distribution_validator.main(arguments)
                return returncode, json.loads(output.getvalue())

            for arguments in argument_sets:
                with self.subTest(state="metadata", arguments=arguments):
                    returncode, result = run_validator(arguments)
                    self.assertEqual(returncode, 0, result)
                    self.assertTrue(result["ok"])
                    self.assertTrue(result["release_ready"])

            (repository / "README.md").write_text("post-release maintenance\n", encoding="utf-8")
            git("add", "README.md")
            git("commit", "-m", "Continue development")
            expected_errors = [
                "release candidate receipt source_commit must be the parent of the release metadata commit",
                "release metadata commit may change only release-candidates.json",
            ]
            for arguments in argument_sets:
                with self.subTest(state="post-release", arguments=arguments):
                    returncode, result = run_validator(arguments)
                    self.assertEqual(returncode, 2, result)
                    self.assertFalse(result["ok"])
                    self.assertFalse(result["release_ready"])
                    self.assertEqual(result["errors"], expected_errors)

    def test_practice_publication_declares_private_runtime_without_installing_it(self) -> None:
        contract = distribution_contract()
        accepted = copy.deepcopy(contract)
        contract["components"].pop(distribution_validator.practice_verifier.COMPONENT, None)
        arguments = dict(ref_type="branch", ref_name="main", default_branch="main", component_ids=["gem", "wheel", "runtime", "mcp"])
        self.assertTrue(any("incomplete" in error for error in publish_ref_errors(contract, **arguments)))
        self.assertEqual(component_contract_semantic_errors(accepted), [])
        with patch("unaltraweb_mcp.practice_verifier.call", side_effect=AssertionError("No private execution in public CI")):
            self.assertEqual(publish_ref_errors(accepted, **arguments), [])
        accepted["components"][distribution_validator.practice_verifier.COMPONENT]["release_status"] = "pending"
        self.assertTrue(publish_ref_errors(accepted, **arguments))

    def test_release_candidate_receipt_binds_ready_components_to_parent_commit(self) -> None:
        contract = distribution_contract()
        for component in contract["components"].values():
            if component["release_status"] == "pending":
                component["release_status"] = "ready"
        version = contract["release"]["version"]
        source_commit = "a" * 40
        digest = "b" * 64
        receipt = {
            "schema_version": 1,
            "release": contract["release"]["tag"],
            "source_commit": source_commit,
            "components": {
                "gem": {"artifact": f"unaltraweb-{version}.gem", "sha256": digest},
                "wheel": {"artifact": f"unaltraweb_mcp-{version}-py3-none-any.whl", "sha256": digest},
                "runtime": {"reference": f"ghcr.io/dosquartsdedocs/unaltraweb@sha256:{digest}"},
                "mcp": {"reference": f"ghcr.io/dosquartsdedocs/unaltraweb-mcp@sha256:{digest}"},
            },
        }
        if contract["components"]["manual_pdf"]["release_status"] == "ready":
            receipt["components"]["manual_pdf"] = {
                "reference": f"ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:{digest}"
            }

        self.assertEqual(release_candidate_receipt_errors(
            contract,
            receipt,
            parent_commit=source_commit,
            changed_paths=["release-candidates.json"],
        ), [])

        mutable = copy.deepcopy(receipt)
        mutable["components"]["mcp"]["reference"] = "ghcr.io/dosquartsdedocs/unaltraweb-mcp:sha-candidate"
        self.assertIn(
            "mcp candidate reference must use an immutable digest from ghcr.io/dosquartsdedocs/unaltraweb-mcp",
            release_candidate_receipt_errors(contract, mutable),
        )
        wrong_repository = copy.deepcopy(receipt)
        wrong_repository["components"]["runtime"]["reference"] = f"ghcr.io/attacker/runtime@sha256:{digest}"
        self.assertIn(
            "runtime candidate reference must use an immutable digest from ghcr.io/dosquartsdedocs/unaltraweb",
            release_candidate_receipt_errors(contract, wrong_repository),
        )
        injected = copy.deepcopy(receipt)
        injected["components"]["runtime"]["reference"] = (
            f"ghcr.io/dosquartsdedocs/unaltraweb\nversion=9.9.9@sha256:{digest}"
        )
        self.assertIn(
            "runtime candidate reference must use an immutable digest from ghcr.io/dosquartsdedocs/unaltraweb",
            release_candidate_receipt_errors(contract, injected),
        )
        swapped_package = copy.deepcopy(receipt)
        swapped_package["components"]["gem"]["artifact"] = f"unaltraweb_mcp-{version}-py3-none-any.whl"
        self.assertIn(
            f"gem candidate artifact must be unaltraweb-{version}.gem",
            release_candidate_receipt_errors(contract, swapped_package),
        )
        self.assertIn(
            "release candidate receipt source_commit must be the parent of the release metadata commit",
            release_candidate_receipt_errors(contract, receipt, parent_commit="c" * 40),
        )
        self.assertIn(
            "release metadata commit may change only release-candidates.json",
            release_candidate_receipt_errors(contract, receipt, changed_paths=["README.md", "release-candidates.json"]),
        )
        self.assertIn(
            "release candidate source commit must belong to the default branch",
            release_candidate_receipt_errors(contract, receipt, default_branch_ancestor=False),
        )

    def test_release_candidate_receipt_fails_closed_without_default_branch(self) -> None:
        contract = distribution_contract()
        contract["components"]["runtime"]["release_status"] = "ready"
        digest = "b" * 64
        receipt = {
            "schema_version": 1,
            "release": contract["release"]["tag"],
            "source_commit": "a" * 40,
            "components": {
                "runtime": {"reference": f"ghcr.io/dosquartsdedocs/unaltraweb@sha256:{digest}"},
            },
        }
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "release-candidates.json").write_text(json.dumps(receipt), encoding="utf-8")
            commands = [
                subprocess.CompletedProcess([], 0, stdout="a" * 40 + "\n", stderr=""),
                subprocess.CompletedProcess([], 0, stdout="release-candidates.json\n", stderr=""),
                subprocess.CompletedProcess([], 1, stdout="", stderr="missing origin HEAD"),
            ]
            with patch.dict(os.environ, {"GITHUB_DEFAULT_BRANCH": ""}), patch(
                "scripts.validate_distribution.subprocess.run",
                side_effect=commands,
            ):
                errors = load_release_candidate_receipt_errors(root, contract)

        self.assertEqual(errors, ["could not determine the default branch for release candidate ancestry validation"])

    def test_gemspec_packages_contract_schema_and_requires_bundler_four_ruby(self) -> None:
        root = Path(__file__).resolve().parents[1]
        gemspec = (root / "unaltraweb.gemspec").read_text(encoding="utf-8")
        self.assertIn('spec.required_ruby_version = ">= 3.2"', gemspec)
        self.assertIn('File.exist?(File.join(repo_root, ".git"))', gemspec)
        self.assertGreaterEqual(gemspec.count('"src/unaltraweb_mcp/component-contract.schema.json"'), 2)


if __name__ == "__main__":
    unittest.main()
