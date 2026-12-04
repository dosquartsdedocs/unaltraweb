"""Receipt-bound manual links and an offline/explicit-public Pages audit.

No S3 client or credentials here. Transfers and optional anonymous byte checks
use the existing artifact publication/transport implementation.
"""
import argparse
from contextlib import closing
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit

from .artifact_publication import DELIVERY_LAYOUTS, HASH, MAX_FILE, MANUAL_RECEIPTS, h, require
from .editorial_sources import strict_json, yaml_mapping

CATALOGUE = "_data/manual_downloads.json"
FIELDS = {"visibility", "filename", "bytes", "sha256", "product_manifest_sha256", "publication_receipt_sha256"}


def validate_entry(entry):
    require(isinstance(entry, dict) and entry.get("visibility") in {"private", "public"},
            "Explicit manual download visibility is required")
    public = entry["visibility"] == "public"
    require(set(entry) == FIELDS | ({"url"} if public else set()), "Unknown manual link fields; no credentials or private URLs")
    require(isinstance(entry["filename"], str) and h.safe_path(entry["filename"]) == entry["filename"]
            and Path(entry["filename"]).name == entry["filename"] and entry["filename"].endswith(".pdf"),
            "Manual download must retain its original PDF filename")
    require(type(entry["bytes"]) is int and 0 < entry["bytes"] <= MAX_FILE, "Invalid manual download size")
    for key in ("sha256", "product_manifest_sha256", "publication_receipt_sha256"):
        require(isinstance(entry[key], str) and HASH.fullmatch(entry[key]), "Invalid manual link byte/receipt pin")
    if public:
        require(isinstance(entry["url"], str), "Public download URL must be text")
        url = urlsplit(entry["url"])
        require(url.scheme == "https" and url.hostname and not url.username and not url.password
                and not url.query and not url.fragment
                and not any(char.isspace() or ord(char) < 32 for char in entry["url"]),
                "Only a plain credential-free HTTPS download URL is allowed")
    return entry


def site_entry(project, prepared, receipt_path, receipt_sha256):
    """Project a verified original transport receipt, never perform an upload."""
    manifest = prepared["manifest"]
    native_format = manifest.get("native", {}).get("format")
    require(native_format in MANUAL_RECEIPTS,
            "Select an independent manual PDF, not a practice/ZIP product")
    layout = prepared["publication"].get("delivery_layout", "named-v1")
    require(isinstance(layout, str) and layout in DELIVERY_LAYOUTS,
            "Unsupported manual receipt delivery layout; scoped needs a separately qualified adapter")
    with closing(h.Workspace(str(project))) as workspace:
        actual, _, raw = workspace.read(h.safe_path(receipt_path), 1024**2, collect=True)
        require(isinstance(receipt_sha256, str) and HASH.fullmatch(receipt_sha256) and actual == receipt_sha256,
                "Publication receipt differs from its reviewed bytes")
        receipt = strict_json(raw.decode("utf-8"))
        require(receipt.get("kind") == MANUAL_RECEIPTS[native_format] and receipt.get("schema_version") == 1
                and receipt.get("ok") is True and receipt.get("verified") is True, "Select a verified native manual transport receipt")
        require(all(receipt.get(field, layout) == layout for field in ("layout", "delivery_layout")),
                "Publication receipt has a conflicting delivery layout")
        for key, expected in {
            "artifact_id": prepared["artifact_id"], "config_sha256": prepared["config_sha256"],
            "manifest_sha256": prepared["manifest_sha256"], "project_id": manifest["project_id"],
            "audience": manifest["audience"], **prepared["publication"],
        }.items():
            require(receipt.get(key) == expected, "Publication receipt belongs to a different source/destination/policy")
        output, = [row for row in manifest["files"] if row["role"] == "output"]
        rows = [row for row in receipt["files"] if row.get("path") == output["path"]]
        require(len(rows) == 1 and rows[0].get("verified") is True
                and all(rows[0].get(key) == output[key] for key in ("bytes", "sha256", "media_type")),
                "Publication receipt does not verify the selected manual bytes")
        row, target = rows[0], receipt["destination"]
        require(target["driver"] == "s3", "Manual downloads use the exact consumer S3 target")
        key = target["prefix"] + "/" + output["path"] if layout == "files-v1" else (
            target["prefix"] + "/named/v1/" + manifest["project_id"] + "/" + manifest["product_id"]
            + "/" + prepared["manifest_sha256"] + "/" + output["path"])
        require(row.get("locator") == key, "Receipt object key differs from the native selected destination")
        access = row.get("access", {})
        entry = {"visibility": target["visibility"], "filename": output["path"],
                 "bytes": output["bytes"], "sha256": output["sha256"],
                 "product_manifest_sha256": prepared["manifest_sha256"], "publication_receipt_sha256": receipt_sha256}
        if target["visibility"] == "private":
            require(prepared["publication"]["storage_profile"] == "authenticated-private-v1"
                    and all(access.get(field) is True for field in ("authenticated_read_verified", "native_object_acl_private", "bucket_policy_private"))
                    and access.get("public_url") is None and access.get("anonymous_read_verified") is False,
                    "Private manuals need authenticated byte/header/ACL verification, never an object URL")
        else:
            url = target["endpoint"].rstrip("/") + "/" + target["bucket"] + "/" + quote(key, safe="/")
            require(prepared["publication"]["storage_profile"] == "anonymous-delivery-v1"
                    and access.get("anonymous_read_verified") is True and access.get("anonymous_status") == 200
                    and access.get("anonymous_method") == "GET" and access.get("public_url") == url,
                    "A public manual link requires the original exact anonymous readback")
            entry["url"] = url
        workspace.recheck()
    return {"ok": True, "read_only": True, "publication_performed": False, "entry": validate_entry(entry),
            "human_approval_granted": False, "catalogue_updated": False}


