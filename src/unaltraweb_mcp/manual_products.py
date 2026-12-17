"""Resolve a manual's product paths without credentials, network or publication."""
from __future__ import annotations

from contextlib import closing
from pathlib import Path

from . import artifact_handoff_v1 as h
from . import artifact_publication as publication
from . import manual_pdf_preview as fs
from .artifact_publication import require
from .artifact_transports import GitHub
from .editorial_sources import yaml_mapping

CONFIG = ".unaltraweb/manual-products.json"
SCHEMA = "manual-product-paths-v1.schema.json"


def resolve_routes(project, config):
    targets, routes = config["targets"], config["routes"]
    require(isinstance(targets, dict) and 1 <= len(targets) <= 32, "Select 1–32 product targets")
    require(isinstance(routes, dict) and 1 <= len(routes) <= 64, "Select 1–64 product functions")
    for name in targets:
        require(publication.TOKEN.fullmatch(name), "Invalid target name")
    repository = config["consumer_repository"]
    if repository is not None:
        repository = publication.consumer_repository(project, repository)
    resolved = {}
    folders = {}
    for function, route in routes.items():
        require(publication.TOKEN.fullmatch(function), "Invalid product function")
        require(isinstance(route, dict) and isinstance(route.get("target"), str)
                and route["target"] in targets, "Each function must select a configured target")
        name = route["target"]
        target = targets[name]
        require(isinstance(target, dict), "Invalid product target")
        driver = target.get("driver")
        require(driver in ("local", "s3", "github-release"), "Unsupported product destination")
        require(set(route) == ({"target"} if driver == "github-release" else {"target", "folder"}),
                "Local and S3 routes need a folder; GitHub Releases have flat assets")
        folder = "" if driver == "github-release" else h.safe_path(route["folder"])
        require(len(folder) <= 512, "Product folder exceeds its bound")
        policy = None
        if driver == "local":
            require(set(target) == {"driver"} and folder.startswith(("dist/", "sandbox/")),
                    "Local product folders belong under dist/ or sandbox/")
            fs._require_generated_path(project, Path(folder), label="Local product destination")
        else:
            require(repository is not None, "A remote product route needs a verified consumer repository")
            require("prefix" not in target, "Declare the folder on the function, not the shared target")
            if driver == "s3":
                require(target.get("bucket") == repository["slug"], "S3 bucket must match the consumer repository")
                require(target.get("visibility") == "private", "Plain selected-file S3 storage requires a private target")
                target = {**target, "prefix": folder}
            policy = publication.publication_policy({
                "kind": "gacontext.publication-policy", "schema_version": 1, "project_id": repository["slug"],
                "default_target": name, "targets": {name: target},
            })
            require(function != "itemarium" or target["visibility"] == "private",
                    "Question-bank exports require a local or private destination")
        if folder:
            location = (driver, target.get("endpoint", "").rstrip("/").lower(), target.get("bucket", ""))
            siblings = folders.setdefault(location, [])
            require(all(not (folder == other or folder.startswith(other + "/") or other.startswith(folder + "/"))
                        for other in siblings), "Product functions need distinct, non-overlapping folders")
            siblings.append(folder)
        resolved[function] = {"target": name, "driver": driver, "folder": folder or None,
                              "publication_policy": policy,
                              "policy_sha256": publication.digest(publication.canonical(policy)) if policy else None}
    require({route["target"] for route in resolved.values()} == set(targets), "Remove unused product targets")
    return resolved, repository


def selected_files(workspace, project, route, repository, function, manifest, expected):
    path = Path(h.safe_path(manifest))
    require(len(path.parts) >= 3 and path.parts[0] in {"sandbox", "dist"}, "Select a retained product manifest under sandbox/ or dist/")
    fs._require_generated_path(project, path, label="Retained product manifest")
    sha, _, raw = workspace.read(manifest, h.MAX_MANIFEST_BYTES, collect=True)
    require(sha == expected, "Product manifest differs from its reviewed SHA-256")
    document = h.parse_json(raw)
    publication.shape(document, "product-publication-v1.schema.json")
    require(repository is None or document["project_id"] == repository["slug"], "Product belongs to another manual")
    policy = route["publication_policy"]
    if policy:
        target = policy["targets"][route["target"]]
        require(document["audience"] in target["audiences"], "Product audience is not admitted by this target")
    h.unique_paths([entry["path"] for entry in document["files"]])
    outputs = [entry for entry in document["files"] if entry["role"] == "output"]
    require(outputs, "The selected manifest has no product outputs")
    github = route["driver"] == "github-release"
    result = []
    for entry in document["files"] if github else outputs:
        relative = entry["path"]
        require(relative not in {path.name, "product.json"}, "A product cannot select a reserved manifest name")
        if function == "data_teams" and entry["role"] == "output":
            require("/" not in relative and relative.lower().endswith(".zip"), "Select one flat ZIP per team zone")
        actual, size, _ = workspace.read((path.parent / relative).as_posix(), publication.MAX_FILE)
        require((actual, size) == (entry["sha256"], entry["bytes"]), f"Product bytes differ: {relative}")
        if github:
            destination = GitHub.asset_name(relative, actual, sha)
        else:
            destination = route["folder"] + "/" + relative
            if route["driver"] == "s3":
                require(len(destination.encode()) <= 1024, "Selected S3 key exceeds its bound")
        result.append({**entry, "destination": destination})
    return {"manifest_sha256": sha, "product_id": document["product_id"], "files": result,
            "release_manifest_asset": GitHub.asset_name("product.json", sha, sha) if github else None}


def plan(project: Path, function: str = "", *, expected_sha256: str = "", manifest: str = "",
         manifest_sha256: str = "") -> dict:
    from .site_tools import site_profile

    fs._require_git_root(project)
    with closing(h.Workspace(str(project))) as workspace:
        _, _, site = workspace.read("_config.yml", h.MAX_MANIFEST_BYTES, collect=True)
        require(site_profile(yaml_mapping(site.decode())) == "unaltremanual", "Select an unaltremanual workspace")
        tracked, ignored = fs._git_state(project, Path(CONFIG))
        require(tracked and not ignored, f"Select a versioned {CONFIG} in this manual")
        sha, _, raw = workspace.read(CONFIG, h.MAX_MANIFEST_BYTES, collect=True)
        require(not expected_sha256 or sha == expected_sha256, "Manual product policy differs from its reviewed SHA-256")
        config = h.parse_json(raw)
        publication.shape(config, SCHEMA)
        routes, repository = resolve_routes(project, config)
        require(not function or function in routes, "No route for this product function")
        require(bool(manifest) == bool(manifest_sha256), "Select both the product manifest and its SHA-256")
        result = {"ok": True, "read_only": True, "publication_performed": False, "credentials_resolved": False,
                  "config": CONFIG, "config_sha256": sha, "consumer_repository": repository,
                  "routes": {function: routes[function]} if function else routes}
        if manifest:
            require(function and expected_sha256, "Planning files requires a function and the reviewed policy SHA-256")
            result.update(selected_files(workspace, project, routes[function], repository, function, manifest, manifest_sha256))
        workspace.recheck()
        return result
