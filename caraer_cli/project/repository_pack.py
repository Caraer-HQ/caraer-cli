"""Build release inputs offline from an immutable GitHub zipball.

Invoked by the backend with an installed CLI interpreter (-I). The repository
is data: no build hooks, npm install, or repository scripts are run here.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import stat
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

from caraer_cli.api.projects import pack_project_archive
from caraer_cli.project.modules_publish import build_package_json, stage_package, validate_packed_asset_imports
from caraer_cli.project.modules_sync import discover_local_modules
from caraer_cli.project.schema import load_workspace
from caraer_cli.project.validate_app import validate_local_app

LIMIT = 64 * 1024 * 1024


def safe_parts(value: str) -> tuple[str, ...]:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("Invalid repository-relative path.")
    parts = value.split("/")
    if any(p in {"", ".", ".."} for p in parts):
        raise ValueError("Invalid repository-relative path.")
    return tuple(parts)


def private_path(parts: tuple[str, ...]) -> bool:
    return any(p in {".git", ".caraer", ".npmrc", ".env", "node_modules"}
               or p.startswith(".env.") and p != ".env.example" for p in parts)


def extract_workspace(snapshot: Path, folder: str, root: Path, *, auto_root: bool = False) -> None:
    prefix = () if folder == "." else safe_parts(folder)
    total = 0
    with zipfile.ZipFile(snapshot) as archive:
        if len(archive.infolist()) > 100_000:
            raise ValueError("Repository contains too many entries.")
        if auto_root:
            folders = set()
            for item in archive.infolist():
                if item.filename.endswith("/caraer.json"):
                    parts = safe_parts(item.filename)[1:-1]
                    if not private_path(parts):
                        folders.add("/".join(parts) or ".")
            if len(folders) > 1:
                raise ValueError("Multiple Caraer workspaces. Choose --path explicitly: " + ", ".join(sorted(folders)[:10]))
        for item in archive.infolist():
            if item.is_dir():
                continue
            parts = safe_parts(item.filename)[1:]  # GitHub includes a top-level owner-repo-SHA
            if parts[:len(prefix)] != prefix:
                continue
            parts = parts[len(prefix):]
            if not parts or private_path(parts):
                continue
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError("The linked app folder contains a symbolic link.")
            total += item.file_size
            if total > LIMIT:
                raise ValueError("The linked app folder exceeds 64 MiB.")
            dest = root.joinpath(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source, dest.open("xb") as target:
                shutil.copyfileobj(source, target)


def package_files(blob: bytes) -> dict[str, str]:
    """Compare module source and dependency declarations independently of package version."""
    files = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        for entry in archive:
            if entry.isdir():
                continue
            name = "/".join(safe_parts(entry.name))
            if not entry.isfile() or not name.startswith("package/"):
                raise ValueError("Invalid registry package entry.")
            total += entry.size
            if total > LIMIT:
                raise ValueError("Module source exceeds 64 MiB.")
            if name == "package/package.json":
                dependencies = json.load(archive.extractfile(entry)).get("dependencies") or {}
                if dependencies:
                    files["package.json dependencies"] = json.dumps(dependencies, sort_keys=True)
            elif name.startswith("package/modules/"):
                files[name.removeprefix("package/")] = hashlib.sha256(archive.extractfile(entry).read()).hexdigest()
    return files


def project_files(archive: Path) -> dict[str, str]:
    result = {}
    with zipfile.ZipFile(archive) as z:
        if sum(item.file_size for item in z.infolist()) > LIMIT:
            raise ValueError("Deployed source exceeds 64 MiB.")
        src = json.loads(z.read("caraer.json")).get("srcDir", "src") if "caraer.json" in z.namelist() else "src"
        safe_parts(src)
        for entry in z.infolist():
            if entry.is_dir():
                continue
            name = entry.filename
            if name.startswith(src + "/app/modules/") or "/.build/" in name:
                continue
            if name == "caraer.json" or name.startswith(src + "/"):
                if not private_path(safe_parts(name)):
                    result[name] = hashlib.sha256(z.read(entry)).hexdigest()
    return result


def environment_keys(archive: Path) -> list[str]:
    with zipfile.ZipFile(archive) as z:
        if ".env" not in z.namelist():
            return []
        if z.getinfo(".env").file_size > 1024 * 1024:
            raise ValueError("Deployed .env exceeds 1 MiB.")
        names = re.findall(rb"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", z.read(".env"), re.M)
        return sorted({name.decode("ascii") for name in names})


def differences(left: dict, right: dict) -> list[str]:
    return sorted(key for key in left.keys() | right.keys() if left.get(key) != right.get(key))


def prepare(directory: Path) -> None:
    request = json.loads((directory / "request.json").read_text())
    root = directory / "workspace"
    root.mkdir()
    extract_workspace(directory / "source.zip", request["path"], root, auto_root=request.get("autoRoot") == "true")
    if not (root / "caraer.json").is_file():
        raise ValueError("No caraer.json in the selected folder. Choose --path or initialize a separate workspace "
                         "with 'caraer apps init --app-uuid APP_UUID', review it and commit its manifest.")
    raw = json.loads((root / "caraer.json").read_text())
    src = raw.get("srcDir", "src")
    safe_parts(src)
    if raw.get("appUuid") != request["appUuid"]:
        raise ValueError("Commit caraer.json with the selected appUuid in the linked folder.")
    config = load_workspace(root)
    if "manifestContext" in request:
        from caraer_cli.apps_local import load_local_app, sanitize_remote_app_payload
        from caraer_cli.project.app_bars_sync import stamp_app_bar_identities
        from caraer_cli.project.marketplace_assemble import assemble_local_manifest
        from caraer_cli.project.paths import app_manifest_path
        from caraer_cli.project.state import save_state

        context = request["manifestContext"]
        save_state(root, {"functions": context["functions"]})
        local = load_local_app(app_manifest_path(root, config.srcDir))
        manifest = assemble_local_manifest(root, config, local, resolve_functions=True, strict_function_refs=True)
        if manifest.get("appBars"):
            manifest["appBars"] = stamp_app_bar_identities(manifest["appBars"], context["appBars"])
        (directory / "creator.json").write_text(json.dumps(sanitize_remote_app_payload(manifest)))
        return
    report = validate_local_app(root, generate_files=False)
    if not report.ok:
        raise ValueError("Workspace validation failed: " + "; ".join(i.message for i in report.issues[:5]))
    project = pack_project_archive(root, config)
    project.rename(directory / "project.zip")
    modules = []
    packed_files = {}
    found = discover_local_modules(root, config)
    if found or request.get("retireLastModule") == "true":
        staged = directory / "stage"
        if found:
            staged, local = stage_package(root, config, app_name=config.name, version=request["version"], destination=staged)
            package = json.loads((staged / "package.json").read_text())
        else:
            local = []
            staged.mkdir()
            package = build_package_json(config.name, request["version"], local)
        manifest = staged / "package.json"
        package["name"] = request["package"]
        manifest.write_text(json.dumps(package, indent=2) + "\n")
        packed = directory / "package.tgz"
        with tarfile.open(packed, "w:gz") as archive:
            for file in sorted(staged.rglob("*")):
                if file.is_file():
                    archive.add(file, arcname=str(PurePosixPath("package") / file.relative_to(staged)))
        validate_packed_asset_imports(packed)
        packed_files = package_files(packed.read_bytes())
        modules = [m.to_manifest_entry() for m in local]
    current = directory / "catalog.tgz"
    deployed = directory / "deployed.zip"
    changed = differences(package_files(current.read_bytes()), packed_files) if current.exists() else []
    project_diff = differences(project_files(deployed), project_files(directory / "project.zip")) if deployed.exists() else []
    (directory / "result.json").write_text(json.dumps({
        "modules": modules, "moduleDifferences": changed, "projectDifferences": project_diff,
        "environmentKeys": environment_keys(deployed) if deployed.exists() else [],
    }))


if __name__ == "__main__":
    try:
        prepare(Path(sys.argv[1]).resolve())
    except (ValueError, KeyError, OSError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(str(error)[:800], file=sys.stderr)
        sys.exit(1)