def catalogue(workspace, config):
    manual = config.get("unaltraweb", {}).get("manual", {})
    pdf = manual.get("pdf", {})
    mode = pdf.get("delivery", "local-build")
    require(mode in {"local-build", "external"}, "Unknown manual PDF delivery mode")
    if mode == "local-build":
        return mode, {}
    require(config.get("unaltraweb", {}).get("site_profile") == "unaltremanual" and pdf.get("enabled") is True,
            "External delivery requires an explicitly enabled manual PDF configuration")
    languages = pdf.get("languages") or config.get("languages") or [config.get("default_lang", config.get("lang"))]
    require(isinstance(languages, list) and 1 <= len(languages) <= 24
            and all(isinstance(lang, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", lang) for lang in languages)
            and len(set(languages)) == len(languages), "Invalid PDF language selection")
    _, _, raw = workspace.read(CATALOGUE, 1024**2, collect=True)
    data = strict_json(raw.decode("utf-8"))
    require(isinstance(data, dict) and set(data) == {"kind", "schema_version", "languages"}
            and data["kind"] == "unaltraweb.manual-downloads" and type(data["schema_version"]) is int
            and data["schema_version"] == 1 and isinstance(data["languages"], dict)
            and set(data["languages"]) == set(languages), "Manual download catalogue must exactly cover the selected PDF languages")
    for entry in data["languages"].values():
        validate_entry(entry)
    return mode, data["languages"]


class HomeLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.languages, self.downloads = [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if "manual-home" in classes:
            self.languages.append(attrs.get("data-lang"))
        if tag == "a" and "manual-download" in classes:
            self.downloads.append(attrs.get("href"))


def check(project, *, output=None, verify_public=False, expected_mode=None, session=None):
    with closing(h.Workspace(str(project))) as workspace:
        _, _, raw = workspace.read("_config.yml", 1024**2, collect=True)
        config = yaml_mapping(raw.decode("utf-8"))
        mode, entries = catalogue(workspace, config)
        require(expected_mode is None or expected_mode == mode, "Workflow delivery mode differs from the manual source contract")
        fetches, homes = 0, {}
        if verify_public:
            from .artifact_transports import anonymous_check, http_session
            with closing(session or http_session()) as anonymous:
                for entry in entries.values():
                    if entry["visibility"] == "public":
                        anonymous_check(anonymous, entry["url"], {"path": entry["filename"], "media_type": "application/pdf",
                                        "bytes": entry["bytes"], "sha256": entry["sha256"]}, True, named=True)
                        fetches += 1
        if output is not None and mode == "external":
            output = h.safe_path(output)
            files, _ = workspace.inventory(output)
            pdf = config["unaltraweb"]["manual"]["pdf"]
            for lang in entries:
                path = h.safe_path(str(pdf.get("output") or "assets/pdf/manual-{lang}.pdf").replace("{lang}", lang))
                require(path not in files, "External manual PDF must not be copied into Pages")
            for path in sorted(files):
                if not path.endswith(".html"):
                    continue
                _, _, raw = workspace.read(output + "/" + path, 8 * 1024**2, collect=True)
                parser = HomeLinks()
                parser.feed(raw.decode("utf-8"))
                if not parser.languages:
                    continue
                require(len(parser.languages) == 1 and parser.languages[0] in entries, "Unknown or ambiguous rendered manual home language")
                lang = parser.languages[0]
                entry = entries[lang]
                expected = [entry["url"]] if entry["visibility"] == "public" else []
                require(parser.downloads == expected, "Rendered manual download is missing, private or points to different bytes/destination")
                homes[lang] = homes.get(lang, 0) + 1
            require(set(homes) == set(entries), "Rendered site is missing a configured manual home")
        workspace.recheck()
    return {"ok": True, "mode": mode, "languages": list(entries), "public_fetches": fetches,
            "rendered_home_pages": homes, "credentials_resolved": False, "pdf_builds": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--output-folder")
    parser.add_argument("--verify-public", action="store_true")
    parser.add_argument("--expected-mode", choices=("local-build", "external"))
    args = parser.parse_args(argv)
    try:
        result = check(args.project, output=args.output_folder, verify_public=args.verify_public, expected_mode=args.expected_mode)
    except (ValueError, OSError, TypeError, KeyError, RuntimeError, h.HandoffError):
        print(json.dumps({"ok": False, "error": "Manual delivery refused; retain the exact source, receipt and site. No fallback."}), file=__import__("sys").stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
