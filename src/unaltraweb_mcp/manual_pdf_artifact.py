"""Read an explicitly retained manual PDF without inventing build provenance."""
from pathlib import Path
from urllib.parse import urlsplit

from . import manual_pdf_preview as fs
from .artifact_publication import HASH, h, require, shape
from .editorial_sources import yaml_mapping
from .manual_release import validate_selector


def artifact(workspace, project, route, manifest):
    """Adapt the builder's exact manifest, not a practice/ZIP receipt."""
    if route["source_kind"] == "manual-pdf-observed-v1":
        return observed(workspace, project, route, manifest)
    from .practice_pdf import _manual_builder
    from .cli import find_factory_dir

    require(route["format"] == "pdf", "A manual is an independent PDF product")
    _, _, raw = workspace.read("_config.yml", 1024**2, collect=True)
    config = yaml_mapping(raw.decode("utf-8"))
    require(config.get("unaltraweb", {}).get("site_profile") == "unaltremanual",
            "Select a manual consumer, not the Web core")
    require(isinstance(manifest, dict) and isinstance(manifest.get("language"), str)
            and type(manifest.get("draft")) is bool
            and isinstance(manifest.get("fingerprint"), str) and HASH.fullmatch(manifest["fingerprint"]),
            "Invalid native manual manifest identity")
    selector = validate_selector(manifest.get("release_selector"))
    require(manifest.get("release_channel") == ("latest" if selector == "latest" else "stable"),
            "Native manual selector/channel disagree")
    sources = manifest.get("source_files")
    require(isinstance(sources, list) and 1 <= len(sources) <= 2000
            and len(set(sources)) == len(sources), "Native manual source inventory is missing or ambiguous")
    for source in sources:
        h.safe_path(source)
    retained_export = route["source_kind"] == "manual-pdf-export-v1"
    if retained_export:
        # A separate original export is not the configured current build. Bind
        # its literal manifest/PDF paths; never rewrite or impersonate the latter.
        directory = Path(h.safe_path(route["receipt"])).parent
        require(directory.parts[0] == "tmp" and len(directory.parts) >= 3
                and directory.name == manifest["language"] and Path(route["receipt"]).name == "manifest.json",
                "Select an explicit retained native export under tmp/<export>/<language>/manifest.json")
        for key in ("pdf", "cover", "public_pdf", "public_cover"):
            h.safe_path(manifest.get(key))
        require(Path(manifest["pdf"]).parent == directory and manifest["pdf"].endswith(".pdf")
                and Path(manifest["cover"]).parent == directory and manifest["cover"].endswith(".png"),
                "Native export PDF/cover must belong to its exact retained manifest directory")
        fs._require_generated_path(project, directory, label="Retained native manual export")
    else:
        factory = find_factory_dir()
        require(factory is not None, "Native manual intake requires the original factory assets")
        builder = _manual_builder(factory)
        paths = builder.artifact_paths(project, config, manifest["language"])
        expected_manifest = paths["manifest"].relative_to(project).as_posix()
        require(route["receipt"] == expected_manifest, "Select the exact native manual build manifest")
        for key in ("pdf", "cover", "public_pdf", "public_cover"):
            require(manifest.get(key) == paths[key].relative_to(project).as_posix(),
                    "Native manual paths differ from the consumer configuration")
        fs._require_generated_path(project, paths["build_dir"].relative_to(project), label="Native manual PDF")
    signature = (manifest.get("artifacts") or {}).get("pdf")
    require(isinstance(signature, dict) and set(signature) == {"sha256", "size"}
            and isinstance(signature["sha256"], str) and HASH.fullmatch(signature["sha256"])
            and type(signature["size"]) is int and 0 < signature["size"] < 2 * 1024**3,
            "Native manual PDF signature is missing")
    source = manifest["pdf"]
    row = {"path": Path(source).name, "bytes": signature["size"], "sha256": signature["sha256"]}
    metadata = {"kind": "unaltraweb.manual-pdf-artifact", "schema_version": 1,
                "native_manifest": route["receipt"], "native_manifest_sha256": route["receipt_sha256"],
                "language": manifest["language"], "release_selector": selector,
                "source_fingerprint": manifest["fingerprint"], "source_files": sources,
                 "draft": manifest["draft"], "freshness_revalidated": False,
                 "human_approval_granted": False, "scientific_validation_performed": False,
                 **({"intake": "explicit-retained-native-export", "configured_current_build_selected": False}
                    if retained_export else {})}
    return {"row": row, "source": source, "metadata": metadata}


def observed(workspace, project, route, request):
    """Transport a selected observed copy, never promote it to a native build."""
    shape(request, "observed-manual-pdf-v1.schema.json")
    tracked, ignored = fs._git_state(project, Path(route["receipt"]))
    require(tracked and not ignored, "Observed manual selection must be a versioned, non-ignored request")
    _, _, raw = workspace.read("_config.yml", 1024**2, collect=True)
    config = yaml_mapping(raw.decode("utf-8"))
    require(config.get("unaltraweb", {}).get("site_profile") == "unaltremanual",
            "Select a manual consumer, not the Web core")
    url = urlsplit(request["source_url"])
    require(url.scheme == "https" and url.hostname and not url.username and not url.password
            and not url.query and not url.fragment
            and not any(char.isspace() or ord(char) < 32 for char in request["source_url"]),
            "Observed provenance requires a plain credential-free HTTPS source URL")
    source = request["pdf"]
    path = Path(h.safe_path(source["path"]))
    require(path.parts[0] in {"sandbox", "tmp"} and len(path.parts) >= 3 and path.suffix == ".pdf",
            "Select an ignored retained observed PDF, not a public asset or source")
    fs._require_generated_path(project, path, label="Retained observed manual PDF")
    observation = request["observation"]
    h.safe_path(observation["path"])
    actual, size, _ = workspace.read(observation["path"], 1024**2)
    require((actual, size) == (observation["sha256"], observation["bytes"]),
            "Original observed provenance differs from its selected bytes")
    metadata = {
        "kind": "unaltraweb.observed-manual-pdf-artifact", "schema_version": 1,
        "selection_request": route["receipt"], "selection_request_sha256": route["receipt_sha256"],
        "language": request["language"], "edition_label": request["edition_label"],
        "source_url": request["source_url"], "original_observation": observation,
        "build_commit": None, "build_receipt": None, "native_build_lineage_known": False,
        "provenance": "caller-selected-observed-copy", "remote_acquisition_repeated": False,
        "observation_claims_recertified": False, "freshness_revalidated": False,
        "human_approval_granted": False, "scientific_validation_performed": False,
    }
    return {"row": {"path": path.name, "bytes": source["bytes"], "sha256": source["sha256"]},
            "source": path.as_posix(), "metadata": metadata, "native_format": "unaltraweb-observed-manual-pdf-v1"}
