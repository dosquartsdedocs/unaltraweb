#!/usr/bin/env python3
"""Build and exercise a clean, factory-free unaltraweb-mcp wheel install."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def subprocess_environment(env: dict[str, str] | None = None) -> dict[str, str]:
    if env is not None:
        return env
    baseline = os.environ.copy()
    baseline.pop("PYTHONPATH", None)
    return baseline


def run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None, expected: int = 0) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, cwd=cwd, env=subprocess_environment(env), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if completed.returncode != expected:
        raise RuntimeError(
            f"Command returned {completed.returncode}, expected {expected}: {' '.join(command)}\n{completed.stdout}\n{completed.stderr}"
        )
    return completed


def source_copy_ignore(directory: str, names: list[str]) -> set[str]:
    ignored = shutil.ignore_patterns(
        ".git",
        ".venv",
        ".cache",
        ".jekyll-cache",
        "build",
        "dist",
        "*.egg-info",
        "_site",
        "tmp",
        "__pycache__",
        "*.pyc",
    )(directory, names)
    if Path(directory) == ROOT and (ROOT / "sandbox").is_dir():
        ignored.add("sandbox")
    return ignored


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="unaltraweb-wheel-") as raw_temp:
        temp = Path(raw_temp)
        source = temp / "source"
        shutil.copytree(
            ROOT,
            source,
            ignore=source_copy_ignore,
        )
        wheel_dir = temp / "dist"
        wheel_dir.mkdir()
        env = subprocess_environment()
        env["PIP_NO_INDEX"] = "1"
        run(
            [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "--wheel-dir", str(wheel_dir)],
            cwd=source,
            env=env,
        )
        wheels = list(wheel_dir.glob("unaltraweb_mcp-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"Expected one wheel, found: {wheels}")
        with zipfile.ZipFile(wheels[0]) as archive:
            names = archive.namelist()
            expected_modules = {path.name: path.read_bytes() for path in (ROOT / "src/unaltraweb_mcp").iterdir()
                                if path.is_file() and path.suffix in {".py", ".json"}}
            installed_modules = {Path(name).name: archive.read(name) for name in names
                                 if Path(name).parent.as_posix() == "unaltraweb_mcp" and Path(name).suffix in {".py", ".json"}}
            if installed_modules != expected_modules:
                raise RuntimeError("Wheel contains missing, stale or foreign package modules")
            launcher_prefix = f"{wheels[0].name.split('-')[0]}-{wheels[0].name.split('-')[1]}.data/data/share/unaltraweb-launcher/"
            launcher_files = {
                "Makefile": "packaging/launcher/Makefile",
                "mcp-factory.yml": "mcp-factory.yml",
                **{f"scripts/{name}.sh": f"scripts/{name}.sh" for name in (
                    "unaltraweb-mcp-bootstrap", "unaltraweb-mcp-project-id",
                    "unaltraweb-mcp-cleanup", "unaltraweb-docker-mount",
                )},
            }
            actual_launcher = {name.removeprefix(launcher_prefix) for name in names if name.startswith(launcher_prefix)}
            if actual_launcher != set(launcher_files):
                raise RuntimeError(f"Wheel launcher closure mismatch: {actual_launcher}")
            for installed_path, source_path in launcher_files.items():
                if archive.read(launcher_prefix + installed_path) != (ROOT / source_path).read_bytes():
                    raise RuntimeError(f"Wheel launcher asset differs from source: {installed_path}")
            for name in ("component-contract.json", "practice-verifier-runtime.json"):
                if archive.read("unaltraweb_mcp/" + name) != (ROOT / "src/unaltraweb_mcp" / name).read_bytes():
                    raise RuntimeError(f"Wheel dependency declaration differs from source: {name}")
            if any(name.startswith(("veure_qgis_mcp/", "unaltracaptura_annotations/")) for name in names):
                raise RuntimeError("Private QGIS implementation leaked into the public wheel")
        forbidden_roots = {"docs", "scripts", "_layouts", "_includes", "_sass"}
        leaked = []
        for name in names:
            parts = Path(name).parts
            if not parts or parts[0] != "unaltraweb_mcp":
                continue
            package_parts = parts[1:]
            if package_parts and (package_parts[0] in forbidden_roots or package_parts[0] in {"mcp-factory.yml", "Dockerfile", "Makefile"}):
                leaked.append(name)
        if leaked:
            raise RuntimeError(f"Factory assets leaked into wheel: {leaked}")
        required = [
            "unaltraweb_mcp/calibre_import.py",
            "unaltraweb_mcp/bundler_runtime.py",
            "unaltraweb_mcp/artifact_imports.py",
            "unaltraweb_mcp/artifact_handoff_v1.py",
            "unaltraweb_mcp/artifact-handoff-v1.schema.json",
            "unaltraweb_mcp/letter_bundle.py",
            "unaltraweb_mcp/pdf_probe.py",
            "unaltraweb_mcp/component-contract.json",
            "unaltraweb_mcp/component-contract.schema.json",
            "unaltraweb_mcp/manual_pdf_preview.py",
            "unaltraweb_mcp/manual_release.py",
            "unaltraweb_mcp/editorial.py",
            "unaltraweb_mcp/editorial_sources.py",
            "unaltraweb_mcp/image_backgrounds.py",
            "unaltraweb_mcp/image_probe.py",
            "unaltraweb_mcp/source_checks.py",
            "unaltraweb_mcp/source-check-policy-v1.schema.json",
            "unaltraweb_mcp/input_preparation.py",
            "unaltraweb_mcp/input-preparation-v1.schema.json",
            "unaltraweb_mcp/artifact_publication.py",
            "unaltraweb_mcp/artifact_attempts.py",
            "unaltraweb_mcp/retained_intake.py",
            "unaltraweb_mcp/original_archive.py",
            "unaltraweb_mcp/original-private-archive-v1.schema.json",
            "unaltraweb_mcp/retained-private-intake-v1.schema.json",
            "unaltraweb_mcp/artifact_transports.py",
            "unaltraweb_mcp/manual_pdf_artifact.py",
            "unaltraweb_mcp/manual_downloads.py",
            "unaltraweb_mcp/practice-artifact-storage-v1.schema.json",
            "unaltraweb_mcp/practice-artifact-storage-v2.schema.json",
            "unaltraweb_mcp/practice-artifact-storage-v3.schema.json",
            "unaltraweb_mcp/practice-artifact-storage-v4.schema.json",
            "unaltraweb_mcp/observed-manual-pdf-v1.schema.json",
            "unaltraweb_mcp/product-publication-v1.schema.json",
            "unaltraweb_mcp/publication-policy-v1.schema.json",
            "unaltraweb_mcp/scaffolds/common/.unaltraweb/practice-artifacts.json",
            "unaltraweb_mcp/practice-edition-v2.schema.json",
            "unaltraweb_mcp/scaffolds/common/.unaltraweb/input-preparation.json",
            "unaltraweb_mcp/candidate_storage.py",
            "unaltraweb_mcp/artifact-storage-v1.schema.json",
            "unaltraweb_mcp/scaffolds/common/.unaltraweb/artifact-storage.json",
            "unaltraweb_mcp/practice_verifier.py",
            "unaltraweb_mcp/practice-verifier-runtime.json",
            "unaltraweb_mcp/scaffolds/common/AGENTS.md.tmpl",
            "unaltraweb_mcp/scaffolds/common/Makefile.tmpl",
            "unaltraweb_mcp/scaffolds/common/README.md.tmpl",
            "unaltraweb_mcp/scaffolds/common/.gitignore.tmpl",
            "unaltraweb_mcp/scaffolds/common/.unaltraweb/docker-mount.sh",
            "unaltraweb_mcp/scaffolds/common/root.html.tmpl",
            "unaltraweb_mcp/scaffolds/profiles/unaltremanual/computations.yml.tmpl",
            "unaltraweb_mcp/scaffolds/profiles/unaltremanual/_bibliography/manual.bib",
            "unaltraweb_mcp/scaffolds/profiles/unaltreprojecte/_bibliography/papers.bib",
            "unaltraweb_mcp/scaffolds/profiles/unaltreselfie/_bibliography/papers.bib",
            "unaltraweb_mcp/scaffolds/common/.github/CONTRIBUTING.md",
            "unaltraweb_mcp/scaffolds/common/.github/dependabot.yml.tmpl",
            "unaltraweb_mcp/scaffolds/common/.github/pull_request_template.md",
            "unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl",
            "unaltraweb_mcp/scaffolds/common/.github/workflows/source-checks.yml.tmpl",
        ]
        missing = [name for name in required if name not in names]
        if missing:
            raise RuntimeError(f"Wheel is missing modular package assets: {missing}")
        if "unaltraweb_mcp/scaffolds/common/.gitignore" in names:
            raise RuntimeError("Wheel contains the retired static common .gitignore")

        environment = temp / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / "bin/python"
        cli = environment / "bin/unaltraweb-mcp"
        run([str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])], cwd=temp, env=env)
        source_cli = environment / "bin/unaltraweb-source-checks"
        source_help = run([str(source_cli), "--help"], cwd=temp).stdout
        if "--base-sha" not in source_help or "--reports" not in source_help:
            raise RuntimeError("Installed source-CI entrypoint is missing its bounded interface")
        preparation_help = run([str(environment / "bin/unaltraweb-prepare-inputs"), "--help"], cwd=temp).stdout
        if "--sha256" not in preparation_help or "--fetch" not in preparation_help:
            raise RuntimeError("Installed early-preparation CLI is missing its explicit hash/fetch interface")
        artifacts_help = run([str(environment / "bin/unaltraweb-practice-artifacts"), "--help"], cwd=temp).stdout
        if "--artifact" not in artifacts_help or "--manifest-sha256" not in artifacts_help or "inspect-attempt" not in artifacts_help or "--attempt-sha256" not in artifacts_help:
            raise RuntimeError("Installed per-artifact publication CLI is missing its bounded interface")
        run([str(python), "-I", "-B", "-c",
             "import json; from importlib.resources import files; "
             "from unaltraweb_mcp import artifact_publication as a; "
             "from unaltraweb_mcp.cli import find_factory_dir; "
             "assert find_factory_dir() is None; "
             "root=files('unaltraweb_mcp'); "
             "s=json.loads(root.joinpath('practice-artifact-storage-v4.schema.json').read_text()); "
             "assert set(s['properties']['artifacts']['additionalProperties']['properties']['source_kind']['enum']) "
             "== {'practice-edition-v1', *a.MANUAL_SOURCES}; "
             "o=json.loads(root.joinpath('observed-manual-pdf-v1.schema.json').read_text()); "
             "assert o['properties']['build_commit']=={'const':None}; "
              "assert o['properties']['build_receipt']=={'const':None}"], cwd=temp)
        run([str(python), "-I", "-B", "-c",
             "from pathlib import Path\n"
             "from unittest.mock import patch\n"
             "from unaltraweb_mcp import manual_downloads as downloads\n"
             "for layout in ('scoped-files-v1', 'unknown', '', None, False, ['files-v1']):\n"
             "    prepared={'manifest':{'native':{'format':'unaltraweb-manual-pdf-v1'}},"
             "'publication':{'delivery_layout':layout}}\n"
             "    with patch.object(downloads.h, 'Workspace', side_effect=AssertionError('No receipt read')):\n"
             "        try:\n"
             "            downloads.site_entry(Path.cwd(), prepared, 'absent.json', '0'*64)\n"
             "        except ValueError as exc:\n"
             "            assert 'Unsupported manual receipt delivery layout' in str(exc), str(exc)\n"
             "        else:\n"
             "            raise AssertionError('Unsupported layout admitted by installed wheel')\n"], cwd=temp)
        run([str(python), "-I", "-B", "-c",
             "import json; from importlib.resources import files; "
             "from unaltraweb_mcp import original_archive as a; "
             "s=json.loads(files('unaltraweb_mcp').joinpath('original-private-archive-v1.schema.json').read_text()); "
             "assert s['properties']['delivery_path']=={'type':'string','minLength':1,'maxLength':512}; "
             "r={'archive':{'path':'source/original.zip'},'delivery_path':'dades/edition/alumnat/original.zip'}; "
             "assert a.delivery_path(r)==r['delivery_path']; "
             "assert a.delivery_path({'archive':r['archive']})=='original.zip'"], cwd=temp)
        intake_help = run([str(environment / "bin/unaltraweb-retained-intake"), "--help"], cwd=temp).stdout
        if "--expected-plan-sha256" not in intake_help or "snapshot" not in intake_help:
            raise RuntimeError("Installed private retained-intake CLI is missing its local reviewed-plan interface")
        archive_help = run([str(environment / "bin/unaltraweb-original-archive"), "--help"], cwd=temp).stdout
        if "--expected-plan-sha256" not in archive_help or "snapshot" not in archive_help:
            raise RuntimeError("Installed original-private-archive CLI is missing its explicit local admission interface")
        storage_cli = environment / "bin/unaltraweb-candidate-storage"
        storage_default = json.loads(run([str(storage_cli), "plan", "--project", str(temp)], cwd=temp).stdout)
        if storage_default["transport"] != "github-actions" or storage_default["retention_days"] != 14:
            raise RuntimeError("Factory-free storage default requires an unintended S3 dependency")
        docker_cli = environment / "bin/unaltraweb-mcp-docker"
        launcher = Path(run([str(docker_cli), "path"], cwd=temp).stdout.strip())
        if launcher != environment / "share/unaltraweb-launcher":
            raise RuntimeError(f"Launcher did not resolve its installed wheel data: {launcher}")
        if run([str(docker_cli), "manifest"], cwd=temp).stdout != (ROOT / "mcp-factory.yml").read_text(encoding="utf-8"):
            raise RuntimeError("Installed native manifest drifted from discovery contract")
        no_consumer_env = {key: value for key, value in env.items() if key not in {"MCP_CONSUMER_WORKSPACE", "UNALTRAWEB_PROJECT"}}
        refused = run([str(docker_cli), "serve"], cwd=temp, env=no_consumer_env, expected=2)
        if "requires --project" not in refused.stderr:
            raise RuntimeError("Installed launcher accepted an implicit consumer")
        fake_bin = temp / "fake-bin"
        fake_bin.mkdir()
        fake_docker = fake_bin / "docker"
        fake_docker.write_text("#!/bin/sh\n[ \"$1 $2\" = 'image inspect' ] || exit 99\n[ \"$5\" = \"$EXPECTED_IMAGE\" ] || exit 98\nprintf 'sha256:1111111111111111111111111111111111111111111111111111111111111111\\n'\n", encoding="utf-8")
        fake_docker.chmod(0o755)
        expected_image = json.loads((ROOT / "src/unaltraweb_mcp/component-contract.json").read_text())["components"]["mcp"]["reference"]
        launcher_env = {**no_consumer_env, "PATH": f"{fake_bin}:{env['PATH']}", "EXPECTED_IMAGE": expected_image}
        launcher_env.pop("UNALTRAWEB_MCP_IMAGE", None)
        launcher_env.pop("MCP_RELEASE_IMAGE", None)
        prepared_image = run([str(docker_cli), "prepare"], cwd=temp, env=launcher_env).stdout.strip()
        if prepared_image != "sha256:" + "1" * 64:
            raise RuntimeError("Installed preparation did not use the packaged bootstrap")
        run(["make", "--silent", "--no-print-directory", "-C", str(launcher), "mcp-build"], cwd=temp, env=launcher_env)
        run([str(docker_cli), "prepare", "--image", "explicit:override"], cwd=temp,
            env={**launcher_env, "EXPECTED_IMAGE": "explicit:override", "UNALTRAWEB_MCP_IMAGE": "environment:override"})
        run([str(docker_cli), "prepare"], cwd=temp,
            env={**launcher_env, "EXPECTED_IMAGE": "environment:override", "UNALTRAWEB_MCP_IMAGE": "environment:override"})
        version = run([str(cli), "version"], cwd=temp).stdout.strip()
        doctor = json.loads(run([str(cli), "doctor"], cwd=temp).stdout)
        if not doctor["ok"] or doctor["mode"] != "wheel" or not doctor["limited"]:
            raise RuntimeError(f"Unexpected clean wheel doctor result: {doctor}")

        contract = json.loads((ROOT / "src/unaltraweb_mcp/component-contract.json").read_text(encoding="utf-8"))
        integration = contract["consumer_integration"]
        profiles = {
            "unaltreselfie": ("Personal academic or professional site.", "`_posts/` and `_news/`"),
            "unaltreprojecte": ("Research project, group, infrastructure, or output site.", "`_data/team.yml`"),
            "unaltremanual": ("Book-like manual, course, or teaching site.", "`_chapters/<lang>/`"),
            "unaltredocs": ("Technical or operational documentation portal.", "`_documentation/<lang>/`"),
        }
        sites: dict[str, Path] = {}
        for profile, (description, profile_path) in profiles.items():
            profile_site = temp / f"site-{profile}"
            created = json.loads(run([
                str(cli), "--project", str(profile_site), "new-web", "--site-profile", profile,
                "--title", f"Wheel {profile}",
            ], cwd=temp).stdout)
            if not created["ok"]:
                raise RuntimeError(f"new-web failed for {profile} from clean wheel: {created}")
            source_policy = json.loads((profile_site / ".unaltraweb/source-checks.json").read_bytes())
            if source_policy["profile"] != profile:
                raise RuntimeError("Source-CI policy did not declare the generated profile")
            if not (profile_site / ".github/workflows/source-checks.yml").is_file():
                raise RuntimeError("Source-CI workflow control is missing")
            readme = (profile_site / "README.md").read_text(encoding="utf-8")
            agents = (profile_site / "AGENTS.md").read_text(encoding="utf-8")
            collaboration = (profile_site / ".github/CONTRIBUTING.md").read_text(encoding="utf-8")
            dependabot = (profile_site / ".github/dependabot.yml").read_text(encoding="utf-8")
            pr_template = (profile_site / ".github/pull_request_template.md").read_text(encoding="utf-8")
            if not readme.startswith("# GitHub Web Editing Workflow\n"):
                raise RuntimeError(f"generated {profile} README is not editor-first")
            required_guidance = [
                f"**`{profile}`** profile: {description}",
                f"## Editable Content For `{profile}`",
                profile_path,
                "only one active editing session per repository",
                "Never edit or commit directly to `main`",
                "Draft pull request",
                "Starts the deploy workflow manually",
            ]
            missing_guidance = [value for value in required_guidance if value not in readme]
            if missing_guidance:
                raise RuntimeError(f"generated {profile} README is missing guidance: {missing_guidance}")
            if f"Wheel {profile}" in readme:
                raise RuntimeError(f"generated {profile} README interpolated the user-controlled title")
            if any(f"`{known_profile}`" not in readme for known_profile in profiles):
                raise RuntimeError(f"generated {profile} README does not explain all profiles")
            if "correctly named short-lived branch" not in pr_template or "Required local checks and renders pass" not in pr_template:
                raise RuntimeError(f"generated {profile} pull request template lacks coordination checks")
            agent_markers = [
                "read-only checkout preflight",
                "primary mutable checkout",
                "process-held cooperative lease",
                "`exec` wrapper",
                "one active editing session per repository",
                "one top-level MCP",
                "declared dependency closure",
                "`MCP_CONSUMER_WORKSPACE`",
            ]
            if any(value not in agents for value in agent_markers):
                raise RuntimeError(f"generated {profile} agent contract lacks single-checkout guidance")
            collaboration_markers = [
                "content/<issue>-<slug>",
                "reference/<issue>-<slug>",
                "figure/<provider>/<issue>-<slug>",
                "fix/<issue>-<slug>",
                "feat/<issue>-<slug>",
                "docs/<issue>-<slug>",
                "chore/<issue>-<slug>",
                "format/<issue>-<slug>",
                "integration/<provider>/<issue>-<slug>",
                "A maintainer must accept an exact reservation",
                "not broad directories or globs",
                "one active editing session per repository",
                "primary mutable checkout",
                "read-only checkout preflight",
                "process-held cooperative lease",
                "`exec` wrapper",
                "Never create, switch to, move, prune, repair, or remove Git worktrees implicitly",
                "one top-level MCP",
                "declared dependency closure",
                "`MCP_CONSUMER_WORKSPACE`",
                "factory `build`, `check`, and `smoke` operations",
                "one atomic bundle",
                "source, every local data/input file, output, caption-bearing content reference",
                "immutable release, full commit SHA, or image digest",
                "Draft pull request after the first coherent change",
                "delete the local and remote task branch",
                "retain the primary checkout",
            ]
            if any(value not in collaboration for value in collaboration_markers):
                raise RuntimeError(f"generated {profile} collaboration contract is incomplete")
            if "dependency-name: unaltraweb" not in dependabot or f"dependency-name: {integration['site_deploy_workflow']}" not in dependabot:
                raise RuntimeError(f"generated {profile} Dependabot policy permits partial integration updates")
            combined_guidance = readme + collaboration + pr_template + agents
            obsolete_guidance = [
                "dedicated Git worktree",
                "Never share a mutable checkout",
                "remove the worktree",
                "one active editor per file",
                "no other active editor",
            ]
            if any(value in combined_guidance for value in obsolete_guidance):
                raise RuntimeError(f"generated {profile} guidance retains obsolete worktree coordination")
            forbidden = ["${{", "secrets.", "GITHUB_TOKEN", "id-token:", "contents: write", "on:\n  push:"]
            if any(value in combined_guidance for value in forbidden):
                raise RuntimeError(f"generated {profile} editor guidance exposes workflow or secret internals")
            auto_publish = ["publishes automatically", "deploys automatically", "automatic deployment"]
            if any(value in combined_guidance.lower() for value in auto_publish):
                raise RuntimeError(f"generated {profile} editor guidance implies automatic publication")
            if profile == "unaltremanual":
                manual_markers = [
                    "`latest` is a manual-only deployment",
                    "Pushing or merging to `main` does not publish the manual",
                    "are generated for deployment and are not versioned",
                    "`vYYYY.MM(.N)`",
                    "Release checks reject `legacy/` or `sandbox/`",
                ]
                if any(value not in readme for value in manual_markers):
                    raise RuntimeError("generated unaltremanual README lacks release-channel guidance")
            elif "## unaltremanual Publishing Channels" in readme:
                raise RuntimeError(f"generated {profile} README contains unaltremanual-only release guidance")
            ignore_lines = (profile_site / ".gitignore").read_text(encoding="utf-8").splitlines()
            expects_manual_outputs = profile == "unaltremanual"
            if ("/assets/pdf/manual-en.pdf" in ignore_lines) != expects_manual_outputs or ("/assets/img/manual-cover-en.png" in ignore_lines) != expects_manual_outputs:
                raise RuntimeError(f"generated {profile} .gitignore has incorrect manual output scope")
            if "*.pdf" in ignore_lines or "*.png" in ignore_lines:
                raise RuntimeError(f"generated {profile} .gitignore ignores arbitrary publication assets")
            gemfile = (profile_site / "Gemfile").read_text(encoding="utf-8")
            lockfile = (profile_site / "Gemfile.lock").read_text(encoding="utf-8")
            makefile = (profile_site / "Makefile").read_text(encoding="utf-8")
            deploy = (profile_site / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
            if f'git: "{integration["core_repository"]}"' not in gemfile or f'ref: "{integration["core_sha"]}"' not in gemfile:
                raise RuntimeError(f"generated {profile} Gemfile does not use the reviewed core revision")
            if f'revision: {integration["core_sha"]}' not in lockfile:
                raise RuntimeError(f"generated {profile} lockfile does not use the reviewed core revision")
            if f'uses: {integration["site_deploy_workflow"]}@{integration["site_deploy_workflow_sha"]}' not in deploy:
                raise RuntimeError(f"generated {profile} deploy caller does not use the reviewed core revision")
            if f'manual-pdf-image: "{integration["manual_pdf_image"]}"' not in deploy:
                raise RuntimeError(f"generated {profile} deploy caller does not use the reviewed PDF image")
            makefile_markers = [
                f"MANUAL_PDF_IMAGE ?= {integration['manual_pdf_image']}",
                "manual-pdf-preview-prepare: runtime-image",
                "manual-pdf-preview-clean: runtime-image",
                "build: manual-pdf-preview-prepare",
                "serve: manual-pdf-preview-prepare",
                "test: manual-pdf-preview-prepare",
            ]
            if any(value not in makefile for value in makefile_markers):
                raise RuntimeError(f"generated {profile} Makefile lacks managed manual PDF preview staging")
            if f'vegavisuals-sha: "{integration["vegavisuals_sha"]}"' not in deploy:
                raise RuntimeError(f"generated {profile} deploy caller does not use the reviewed Vega renderer")
            manifest = json.loads((profile_site / ".unaltraweb/scaffold.json").read_text(encoding="utf-8"))
            expected_managed = {
                ".gitignore",
                ".unaltraweb/docker-mount.sh",
                ".github/CONTRIBUTING.md",
                ".github/dependabot.yml",
                "Makefile",
                "Gemfile",
                "Gemfile.lock",
                ".github/pull_request_template.md",
                ".github/workflows/deploy.yml",
                ".github/workflows/source-checks.yml",
            }
            if set(manifest["files"]) != expected_managed:
                raise RuntimeError(f"generated {profile} scaffold baseline is incomplete: {manifest['files']}")
            sites[profile] = profile_site
            checked = json.loads(run([str(cli), "--project", str(profile_site), "mcp", "prose-check"], cwd=temp).stdout)
            if not checked["ok"] or checked["profile"] != profile:
                raise RuntimeError(f"Package-only editorial check failed for {profile}: {checked}")

        site = sites["unaltredocs"]
        if not (site / ".unaltraweb/scaffold.json").is_file():
            raise RuntimeError("new-web did not install the package scaffold baseline")

        manual_site = temp / "manual-site"
        manual_created = json.loads(run([str(cli), "--project", str(manual_site), "new-web", "--site-profile", "unaltremanual"], cwd=temp).stdout)
        if not manual_created["ok"]:
            raise RuntimeError(f"manual new-web failed from clean wheel: {manual_created}")
        for required_path in [
            "AGENTS.md",
            "README.md",
            "_pages/index.html",
            "_chapters/en/.gitkeep",
            "assets/quarto/.gitkeep",
            "assets/img/generated/.gitkeep",
        ]:
            if not (manual_site / required_path).is_file():
                raise RuntimeError(f"manual new-web did not create {required_path}")
        computation_config = (manual_site / ".unaltraweb/computations.yml").read_text(encoding="utf-8")
        for component_id in ["compute_python", "compute_r"]:
            if contract["components"][component_id]["reference"] not in computation_config:
                raise RuntimeError(f"new-web did not select the {component_id} worker from the component contract")
        manual_doctor = json.loads(run([str(cli), "doctor", "--project", str(manual_site)], cwd=temp).stdout)
        if not {"compute_python", "compute_r"}.issubset(manual_doctor["selected_components"]):
            raise RuntimeError(f"manual project doctor did not select both computation workers: {manual_doctor}")
        detected = json.loads(run([str(cli), "--project", str(site), "mcp", "detect-site"], cwd=temp).stdout)
        if not detected["is_unaltraweb_site"]:
            raise RuntimeError(f"package-only inspection failed from clean wheel: {detected}")
        backgrounds = json.loads(run([str(cli), "--project", str(site), "mcp", "image-background-check"], cwd=temp).stdout)
        if not backgrounds["ok"] or not backgrounds["read_only"]:
            raise RuntimeError(f"Factory-free background inspection failed: {backgrounds}")
        project_doctor = json.loads(run([str(cli), "doctor", "--project", str(site)], cwd=temp).stdout)
        if not project_doctor["ok"] or project_doctor["project"]["profile"] != "unaltredocs":
            raise RuntimeError(f"project doctor failed from clean wheel: {project_doctor}")
        site_doctor = json.loads(run([str(cli), "--project", str(site), "mcp", "site-doctor"], cwd=temp).stdout)
        if not site_doctor["ok"] or not site_doctor["offline"]:
            raise RuntimeError(f"site doctor failed from clean wheel: {site_doctor}")
        source = json.loads(run([str(cli), "--project", str(site), "mcp", "site-source-read", "--path", "_pages/en/index.md"], cwd=temp).stdout)
        source_dry_run = json.loads(run([
            str(cli), "--project", str(site), "mcp", "site-source-write",
            "--path", "_pages/en/index.md", "--content", source["content"] + "\nWheel source test.\n",
            "--expected-sha256", source["sha256"],
        ], cwd=temp).stdout)
        if not source_dry_run["dry_run"] or (site / "_pages/en/index.md").read_text(encoding="utf-8") != source["content"]:
            raise RuntimeError(f"wheel source dry-run mutated content: {source_dry_run}")
        scaffold = json.loads(run([str(cli), "--project", str(site), "mcp", "scaffold-sync"], cwd=temp).stdout)
        if not scaffold["ok"] or not scaffold["dry_run"]:
            raise RuntimeError(f"wheel scaffold sync dry-run failed: {scaffold}")
        context = json.loads(run([str(cli), "--project", str(site), "mcp", "site-context"], cwd=temp).stdout)
        if context["update_status"]["state"] != "current" or context["update_status"]["can_apply"]:
            raise RuntimeError(f"wheel consumer update advisory failed: {context['update_status']}")
        prepared = json.loads(run([str(cli), "--project", str(site), "mcp", "editorial-review-prepare"], cwd=temp).stdout)
        report = {"id": "wheel-review", "source_digest": prepared["source_digest"], "reviewer": "Wheel smoke", "findings": []}
        recorded = json.loads(run([
            str(cli), "--project", str(site), "mcp", "editorial-review-record",
            "--report-json", json.dumps(report), "--expected-revision", "0",
        ], cwd=temp).stdout)
        editorial = json.loads(run([str(cli), "--project", str(site), "mcp", "editorial-status"], cwd=temp).stdout)
        if recorded["revision"] != 1 or editorial["reviews"]["wheel-review"]["stale"]:
            raise RuntimeError("Factory-free wheel did not preserve a fresh editorial review.")
        confirmed = json.loads(run([
            str(cli), "--project", str(site), "mcp", "scaffold-sync", "--apply", "--confirm-sync",
            "--expected-plan-sha256", scaffold["plan_sha256"],
        ], cwd=temp).stdout)
        if not confirmed["ok"] or not confirmed["applied"]:
            raise RuntimeError(f"wheel reviewed scaffold synchronization failed: {confirmed}")

        factory_error = run([str(cli), "--project", str(site), "mcp", "prompts"], cwd=temp, expected=1)
        if "requires the unaltraweb factory checkout" not in factory_error.stderr:
            raise RuntimeError(f"Factory-required command did not fail clearly: {factory_error.stderr}")
        print(json.dumps({"ok": True, "version": version, "wheel": wheels[0].name, "mode": doctor["mode"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
