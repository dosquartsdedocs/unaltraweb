"""Closed native artifacts, routed individually to GitHub Releases or S3/S4.

Adopts gaContExt product/publication v1. Destination selection is outside product
identity. Native practice receipts remain private; only selected output bytes
and, in named-v1, a source-free metadata sidecar travel. Explicit files-v1 keeps
all metadata local and stores only outputs. Planning never resolves credentials.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import uuid

from . import __version__, artifact_handoff_v1 as h, manual_pdf_preview as fs
from .editorial_sources import strict_json
from .artifact_attempts import Attempt, TransferFailure, inspect as inspect_attempt

CONFIG = ".unaltraweb/practice-artifacts.json"
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
MAX_FILE = 2 * 1024**3 - 1
STORAGE_PROFILES = {"anonymous-delivery-v1", "authenticated-private-v1"}
DELIVERY_LAYOUTS = {"named-v1", "files-v1"}
MANUAL_SOURCES = {"manual-pdf-v1", "manual-pdf-export-v1", "manual-pdf-observed-v1"}
MANUAL_RECEIPTS = {
    "unaltraweb-manual-pdf-v1": "unaltraweb.manual-pdf-artifact-receipt",
    "unaltraweb-observed-manual-pdf-v1": "unaltraweb.observed-manual-pdf-artifact-receipt",
}


class ArtifactPolicyError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    # Exact gaContExt v1 canonical representation, including its final newline.
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def shape(value, name):
    rules = strict_json(Path(__file__).with_name(name).read_text())
    h.check_shape(value, rules, rules.get("$defs", {}))
    return rules


def publication_policy(value):
    rules = shape(value, "publication-policy-v1.schema.json")
    targets = value["targets"]
    require(1 <= len(targets) <= 32 and value["default_target"] in targets, "Invalid publication targets/default")
    for name, target in targets.items():
        require(TOKEN.fullmatch(name), "Invalid publication target name")
        driver = target.get("driver") if isinstance(target, dict) else None
        require(driver in {"github-release", "s3"}, "Unknown publication driver")
        h.check_shape(target, rules["$defs"]["github" if driver == "github-release" else "s3"], rules["$defs"])
        require(len(target["audiences"]) == len(set(target["audiences"])), "Duplicate target audience")
        require(target["visibility"] != "public" or not set(target["audiences"]) & {"private", "teacher"},
                "Public targets cannot accept private/teacher artifacts")
        if driver == "s3":
            endpoint = urlsplit(target["endpoint"])
            require(endpoint.scheme == "https" and endpoint.hostname and not endpoint.username and not endpoint.password
                    and endpoint.path in {"", "/"} and not endpoint.query and not endpoint.fragment and endpoint.port != 0
                    and not any(char.isspace() or ord(char) < 32 for char in target["endpoint"]),
                    "S3 endpoint must be a credential-free HTTPS origin")
            require(not re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", target["bucket"])
                    and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", part) for part in target["bucket"].split(".")),
                    "Invalid S3 bucket namespace")
            h.safe_path(target["prefix"])
    return value


def _repository_url(raw):
    """Parse native remote metadata, without aliases, folder guesses or network."""
    require(isinstance(raw, str) and not any(char.isspace() or ord(char) < 32 for char in raw), "Invalid native repository URL spelling")
    scp = re.fullmatch(r"git@(github\.com|bitbucket\.org|ssh\.bitbucket\.org):([^\s]+)", raw)
    if scp:
        host, repository = scp.groups()
    else:
        url = urlsplit(raw)
        require(url.password is None and not url.query and not url.fragment
                and (url.scheme == "https" and url.hostname in {"github.com", "bitbucket.org"}
                     and url.port is None and url.username is None
                     or url.scheme == "ssh" and url.hostname in {"github.com", "bitbucket.org", "ssh.bitbucket.org"}
                     and url.port in {None, 22} and url.username == "git"),
                "Unsupported native consumer repository URL")
        host, repository = url.hostname, url.path.removeprefix("/")
    repository = repository.removesuffix(".git")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", repository),
            "Invalid native consumer repository name")
    return "bitbucket.org" if host == "ssh.bitbucket.org" else host, repository


def consumer_repository(project, declaration):
    if not isinstance(declaration, dict) or set(declaration) != {"remote", "host", "repository"}:
        raise ArtifactPolicyError("manual-repository-missing", "Manual S3 storage requires explicit v2 consumer_repository metadata")
    remote = declaration["remote"]
    require(isinstance(remote, str) and TOKEN.fullmatch(remote), "Invalid declared consumer remote")
    require(declaration["host"] in {"github.com", "bitbucket.org"} and isinstance(declaration["repository"], str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", declaration["repository"]),
            "Invalid explicit consumer repository metadata")
    urls = {}
    for key in ("url", "pushurl"):
        observed = fs._run_git(project, ["config", "--local", "--null", "--get-all", f"remote.{remote}.{key}"], allowed={0, 1})
        urls[key] = [item for item in observed.stdout.decode("utf-8").split("\0") if item]
    if not urls["url"]:
        raise ArtifactPolicyError("manual-repository-missing", "The declared consumer Git remote has no native repository URL")
    if len(urls["url"]) != 1 or len(urls["pushurl"]) > 1:
        raise ArtifactPolicyError("manual-repository-ambiguous", "The declared consumer Git remote has multiple repository URLs")
    try:
        identities = {_repository_url(url) for url in urls["url"] + urls["pushurl"]}
    except ValueError:
        raise ArtifactPolicyError("manual-repository-unverified", "Native consumer remote metadata is not a supported explicit repository identity") from None
    if len(identities) != 1:
        raise ArtifactPolicyError("manual-repository-ambiguous", "Native consumer fetch/push repository identities disagree")
    identity = next(iter(identities))
    if identity != (declaration["host"], declaration["repository"]):
        raise ArtifactPolicyError("manual-repository-mismatch", "Declared consumer repository differs from its native Git remote")
    if identity == ("github.com", "dosquartsdedocs/unaltraweb"):
        raise ArtifactPolicyError("manual-repository-core", "Select the manual consumer repository, not the Web core")
    return {**declaration, "slug": identity[1].split("/")[1], "verified": True,
            "verification": "native-git-local-remote-urls"}


def load(project, config, expected):
    require(project.is_absolute(), "Select an absolute consumer workspace")
    fs._require_git_root(project)
    tracked, ignored = fs._git_state(project, Path(h.safe_path(config)))
    require(tracked and not ignored, "Artifact routing must be a versioned, non-ignored project source")
    with closing(h.Workspace(str(project))) as workspace:
        sha, _, raw = workspace.read(config, 1024**2, collect=True)
        require(isinstance(expected, str) and HASH.fullmatch(expected) and sha == expected, "Artifact routing differs from its reviewed SHA-256")
        value = strict_json(raw.decode())
        require(isinstance(value, dict) and type(value.get("schema_version")) is int and value["schema_version"] in {1, 2, 3, 4},
                "Unsupported practice artifact routing version")
        version = value["schema_version"]
        require(set(value) == {"kind", "schema_version", "publication", "artifacts"} | ({"consumer_repository"} if version >= 2 else set())
                and value["kind"] == "unaltraweb.practice-artifact-storage", "Unsupported practice artifact routing schema")
        require(isinstance(value["artifacts"], dict) and len(value["artifacts"]) <= 256, "Invalid bounded artifact selection")
        if value["publication"] is None:
            require(not value["artifacts"], "Unconfigured publication cannot route artifacts")
        else:
            publication_policy(value["publication"])
        repository = consumer_repository(project, value["consumer_repository"]) if version >= 2 and value["consumer_repository"] is not None else None
        for name, route in value["artifacts"].items():
            require(TOKEN.fullmatch(name), "Invalid logical artifact ID")
            require(isinstance(route, dict) and set(route) == {"target", "audience", "receipt", "receipt_sha256", "format"}
                    | ({"storage_profile"} if version >= 2 else set()) | ({"delivery_layout"} if version >= 3 else set())
                    | ({"source_kind"} if version == 4 else set()), "Unknown artifact routing fields")
            require(version != 4 or route["source_kind"] in {"practice-edition-v1"} | MANUAL_SOURCES, "Unknown artifact source")
            require(route["target"] in value["publication"]["targets"], "Artifact must select one configured target; no fallback")
            target = value["publication"]["targets"][route["target"]]
            profile = route.get("storage_profile", "anonymous-delivery-v1")
            require(profile in STORAGE_PROFILES, "Unsupported explicit storage capability profile")
            require(profile != "authenticated-private-v1" or target["driver"] == "s3" and target["visibility"] == "private",
                     "Authenticated private storage requires a private S3 target")
            layout = route.get("delivery_layout", "named-v1")
            require(layout in DELIVERY_LAYOUTS, "Unknown explicit delivery layout")
            require(layout != "files-v1" or target["driver"] == "s3" and target["visibility"] == "private" and profile == "authenticated-private-v1",
                    "files-v1 requires explicit authenticated-private-v1/private S3 storage")
            if target["driver"] == "s3":
                if repository is None:
                    repository = consumer_repository(project, value.get("consumer_repository"))
                if target["bucket"] != repository["slug"]:
                    raise ArtifactPolicyError("manual-bucket-mismatch", "Manual S3 bucket must exactly equal the verified consumer repository slug")
            require(route["audience"] in target["audiences"], "Artifact audience is not admitted by its target")
            require(route["format"] in {"zip", "pdf"} and isinstance(route["receipt_sha256"], str)
                    and HASH.fullmatch(route["receipt_sha256"]), "Invalid artifact format/receipt pin")
            h.safe_path(route["receipt"])
            if route.get("source_kind") in MANUAL_SOURCES:
                require(route["format"] == "pdf" and target["driver"] == "s3",
                        "Manual PDFs require an independent PDF route to the exact consumer S3 bucket")
        workspace.recheck()
    return value


def delivery_seal(manifest, manifest_sha256):
    """Local-only opt-in binding; never part of native product identity/upload."""
    return canonical({"kind": "unaltraweb.practice-artifact-delivery", "schema_version": 1, "layout": "files-v1",
                      "manifest_sha256": manifest_sha256, "output_paths": [row["path"] for row in manifest["files"] if row["role"] == "output"]})


def stage_paths(manifest, layout):
    return {"product.json", *[row["path"] for row in manifest["files"]]} | ({"delivery.json"} if layout == "files-v1" else set())


def stage_directories(manifest, layout):
    paths = stage_paths(manifest, layout)
    h.unique_paths(sorted(paths))
    return {parent.as_posix() for path in paths for parent in Path(path).parents if parent != Path(".")}


def plan(project: Path, config: str, sha256: str, artifact: str, *, staged=None, manifest_sha256=None):
    selection = load(project, config, sha256)
    require(artifact in selection["artifacts"], "Artifact has no explicit storage policy")
    route = selection["artifacts"][artifact]
    layout = route.get("delivery_layout", "named-v1")
    from .editorial_sources import yaml_mapping
    with closing(h.Workspace(str(project))) as workspace:
        actual, _, raw = workspace.read(route["receipt"], 1024**2, collect=True)
        require(actual == route["receipt_sha256"], "Native artifact manifest/receipt differs from its selected seal")
        receipt = strict_json(raw.decode())
        from . import original_archive, retained_intake
        original = isinstance(receipt, dict) and receipt.get("kind") == original_archive.KIND
        retained = isinstance(receipt, dict) and receipt.get("kind") == retained_intake.KIND
        manual = route.get("source_kind") in MANUAL_SOURCES
        if manual:
            from .manual_pdf_artifact import artifact as manual_artifact
            selected = manual_artifact(workspace, project, route, receipt)
            who, row, source = None, selected["row"], selected["source"]
        elif original:
            selected = original_archive.artifact(workspace, project, route["receipt"], route["receipt_sha256"])
            target = selection["publication"]["targets"][route["target"]]
            require(layout == "files-v1" and route["format"] == "zip" and target["driver"] == "s3" and target["visibility"] == "private"
                    and route.get("storage_profile") == "authenticated-private-v1", "Original archives require explicit private authenticated files-v1 ZIP storage")
            current_repo = consumer_repository(project, selection.get("consumer_repository"))
            require(all(selected["consumer_repository"].get(key) == current_repo[key] for key in ("host", "repository")), "Original archive belongs to another consumer repository")
            role = selected["classification"]["role"]
            allowed = {"teacher", "private"} if role == "teacher" else {"student", "private"} if role == "student" else {"private"}
            require(route["audience"] in allowed, "Original archive caller role is unknown/private or differs from selected private audience")
            who, row, source = None, selected["row"], selected["source"]
        elif retained:
            selected = retained_intake.artifact(workspace, project, route["receipt"], route["receipt_sha256"])
            target = selection["publication"]["targets"][route["target"]]
            require(target["driver"] == "s3" and target["visibility"] == "private"
                    and route.get("storage_profile") == "authenticated-private-v1", "Retained handoffs are authenticated private S3 archives only")
            require(selected["format"] == route["format"], "Retained output format differs from its explicit receipt")
            current_repo = consumer_repository(project, selection.get("consumer_repository"))
            require(all(selected["consumer_repository"].get(key) == current_repo[key] for key in ("host", "repository")), "Retained admission belongs to a different consumer repository")
            who, row, source = selected["recipient"], selected["row"], selected["source"]
        else:
            require(isinstance(receipt, dict) and receipt.get("kind") == "unaltraweb-practice-edition-receipt" and type(receipt.get("schema_version")) is int
                    and receipt["schema_version"] == 1 and receipt.get("recipient") in {"alumnat", "docent"}, "Select a native practice edition receipt")
            for key in ("slug", "version", "language"):
                h.safe_path(receipt[key])
            parent = Path("dist/practiques") / receipt["slug"] / receipt["version"] / receipt["language"]
            require(Path(route["receipt"]).parent == parent, "Practice receipt is outside its exact retained edition")
            fs._require_generated_path(project, parent, label="Retained native practice edition")
            row = receipt["zip"] if route["format"] == "zip" else receipt["reading"]["delivery"]
            require(Path(route["receipt"]).name == receipt["zip"]["path"] + ".receipt.json", "Receipt filename differs from native ZIP seal")
            who, source = receipt["recipient"], (parent / row["path"]).as_posix()
        require(who != "docent" or route["audience"] in {"teacher", "private"}, "Teacher artifacts cannot be reclassified as student/public")
        require(who != "alumnat" or route["audience"] in ({"student", "private"} if retained else {"student", "public", "private"}), "Student artifact audience differs from its native recipient")
        h.safe_path(row["path"])
        require((original or Path(row["path"]).name == row["path"]) and row["path"].endswith("." + route["format"]), "Invalid native delivery filename")
        actual, size, _ = workspace.read(source, MAX_FILE)
        require(type(row["bytes"]) is int and (actual, size) == (row["sha256"], row["bytes"]), "Practice artifact bytes differ from their native seal")
        _, _, site_raw = workspace.read("_config.yml", 1024**2, collect=True)
        site = yaml_mapping(site_raw.decode())
        from .practice_pdf import private_path_issues
        issues = private_path_issues(site)
        require(not issues, "; ".join(issues))
        workspace.recheck()
    target = selection["publication"]["targets"][route["target"]]
    require(layout != "files-v1" or len((target["prefix"] + "/" + row["path"]).encode()) <= 1024, "Selected-file S3 key exceeds its bound")
    if manual:
        metadata = canonical({**selected["metadata"], "artifact_id": artifact})
    elif original:
        metadata = canonical({"kind": "unaltraweb.original-private-archive", "schema_version": 1, "purpose": "private-archive",
                              "artifact_id": artifact, "archive_id": selected["archive_id"], "classification": selected["classification"],
                              "admission_receipt_sha256": route["receipt_sha256"], **selected["truth"]})
    elif retained:
        handoff = selected["handoff"]
        metadata = canonical({"kind": "unaltraweb.retained-private-artifact", "schema_version": 1, "purpose": "private-archive", "artifact_id": artifact,
                              "handoff_slug": handoff["slug"], "activity": handoff["activity"], "version": handoff["version"], "language": handoff["language"],
                              "recipient": who, "format": route["format"], "native_receipt_sha256": route["receipt_sha256"],
                              "human_approved": selected["claims"]["human_approved"], "approval_origin": "original-manifest", "approved_by_intake": False,
                              "local_candidate": selected["claims"]["local_candidate"], "historical_bundle_claim": selected["claims"]["exact_historical_bundle"],
                              **({"original_publishes": selected["claims"]["publishes"]} if "publishes" in selected["claims"] else {}),
                              "native_scientific_validation": "not-performed", "inherited_claims_recertified": False,
                              "inherited_proof_state": selected["claims"]["references"]["proof"]["state"], "public_edition": False})
    else:
        metadata = canonical({"kind": "unaltraweb.practice-artifact", "schema_version": 1, "artifact_id": artifact,
                              **{key: receipt[key] for key in ("slug", "version", "language", "recipient")},
                              "format": route["format"], "native_receipt_sha256": route["receipt_sha256"]})
    from .runtime_identity import fingerprint
    code = fingerprint(Path(__file__).parent)
    require(code["available"], "Producer package code cannot be fingerprinted safely")
    manifest = {"kind": "gacontext.product-manifest", "schema_version": 1,
                "producer": {"name": "unaltraweb", "version": __version__, "revision": "sha256:" + code["sha256"]},
                "project_id": selection["publication"]["project_id"], "product_id": artifact, "audience": route["audience"],
                "files": [{"path": row["path"], "bytes": size, "sha256": actual, "role": "output",
                           "media_type": "application/zip" if route["format"] == "zip" else "application/pdf"},
                          {"path": "artifact.json", "bytes": len(metadata), "sha256": digest(metadata), "role": "evidence", "media_type": "application/json"}],
                "native": {"format": selected.get("native_format", "unaltraweb-manual-pdf-v1") if manual else "unaltraweb-original-private-archive-v1" if original else "unaltraweb-retained-private-artifact-v1" if retained else "unaltraweb-practice-artifact-v1", "manifest_sha256": digest(metadata)}}
    shape(manifest, "product-publication-v1.schema.json")
    content = canonical(manifest)
    if staged is not None:
        h.safe_path(staged)
        require(staged.startswith("sandbox/artifacts/"), "Select a retained artifact stage")
        fs._require_generated_path(project, Path(staged), label="Retained practice artifact stage")
        with closing(h.Workspace(str(project))) as workspace:
            observed, _, raw = workspace.read(staged + "/product.json", 1024**2, collect=True)
            require(observed == manifest_sha256, "Retained product differs from the reviewed manifest SHA-256")
            retained = strict_json(raw.decode())
            shape(retained, "product-publication-v1.schema.json")
            require(retained["producer"]["name"] == "unaltraweb" and all(retained[key] == value for key, value in manifest.items() if key != "producer"),
                    "Retained product differs from the selected native artifact")
            files, directories = workspace.inventory(staged)
            require(directories == stage_directories(retained, layout) and files == stage_paths(retained, layout),
                    "Unexpected stage files/layout; create and review an explicit layout-bound stage")
            if layout == "files-v1":
                _, _, seal = workspace.read(staged + "/delivery.json", 65536, collect=True)
                require(seal == delivery_seal(retained, manifest_sha256), "Retained files-v1 local delivery seal changed")
            for row in retained["files"]:
                actual, size, _ = workspace.read(staged + "/" + row["path"], MAX_FILE)
                require((actual, size) == (row["sha256"], row["bytes"]), "Retained artifact bytes differ from their reviewed manifest")
            workspace.recheck()
        # An upgraded control plane does not rewrite a previous producer identity.
        manifest = retained
        content = raw
    return {"ok": True, "read_only": True, "publication_performed": False, "credentials_resolved": False,
            "artifact_id": artifact, "config_sha256": sha256, "manifest_sha256": digest(content),
            "publication": {"target_name": route["target"], "destination": target, "destination_sha256": digest(canonical(target)),
                            "policy_sha256": digest(canonical(selection["publication"])),
                             "storage_profile": route.get("storage_profile", "anonymous-delivery-v1"),
                             **({"delivery_layout": layout} if "delivery_layout" in route else {}),
                             "consumer_repository": consumer_repository(project, selection.get("consumer_repository")) if target["driver"] == "s3" else None},
            **({"delivery": {"layout": layout, "remote_keys": [target["prefix"] + "/" + row["path"] for row in manifest["files"] if row["role"] == "output"],
                              "remote_metadata_created": False, "metadata_location": "local-only", "local_inventory_required_for_fetch": True,
                              "collision_action": "refuse-different-object; no replacement/delete authority"}} if layout == "files-v1" else {}),
            "manifest": manifest, "metadata": metadata.decode(), "source": source}


def stage(project: Path, config: str, sha256: str, artifact: str, destination: str):
    from .practice_editions import _copy_selected, write_new
    from .manual_release import _install_new_directory
    prepared = plan(project, config, sha256, artifact)
    path = Path(h.safe_path(destination))
    require(path.as_posix().startswith("sandbox/artifacts/") and len(path.parts) >= 4, "Artifact staging requires sandbox/artifacts/<id>/<run>")
    fs._require_generated_path(project, path, label="Practice artifact stage")
    with closing(h.Workspace(str(project))) as workspace:
        parent = fs._open_directory(workspace.fd, path.parent, create=True)
        stage_name = ".artifact-" + uuid.uuid4().hex
        os.mkdir(stage_name, mode=0o700, dir_fd=parent)
        directory = os.open(stage_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            row = prepared["manifest"]["files"][0]
            output_path = Path(row["path"])
            folder = fs._open_directory(directory, output_path.parent, create=True)
            try:
                fd = os.open(output_path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
                with os.fdopen(fd, "wb") as output:
                    _copy_selected(workspace, {**row, "source": prepared["source"]}, output)
                    output.flush()
                    os.fsync(output.fileno())
                os.fsync(folder)
            finally:
                os.close(folder)
            write_new(directory, "artifact.json", prepared["metadata"].encode())
            write_new(directory, "product.json", canonical(prepared["manifest"]))
            if prepared["publication"].get("delivery_layout") == "files-v1":
                write_new(directory, "delivery.json", delivery_seal(prepared["manifest"], prepared["manifest_sha256"]))
            require(plan(project, config, sha256, artifact) == prepared, "Artifact source/policy changed during staging")
            workspace.recheck()
            fs._require_generated_path(project, path, label="Practice artifact stage")
            check = fs._open_directory(workspace.fd, path.parent)
            try:
                require(fs._identity(os.fstat(parent)) == fs._identity(os.fstat(check)), "Artifact stage parent changed")
            finally:
                os.close(check)
            os.fsync(directory)
            _install_new_directory(parent, stage_name, path.name)
            os.fsync(parent)
        finally:
            # Failed stages remain available for diagnosis; no cleanup is authorised.
            os.close(directory)
            os.close(parent)
    return {**prepared, "read_only": False, "stage": path.as_posix()}


def local_attempt(project, prepared, config, config_sha256, staged, records, store, guard, *, verify_only=False):
    """Whitelist local bindings, never credential/response bodies or product data."""
    target = prepared["publication"]["destination"]
    objects = [{"key": store.key(prepared["manifest"], prepared["manifest_sha256"], row),
                **{key: row[key] for key in ("path", "sha256", "bytes", "media_type")}} for row in records]
    layout = prepared["publication"].get("delivery_layout", "named-v1")
    require(getattr(store, "layout", "named-v1") == layout, "S3 adapter layout differs from the reviewed route")
    if layout == "named-v1":
        objects.append({**objects[-1], "key": target["prefix"] + "/manifests/" + prepared["manifest_sha256"] + ".json"})
    context = {"operation": "verify" if verify_only else "publish", "project_id": prepared["manifest"]["project_id"],
               "artifact_id": prepared["artifact_id"], "configuration": {"path": config, "sha256": config_sha256},
               "stage": {"path": staged, "manifest_sha256": prepared["manifest_sha256"]},
               "source": {"path": prepared["source"], "sha256": objects[0]["sha256"], "bytes": objects[0]["bytes"]},
               "destination": {key: target[key] for key in ("driver", "endpoint", "region", "bucket", "prefix", "visibility")},
               "destination_sha256": prepared["publication"]["destination_sha256"],
                "policy_sha256": prepared["publication"]["policy_sha256"], "objects": objects,
                **({"delivery_layout": layout} if layout == "files-v1" else {})}
    guard()
    return Attempt(project, context, guard)


def transfer(project, config, sha256, artifact, staged, manifest_sha256, *, auth_file=None, verify_only=False, connector=None):
    prepared = plan(project, config, sha256, artifact, staged=staged, manifest_sha256=manifest_sha256)
    staged = h.safe_path(staged)
    require(staged.startswith("sandbox/artifacts/"), "Select a retained artifact stage")
    fs._require_generated_path(project, Path(staged), label="Retained practice artifact stage")
    layout = prepared["publication"].get("delivery_layout", "named-v1")
    with closing(h.Workspace(str(project))) as workspace:
        actual, _, raw = workspace.read(staged + "/product.json", 1024**2, collect=True)
        require(actual == manifest_sha256 and strict_json(raw.decode()) == prepared["manifest"], "Staged product manifest changed")
        files, directories = workspace.inventory(staged)
        require(directories == stage_directories(prepared["manifest"], layout) and files == stage_paths(prepared["manifest"], layout),
                "Unexpected staged artifact files/layout")
        local_records = [*prepared["manifest"]["files"], {"path": "product.json", "sha256": actual, "bytes": len(raw), "media_type": "application/json", "role": "evidence"}]
        if layout == "files-v1":
            seal = delivery_seal(prepared["manifest"], manifest_sha256)
            local_records.append({"path": "delivery.json", "sha256": digest(seal), "bytes": len(seal)})
        for row in local_records:
            actual, size, _ = workspace.read(staged + "/" + row["path"], MAX_FILE)
            require((actual, size) == (row["sha256"], row["bytes"]), "Staged artifact changed before transfer")
        records = [row for row in local_records if row.get("role") == "output"] if layout == "files-v1" else local_records
        from .artifact_transports import connect
        store = (connector or connect)(prepared["publication"], prepared["manifest"]["project_id"], auth_file)
        observations, attempt, pointer = [], None, None
        try:
            if prepared["publication"]["destination"]["driver"] == "s3":
                def guard():
                    workspace.recheck()
                    load(project, config, sha256)
                attempt = local_attempt(project, prepared, config, sha256, staged, records, store, guard, verify_only=verify_only)
                store.bind_attempt(attempt)
                attempt.record("preflight-started")
            store.preflight()
            if attempt:
                attempt.record("preflight-verified")
            for row in records:
                output_path = Path(row["path"])
                with workspace.directory((Path(staged) / output_path.parent).as_posix()) as directory:
                    descriptor = os.open(output_path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                    with os.fdopen(descriptor, "rb") as source:
                        require(h.signature(os.fstat(descriptor)) == workspace.snapshots[staged + "/" + row["path"]],
                                "Staged artifact changed before its transfer descriptor was opened")
                        observation = store.transfer(prepared["manifest"], manifest_sha256, row, source, write=not verify_only)
                require(observation.get("verified") is True, "Provider did not verify artifact readback")
                observations.append({**row, **observation})
            workspace.recheck()
            require(plan(project, config, sha256, artifact, staged=staged, manifest_sha256=manifest_sha256) == prepared, "Artifact routing/source changed during transfer")
            if attempt:
                attempt.before("verified")
                pointer = attempt.pointer()
        except TransferFailure:
            raise
        except Exception:
            if attempt:
                raise attempt.failure() from None
            raise
        finally:
            try:
                store.close()
            finally:
                if attempt:
                    attempt.close()
    return {"ok": True, "kind": MANUAL_RECEIPTS.get(prepared["manifest"]["native"]["format"], "unaltraweb.practice-artifact-receipt"), "schema_version": 1,
            "artifact_id": artifact, "project_id": prepared["manifest"]["project_id"], "audience": prepared["manifest"]["audience"],
            "config_sha256": sha256, "manifest_sha256": manifest_sha256, **prepared["publication"],
             "verified": True, "publication_performed": not verify_only and (attempt.mutation_requested if attempt else any(not row["reused"] for row in observations)),
            **({"layout": layout, "remote_metadata_created": False, "remote_deletes": 0, "metadata_location": "local-only",
                "local_inventory_required_for_fetch": True, "full_remote_metadata_restoration": False} if layout == "files-v1" else {}),
             "catalogue_updated": False, "files": observations, "local_attempt": pointer}


def main(argv=None):
    from .retained_intake import RetainedIntakeError
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "stage", "publish", "verify", "site-entry", "inspect-attempt"))
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--config", default=CONFIG)
    parser.add_argument("--sha256", help="Reviewed routing configuration SHA-256")
    parser.add_argument("--artifact")
    parser.add_argument("--stage", help="Project-relative, retained sandbox/artifacts/<id>/<run>")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--auth-file", type=Path)
    parser.add_argument("--publication-receipt", help="Exact local transport receipt, never a practice receipt substitute")
    parser.add_argument("--publication-receipt-sha256")
    parser.add_argument("--attempt", help="Exact private local attempt directory")
    parser.add_argument("--intent-sha256")
    parser.add_argument("--attempt-sha256", help="Retained events SHA-256; local inspection only")
    args = parser.parse_args(argv)
    try:
        require(args.operation == "site-entry" or not any((args.publication_receipt, args.publication_receipt_sha256)),
                "Publication-receipt options belong only to site-entry")
        if args.operation == "inspect-attempt":
            require(args.attempt and args.intent_sha256 and args.attempt_sha256 and not any((args.sha256, args.artifact, args.stage, args.manifest_sha256, args.auth_file)),
                    "Local inspection requires the exact attempt directory and both retained hashes, without transfer options")
            result = inspect_attempt(args.project, args.attempt, args.intent_sha256, args.attempt_sha256)
            print(json.dumps(result, sort_keys=True))
            return 0
        require(args.sha256 and args.artifact and not any((args.attempt, args.intent_sha256, args.attempt_sha256)), "Artifact operations require explicit config/artifact pins")
        if args.operation == "site-entry":
            require(args.stage and args.manifest_sha256 and args.publication_receipt and args.publication_receipt_sha256
                    and not args.auth_file, "site-entry requires the retained stage and exact local publication receipt pins, without credentials")
            from .manual_downloads import site_entry
            prepared = plan(args.project, args.config, args.sha256, args.artifact, staged=args.stage, manifest_sha256=args.manifest_sha256)
            result = site_entry(args.project, prepared, args.publication_receipt, args.publication_receipt_sha256)
        elif args.operation in {"plan", "stage"}:
            require(not args.auth_file, "Planning/staging does not resolve credentials")
            if args.operation == "stage":
                require(args.stage and not args.manifest_sha256, "stage requires a new --stage, without an existing manifest pin")
                result = stage(args.project, args.config, args.sha256, args.artifact, args.stage)
            else:
                require(bool(args.stage) == bool(args.manifest_sha256), "Retained planning requires both --stage and --manifest-sha256")
                result = plan(args.project, args.config, args.sha256, args.artifact, staged=args.stage, manifest_sha256=args.manifest_sha256)
        else:
            require(args.stage and args.manifest_sha256 and args.auth_file, "Transfers require --stage, --manifest-sha256 and explicit --auth-file")
            result = transfer(args.project, args.config, args.sha256, args.artifact, args.stage, args.manifest_sha256,
                              auth_file=args.auth_file, verify_only=args.operation == "verify")
        print(json.dumps(result, sort_keys=True))
        return 0
    except TransferFailure as exc:
        print(json.dumps({"ok": False, "error": {"code": "artifact-transfer-failed", "message": str(exc)},
                          "phase": exc.phase, "local_attempt": exc.attempt, "catalogue_updated": False}), file=sys.stderr)
        return 1
    except RetainedIntakeError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": str(exc)}, "publication_performed": False}), file=sys.stderr)
        return 1
    except ArtifactPolicyError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": str(exc)}, "publication_performed": False}), file=sys.stderr)
        return 1
    except (ValueError, OSError, KeyError, TypeError, h.HandoffError, RuntimeError):
        # Provider responses and local credential paths must never enter diagnostics.
        print(json.dumps({"ok": False, "error": "Artifact operation refused; inspect the exact sources, policy and provider. No fallback or catalogue update."}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
