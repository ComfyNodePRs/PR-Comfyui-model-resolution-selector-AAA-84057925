"""Publish this custom node to the Comfy Registry without comfy-cli.

The registry publish flow is two HTTP calls (see comfy-cli ``registry/api.py``):

1. ``POST https://api.comfy.org/publishers/<publisher>/nodes/<node-id>/versions``
   with the node metadata plus the personal access token in the body.
   A 201 response returns ``{"node_version": {...}, "signedUrl": "..."}``.
2. ``PUT <signedUrl>`` with the packaged archive (Content-Type: application/zip).

The archive is ``git ls-files`` filtered through ``.comfyignore``, exactly like
``comfy node publish`` builds it, so local and published packages match.

Usage:
    set COMFY_REGISTRY_TOKEN=...        # or pass --token
    python tools/publish_registry.py --publisher <publisher-id> [--dry-run]
                                      [--changelog "text"] [--version 1.2.0]

``--dry-run`` prints the request body (token redacted) and the archive listing
without calling the network.
"""

from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_BASE = os.environ.get("COMFY_REGISTRY_API", "https://api.comfy.org")
TIMEOUT = 60


def load_pyproject(root: str) -> dict:
    with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)


def read_comfyignore(root: str) -> list[str]:
    path = os.path.join(root, ".comfyignore")
    if not os.path.exists(path):
        return []
    patterns: list[str] = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            patterns.append(line.replace("\\", "/").lstrip("/"))
    return patterns


def is_ignored(rel_path: str, patterns: list[str]) -> bool:
    """Match a repo-relative POSIX path against .comfyignore patterns.

    A pattern matches the file itself or any of its parent directories, and
    supports ``*``/``?`` globs plus a trailing ``/`` for directories.
    """
    parts = rel_path.split("/")
    candidates = ["/".join(parts[: i + 1]) for i in range(len(parts))]
    for pattern in patterns:
        target = pattern.rstrip("/")
        for candidate in candidates:
            if fnmatch.fnmatchcase(candidate, target):
                return True
    return False


def git_files(root: str) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout
    return [p.replace("\\", "/") for p in out.decode("utf-8").split("\0") if p]


def build_archive(root: str, patterns: list[str]) -> tuple[bytes, list[str]]:
    files = [p for p in git_files(root) if not is_ignored(p, patterns)]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel_path in files:
            abs_path = os.path.join(root, rel_path.replace("/", os.sep))
            if os.path.exists(abs_path):
                archive.write(abs_path, rel_path)
    return buffer.getvalue(), files


def license_payload(license_field) -> str:
    # Mirrors comfy-cli: the license is a JSON *string* inside the body.
    if isinstance(license_field, str):
        return json.dumps({"text": license_field})
    if isinstance(license_field, dict):
        if license_field.get("file"):
            return json.dumps({"file": license_field["file"]})
        if license_field.get("text"):
            return json.dumps({"text": license_field["text"]})
    return "{}"


def request_body(config: dict, publisher: str, version: str, changelog: str | None) -> dict:
    project = config.get("project", {})
    comfy = config.get("tool", {}).get("comfy", {})
    urls = project.get("urls", {})
    license_field = project.get("license", {})
    # Old-style { text = "..." } / PEP 639 style license = "..." are both handled.
    if isinstance(license_field, str):
        license_text = license_field
    else:
        license_text = license_field.get("text", "")

    dependencies = [str(dep) for dep in project.get("dependencies", []) or []]
    frontend = ""
    for dep in dependencies:
        if dep.lower().startswith("comfyui-frontend-package"):
            frontend = dep
            break

    classifiers = project.get("classifiers", []) or []
    supported_os = [c[len("Operating System :: ") :] for c in classifiers if c.startswith("Operating System :: ")]
    supported_accelerators = [c[len("Environment :: ") :] for c in classifiers if c.startswith("Environment :: ")]
    requires_comfyui = comfy.get("requires-comfyui", comfy.get("requires_comfyui", "")) or ""

    node = {
        "id": project.get("name", ""),
        "description": project.get("description", ""),
        "icon": comfy.get("Icon", comfy.get("icon", "")) or "",
        "name": comfy.get("DisplayName", comfy.get("display_name", "")) or "",
        "license": license_payload(license_field if not isinstance(license_field, str) else {"text": license_text}),
        "repository": urls.get("Repository", "") or "",
        "banner_url": comfy.get("Banner", comfy.get("banner_url", "")) or "",
        "supported_os": supported_os,
        "supported_accelerators": supported_accelerators,
        "supported_comfyui_version": requires_comfyui,
        "supported_comfyui_frontend_version": frontend,
    }
    node_version = {
        "version": version,
        "dependencies": dependencies,
        "supported_os": supported_os,
        "supported_accelerators": supported_accelerators,
        "supported_comfyui_version": requires_comfyui,
        "supported_comfyui_frontend_version": frontend,
    }
    if changelog:
        node_version["changelog"] = changelog
    return {"node": node, "node_version": node_version}


def post_json(url: str, payload: dict) -> tuple[int, dict | str]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "dsh-publisher"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read().decode("utf-8", "replace")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def put_file(url: str, blob: bytes) -> tuple[int, str]:
    request = urllib.request.Request(
        url,
        data=blob,
        method="PUT",
        headers={"Content-Type": "application/zip", "User-Agent": "dsh-publisher"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT * 3) as response:
            return response.status, response.read().decode("utf-8", "replace")[:400]
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")[:400]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publisher", help="Publisher id from registry.comfy.org (text after @)")
    parser.add_argument("--token", default=os.environ.get("COMFY_REGISTRY_TOKEN", ""))
    parser.add_argument("--changelog", default="")
    parser.add_argument("--version", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    config = load_pyproject(ROOT)
    publisher = args.publisher or config.get("tool", {}).get("comfy", {}).get("PublisherId", "")
    version = args.version or config.get("project", {}).get("version", "1.0.0")
    if not publisher:
        print("error: no --publisher and no [tool.comfy] PublisherId", file=sys.stderr)
        return 2

    patterns = read_comfyignore(ROOT)
    archive, files = build_archive(ROOT, patterns)
    payload = request_body(config, publisher, version, args.changelog or None)

    print(f"publisher : {publisher}")
    print(f"node id   : {payload['node']['id']}")
    print(f"version   : {version}")
    print(f"archive   : {len(archive)} bytes, {len(files)} files")
    for rel in files:
        print(f"  + {rel}")

    if args.dry_run:
        redacted = dict(payload)
        print("\nrequest body (dry run):")
        print(json.dumps(redacted, indent=2, ensure_ascii=False))
        return 0

    if not args.token:
        print("error: no API key (set COMFY_REGISTRY_TOKEN or pass --token)", file=sys.stderr)
        return 2

    url = f"{API_BASE}/publishers/{publisher}/nodes/{payload['node']['id']}/versions"
    body = {"personal_access_token": args.token, **payload}
    status, response = post_json(url, body)
    print(f"\ncreate version -> HTTP {status}")
    if status != 201:
        safe = str(response).replace(args.token, "<redacted>")
        print(safe[:2000], file=sys.stderr)
        return 1

    signed_url = response.get("signedUrl") or response.get("signed_url")
    if not signed_url:
        print("error: no signedUrl in response", file=sys.stderr)
        print(str(response)[:1000], file=sys.stderr)
        return 1

    status, text = put_file(signed_url, archive)
    print(f"upload archive -> HTTP {status} {text[:200]}")
    if status not in (200, 201, 204):
        return 1

    print(f"\nPublished {payload['node']['id']} {version}")
    print(f"https://registry.comfy.org/nodes/{payload['node']['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
