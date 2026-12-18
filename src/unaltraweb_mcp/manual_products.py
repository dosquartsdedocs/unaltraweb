"""Resolve a manual's product paths without credentials, network or publication."""
from __future__ import annotations

from contextlib import closing
from pathlib import Path

from . import __version__, assessments
from . import artifact_handoff_v1 as h
from . import artifact_publication as publication
from . import manual_pdf_preview as fs
from .artifact_publication import require
from .artifact_transports import GitHub
from .editorial_sources import strict_json, yaml_mapping

CONFIG = ".unaltraweb/manual-products.json"
SCHEMA = "manual-product-paths-v1.schema.json"


def repository_id(repository):
    return f"{repository['host']}/{repository['repository']}" if repository is not None else None


def exam_repository(project, reader):
    """Seal the declared manual identity, independently of mutable storage routes."""
    raw = reader.read(CONFIG, optional=True)
    if raw is None:
        return None
    tracked, ignored = fs._git_state(project, Path(CONFIG))
    require(tracked and not ignored, f"The exam repository declaration must come from a versioned {CONFIG}")
    config = strict_json(raw.decode())
    require(isinstance(config, dict) and config.get("kind") == "unaltraweb.manual-product-paths"
            and "consumer_repository" in config, "Invalid manual product policy for this exam")
    declaration = config["consumer_repository"]
    return repository_id(publication.consumer_repository(project, declaration)) if declaration is not None else None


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
        layout = route.get("assessment_layout")
        require("assessment_layout" not in route or layout in ("practical-exams", "itemarium-exports"),
                "Unknown assessment layout")
        require(set(route) - {"assessment_layout"} == ({"target"} if driver == "github-release" else {"target", "folder"}),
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
            require(not (function == "itemarium" or layout) or target["visibility"] == "private",
                    "Assessments and question-bank exports require a local or private destination")
        if folder:
            location = (driver, target.get("endpoint", "").rstrip("/").lower(), target.get("bucket", ""))
            siblings = folders.setdefault(location, [])
            require(all(not (folder == other or folder.startswith(other + "/") or other.startswith(folder + "/"))
                        for other in siblings), "Product functions need distinct, non-overlapping folders")
            siblings.append(folder)
        resolved[function] = {"target": name, "driver": driver, "folder": folder or None,
                              "publication_policy": policy,
                              "policy_sha256": publication.digest(publication.canonical(policy)) if policy else None}
        if layout:
            resolved[function]["assessment_layout"] = layout
    require({route["target"] for route in resolved.values()} == set(targets), "Remove unused product targets")
    return resolved, repository


def destination(route, entry, manifest_sha):
    if route["driver"] == "github-release":
        return GitHub.asset_name(entry["path"], entry["sha256"], manifest_sha)
    key = route["folder"] + "/" + entry["path"]
    if route["driver"] == "s3":
        require(len(key.encode()) <= 1024, "Selected S3 key exceeds its bound")
    return key


def selected_files(workspace, project, route, repository, function, manifest, expected):
    require(route.get("assessment_layout") != "practical-exams", "Select the sealed exam receipt with --assessment")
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
        if route.get("assessment_layout") == "itemarium-exports":
            require(Path(relative).parts[0] not in {"moodle", "tests"}, "Select annual Itemarium exports with --assessment")
        result.append({**entry, "destination": destination(route, entry, sha)})
    return {"manifest_sha256": sha, "product_id": document["product_id"], "files": result,
            "release_manifest_asset": GitHub.asset_name("product.json", sha, sha) if github else None}


def exam_output(workspace, path, expected, repository):
    sha, _, raw = workspace.read(path.as_posix(), h.MAX_MANIFEST_BYTES, collect=True)
    require(sha == expected, "Exam receipt differs from its reviewed SHA-256")
    receipt = h.parse_json(raw)
    require(receipt.get("kind") == "private-exam-pdf" and type(receipt.get("schema_version")) is int
            and receipt["schema_version"] == 1, "Select a native annual exam PDF receipt")
    require("exam_repository" in receipt and receipt["exam_repository"] == repository_id(repository),
            "Exam receipt belongs to a different manual or has no matching repository binding")
    exam = assessments.exam_source(h.safe_path(receipt.get("source")))
    require(exam is not None, "Exam receipt does not name an annual exam source")
    edition, variant = exam
    require(path.name == "receipt.json" and path.parent.parent == assessments.RENDERS / edition.path / variant
            and receipt.get("version") == edition.version, "Exam receipt is outside its original edition or variant")
    name = assessments.PDF_NAMES[edition.language][variant] + ".pdf"
    output = "outputs/" + name
    require(isinstance(receipt.get("artifacts"), dict) and output in receipt["artifacts"], "Exam receipt lacks its native PDF")
    return edition, variant, path.parent / output, (edition.path / name).as_posix(), receipt["artifacts"][output]


def selected_assessment(workspace, project, route, repository, site, selection, expected):
    from .practice_pdf import private_path_issues
    from .runtime_identity import fingerprint

    layout = route.get("assessment_layout")
    require(layout is not None, "Select a route configured for annual assessments")
    path = Path(h.safe_path(selection))
    require(path.is_relative_to(assessments.ROOT), "Select a private assessment under sandbox/assessments/")
    fs._require_generated_path(project, path, label="Private assessment")
    issues = private_path_issues(site, source=selection, project=project)
    require(not issues, "; ".join(issues))
    if layout == "practical-exams":
        edition, kind, source, relative, file_sha = exam_output(workspace, path, expected, repository)
        fs._require_generated_path(project, source, label="Retained exam PDF")
        media_type = "application/pdf"
    else:
        edition, kind, relative, media_type = assessments.export_selection(path)
        source, file_sha = path, expected
    actual, size, _ = workspace.read(source.as_posix(), publication.MAX_FILE)
    require(actual == file_sha and size > 0, "Assessment bytes differ from the selection or the output is empty")
    entry = {"path": h.safe_path(relative), "role": "output", "sha256": actual, "bytes": size, "media_type": media_type}
    result = {"assessment": {"academic_year": edition.academic_year, "session": edition.session, "id": edition.slug,
                             "version": edition.version, "language": edition.language, "kind": kind},
              "selection_sha256": expected, "source": source.as_posix(), "audience": "private"}
    manifest_sha = None
    if route["publication_policy"]:
        policy = route["publication_policy"]
        require("private" in policy["targets"][route["target"]]["audiences"], "Target does not admit private assessments")
        code = fingerprint(Path(__file__).parent)
        require(code["available"], "Producer package code cannot be fingerprinted safely")
        identity = publication.digest(publication.canonical(result["assessment"]))
        document = {"kind": "gacontext.product-manifest", "schema_version": 1,
                    "producer": {"name": "unaltraweb", "version": __version__, "revision": "sha256:" + code["sha256"]},
                    "project_id": repository["slug"], "product_id": f"{edition.slug}-{kind}-{identity[:24]}",
                    "audience": "private", "files": [entry]}
        if layout == "practical-exams":
            document["native"] = {"format": "private-exam-pdf", "manifest_sha256": expected}
        publication.shape(document, "product-publication-v1.schema.json")
        manifest_sha = publication.digest(publication.canonical(document))
        result.update(product_manifest=document, manifest_sha256=manifest_sha, product_id=document["product_id"])
    result["files"] = [{**entry, "destination": destination(route, entry, manifest_sha)}]
    result["release_manifest_asset"] = GitHub.asset_name("product.json", manifest_sha, manifest_sha) if route["driver"] == "github-release" else None
    return result


def plan(project: Path, function: str = "", *, expected_sha256: str = "", manifest: str = "",
         manifest_sha256: str = "", assessment: str = "", assessment_sha256: str = "") -> dict:
    from .site_tools import site_profile

    fs._require_git_root(project)
    with closing(h.Workspace(str(project))) as workspace:
        _, _, site_raw = workspace.read("_config.yml", h.MAX_MANIFEST_BYTES, collect=True)
        site = yaml_mapping(site_raw.decode())
        require(site_profile(site) == "unaltremanual", "Select an unaltremanual workspace")
        tracked, ignored = fs._git_state(project, Path(CONFIG))
        require(tracked and not ignored, f"Select a versioned {CONFIG} in this manual")
        sha, _, raw = workspace.read(CONFIG, h.MAX_MANIFEST_BYTES, collect=True)
        require(not expected_sha256 or sha == expected_sha256, "Manual product policy differs from its reviewed SHA-256")
        config = h.parse_json(raw)
        publication.shape(config, SCHEMA)
        routes, repository = resolve_routes(project, config)
        require(not function or function in routes, "No route for this product function")
        require(bool(manifest) == bool(manifest_sha256), "Select both the product manifest and its SHA-256")
        require(bool(assessment) == bool(assessment_sha256), "Select both the assessment and its SHA-256")
        require(not (manifest and assessment), "Select one manifest or assessment at a time")
        result = {"ok": True, "read_only": True, "publication_performed": False, "credentials_resolved": False,
                  "config": CONFIG, "config_sha256": sha, "consumer_repository": repository,
                  "routes": {function: routes[function]} if function else routes}
        if manifest or assessment:
            require(function and expected_sha256, "Planning files requires a function and the reviewed policy SHA-256")
        if manifest:
            result.update(selected_files(workspace, project, routes[function], repository, function, manifest, manifest_sha256))
        if assessment:
            result.update(selected_assessment(workspace, project, routes[function], repository, site, assessment, assessment_sha256))
        workspace.recheck()
        return result
