"""Restore and track the independent CMS module catalog in a developer checkout."""

import base64
import io
import json
import shutil
import tarfile
import tempfile
from typing import Any
from pathlib import Path

from caraer_cli.api.client import CaraerApiClient
from caraer_cli.project.schema import ProjectConfig
from caraer_cli.project.modules_codegen import generate_module_types
from caraer_cli.project.paths import modules_dir
from caraer_cli.project.state import load_state, save_state


def read_source(client: CaraerApiClient, app_uuid: str, *, download: bool) -> dict[str, Any]:
    data = client.request("GET", f"/api/v2/apps/{app_uuid}/cms-modules/source",
                          params={"download": str(download).lower()}).get("data")
    if not isinstance(data, dict) or not isinstance(data.get("version"), str):
        raise ValueError("Could not read the CMS catalog revision.")
    if not isinstance(data.get("modules"), list) or not all(isinstance(n, str) for n in data["modules"]):
        raise ValueError("Could not read the CMS catalog module names.")
    return data


def baseline(root: Path, app_uuid: str | None) -> str:
    saved = load_state(root).get("cmsCatalog") or {}
    return saved.get("version", "") if saved.get("appUuid") == app_uuid else ""


def remember(root: Path, app_uuid: str, version: str) -> None:
    state = load_state(root)
    state["cmsCatalog"] = {"appUuid": app_uuid, "version": version}
    save_state(root, state)


def restore(root: Path, config: ProjectConfig, app_uuid: str, data: dict[str, Any], *,
            replace_package_dependencies: bool = False) -> None:
    version = data["version"]
    if version:
        directory = modules_dir(root, config.srcDir)
        if root.resolve() not in directory.resolve().parents or directory.is_symlink():
            raise ValueError("Invalid module directory.")
        directory.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
            staged = Path(temp) / "modules"
            staged.mkdir()
            raw = base64.b64decode(data["tarballBase64"], validate=True)
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
                manifest = archive.getmember("package/package.json")
                if not manifest.isfile() or manifest.size > 4 * 1024 * 1024:
                    raise ValueError("Invalid CMS package manifest.")
                package = json.load(archive.extractfile(manifest))
                if (package["name"], package["version"]) != (data["package"], version):
                    raise ValueError("CMS package does not match the catalog.")
                dependencies = package.get("dependencies", {})
                if not isinstance(dependencies, dict):
                    raise ValueError("Invalid CMS package dependencies.")
                total = 0
                for member in archive:
                    if not member.name.startswith("package/modules/") or member.isdir():
                        continue
                    relative = member.name.removeprefix("package/modules/")
                    if replace_package_dependencies and any(
                        part in {".git", ".caraer", ".env", ".npmrc"} or part.startswith(".env.")
                        for part in relative.split("/")
                    ):
                        raise ValueError("The CMS package contains a private file that cannot be imported into Git.")
                    if not member.isfile() or any(p in {"", ".", ".."} for p in relative.split("/")) or "\\" in relative:
                        raise ValueError("Invalid path in CMS package.")
                    total += member.size
                    if total > 256 * 1024 * 1024:
                        raise ValueError("CMS source exceeds the checkout limit.")
                    target = staged / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as output:
                        shutil.copyfileobj(archive.extractfile(member), output)
            names = {
                child.name for child in staged.iterdir()
                if child.is_dir() and not child.name.startswith("_") and any(
                    (child / entry).is_file() for entry in ("index.astro", child.name + ".astro")
                )
            }
            if names != set(data["modules"]):
                raise ValueError("CMS package module entries differ from the registered catalog.")
            from caraer_cli.project.module_layout import restore_groups
            restore_groups(staged, directory, package.get("caraer", {}))
            package_path = root / "package.json"
            shared = (staged / "_shared").is_dir()
            update_package = bool(dependencies) or shared or (replace_package_dependencies and package_path.exists())
            if update_package:
                if package_path.is_symlink():
                    raise ValueError("Invalid project package.json path.")
                project = json.loads(package_path.read_text()) if package_path.exists() else {}
                if replace_package_dependencies:
                    from caraer_cli.project.modules_publish import read_app_dependencies
                    for name in read_app_dependencies(root):
                        project["dependencies"].pop(name)
                project.setdefault("dependencies", {}).update(dependencies)
                if shared:
                    project.setdefault("imports", {}).setdefault("#shared/*", f"./{config.srcDir}/app/modules/_shared/*")
                if package.get("imports", {}).get("#sections/*") == "./modules/*":
                    project.setdefault("imports", {}).setdefault("#sections/*", f"./{config.srcDir}/app/modules/section/*")
                merged = Path(temp) / "package.json"
                merged.write_text(json.dumps(project, indent=2) + "\n")
            old = Path(temp) / "previous"
            if directory.exists():
                directory.rename(old)
            try:
                staged.rename(directory)
                generate_module_types(root, config)
                if update_package:
                    merged.replace(package_path)
            except Exception:
                if directory.exists():
                    shutil.rmtree(directory)
                if old.exists():
                    old.rename(directory)
                raise
    remember(root, app_uuid, version)
