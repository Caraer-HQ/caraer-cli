"""Git operations for an explicitly linked app. Never resets a checkout."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

from caraer_cli.api import repository as api
from caraer_cli.project.paths import app_manifest_path, modules_dir
from caraer_cli.project.schema import load_workspace
from caraer_cli.project import module_checkout


def git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise ValueError("Git is required for repository-linked apps.") from exc
    if result.returncode:
        # Remote diagnostics can include credentials embedded in a local origin URL.
        raise ValueError(f"Git {args[0]} failed. Check your checkout, branch and GitHub access.")
    return result.stdout.strip()


def repository_name(url: str) -> str:
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?", url, re.I)
    return match.group(1).lower() if match else ""


def app_root(checkout: Path, info: dict, app_uuid: str) -> Path:
    root = (checkout / info["path"]).resolve()
    if not root.is_relative_to(checkout.resolve()):
        raise ValueError("Linked folder is outside the checkout.")
    if (root / "caraer.json").is_symlink() or root != (checkout.resolve() / info["path"]):
        raise ValueError("A linked app folder and manifest must be regular Git paths.")
    config = load_workspace(root)
    if config.appUuid != app_uuid or not (root / config.srcDir).resolve().is_relative_to(root):
        raise ValueError("The selected repository folder is not the linked app workspace.")
    return root


def clean_validation(root: Path) -> bool:
    # A Git-local hint only controls type generation. Release authorization is always remote.
    if not any((p / ".git").exists() for p in (root, *root.parents)):
        return False
    try:
        config = load_workspace(root)
        return bool(config.appUuid) and git(root, "config", "--local", "--get", f"caraer.app-{config.appUuid}.linked") == "true"
    except (ValueError, FileNotFoundError):
        return False


def mark_checkout(root: Path, app_uuid: str, enabled: bool) -> None:
    git(root, "config", "--local", f"caraer.app-{app_uuid}.linked", "true" if enabled else "false")


def verify_checkout(checkout: Path, info: dict, *, release=False) -> str:
    if repository_name(git(checkout, "config", "--get", "remote.origin.url")) != info["repository"].lower():
        raise ValueError("The checkout origin does not match the linked repository.")
    if git(checkout, "branch", "--show-current") != info["branch"] or git(checkout, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"):
        raise ValueError("Use a clean checkout of the linked release branch. Save your changes first.")
    sha = git(checkout, "rev-parse", "HEAD")
    if release and sha != info["head"]:
        raise ValueError("The local commit differs from the release branch. Pull or merge your changes first.")
    return sha


def pull(client, app_uuid: str, *, directory=None, file=None, existing_app_file=None) -> dict:
    info = api.request(client, app_uuid)
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", info["repository"]):
        raise ValueError("Invalid linked repository name.")
    url = f"https://github.com/{info['repository']}.git"
    if file or existing_app_file and not directory:
        candidate = Path(file or existing_app_file).resolve()
        candidate = candidate if candidate.is_dir() else candidate.parent
    else:
        candidate = Path.cwd()
    if directory:
        checkout = Path(directory).resolve()
    else:
        try:
            checkout = Path(git(candidate, "rev-parse", "--show-toplevel"))
            if repository_name(git(checkout, "config", "--get", "remote.origin.url")) != info["repository"].lower():
                raise ValueError("Different repository.")
        except ValueError:
            if file:
                raise ValueError("Pass --dir to clone a linked app into a new checkout.") from None
            checkout = Path.cwd() / info["repository"].split("/")[1]
    if checkout.exists() and any(checkout.iterdir()):
        if Path(git(checkout, "rev-parse", "--show-toplevel")).resolve() != checkout.resolve():
            raise ValueError("Choose the repository root or an empty directory.")
        verify_checkout(checkout, info)
        git(checkout, "fetch", "--no-tags", "origin", f"refs/heads/{info['branch']}")
        if git(checkout, "rev-parse", "FETCH_HEAD") != info["head"]:
            raise ValueError("The release branch moved during pull. Run pull again.")
        prefix = "" if info["path"] == "." else info["path"] + "/"
        manifest = json.loads(git(checkout, "show", "FETCH_HEAD:" + prefix + "caraer.json"))
        if manifest.get("appUuid") != app_uuid:
            raise ValueError("The new commit no longer identifies the linked app.")
        git(checkout, "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD")
        git(checkout, "merge", "--ff-only", "FETCH_HEAD")
    else:
        checkout.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=checkout.parent) as temp:
            clone = Path(temp) / "checkout"
            git(checkout.parent, "clone", "--single-branch", "--branch", info["branch"], "--", url, str(clone))
            verify_checkout(clone, info, release=True)
            app_root(clone, info, app_uuid)
            clone.rename(checkout)
    root = app_root(checkout, info, app_uuid)
    config = load_workspace(root)
    mark_checkout(checkout, app_uuid, True)
    return {"appUuid": app_uuid, "root": str(root), "app_file": str(app_manifest_path(root, config.srcDir)),
            "repository": info["repository"], "sourceCommit": info["head"],
            "registeredCatalog": info.get("registeredCatalog"), "needsReconciliation": info.get("needsReconciliation", False)}


def prepare_review(client, app_uuid: str, root: Path, destination: Path, info: dict | None) -> dict:
    """Import into a separate Git worktree rooted at the last verified baseline."""
    checkout = Path(git(root, "rev-parse", "--show-toplevel"))
    if destination.resolve().is_relative_to(checkout.resolve()) or destination.exists():
        raise ValueError("Choose a new worktree directory outside the existing checkout.")
    if info:
        if repository_name(git(checkout, "config", "--get", "remote.origin.url")) != info["repository"].lower():
            raise ValueError("Checkout origin differs from the linked repository.")
        base = info["baselineCommit"]
        folder = info["path"]
    else:
        base = git(checkout, "rev-parse", "HEAD")
        folder = str(root.relative_to(checkout))
    token = api.user_token(client, app_uuid) if info else None
    data = client.request("GET", f"/api/v2/apps/{app_uuid}/cms-modules/source", github_user_token=token)["data"]
    if not data.get("version"):
        raise ValueError("There is no published module package to reconcile.")
    branch = "caraer/reconcile-" + uuid.uuid4().hex[:12]
    git(checkout, "worktree", "add", "-b", branch, str(destination.resolve()), base)
    review = app_root(destination, {"path": folder}, app_uuid)
    if any(p.is_symlink() for p in review.rglob("*")):
        raise ValueError("Review the repository symlinks before importing module source.")
    config = load_workspace(review)
    # Keep Git-only documentation and test assets that are outside the npm package contract.
    from caraer_cli.project.modules_publish import stage_package
    from caraer_cli.project.modules_sync import discover_local_modules
    directory = modules_dir(review, config.srcDir)
    with tempfile.TemporaryDirectory() as temp:
        published = set()
        if any(m.config for m in discover_local_modules(review, config)):
            stage, _ = stage_package(review, config, app_name=config.name, version=data["version"],
                                     destination=Path(temp) / "old")
            published = {p.relative_to(stage / "modules") for p in (stage / "modules").rglob("*") if p.is_file()}
        from caraer_cli.project.module_layout import published_path
        extra = {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*")
                 if p.is_file() and not p.is_symlink() and published_path(directory, p) not in published}
        module_checkout.restore(review, config, app_uuid, data, replace_package_dependencies=True)
        for relative, content in extra.items():
            dest = directory / relative
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
    return {"branch": branch, "directory": str(destination.resolve()), "catalog": data["version"],
            "next": "Review and commit the module import, merge this commit into the release branch, then accept its SHA."}
