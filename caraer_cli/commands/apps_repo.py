"""Manage an app's optional GitHub source."""
from __future__ import annotations

from pathlib import Path

import typer

from caraer_cli.api import apps, repository as api
from caraer_cli.context import AppContext
from caraer_cli.formatters.output import print_data
from caraer_cli.project import repository
from caraer_cli.project.paths import find_project_root
from caraer_cli.project.schema import load_workspace
from caraer_cli.resolve import resolve_app_uuid

repo_app = typer.Typer(help="Manage this app’s optional GitHub repository.", no_args_is_help=True)


def selected(ctx: AppContext, value: str | None) -> str:
    if not value:
        try:
            value = load_workspace(find_project_root()).appUuid
        except FileNotFoundError:
            pass
    return resolve_app_uuid(ctx, value)


def review(ctx: AppContext, uuid: str, action: str, body: dict, dry_run: bool, yes: bool) -> None:
    client = ctx.api_client()
    result = api.request(client, uuid, "POST", action, body)
    print_data(result, ctx.output)
    if dry_run:
        return
    if result["moduleDifferences"]:
        raise typer.BadParameter("Import the current package with 'caraer apps repo reconcile --worktree DIR', review and merge it first.")
    if result["projectDifferences"] and not body.get("acceptProjectDifferences"):
        raise typer.BadParameter("Review the project differences and repeat with --accept-project-differences.")
    if not yes:
        typer.confirm("Use this reviewed commit and CMS revision for the app?", abort=True)
    body = dict(body, apply=True, commit=result["commit"], expectedHead=result["head"],
                expectedCatalog=result["catalog"], expectedBuild=result["activeBuild"])
    print_data(api.request(client, uuid, "POST", action, body), ctx.output)
    try:
        root = find_project_root()
        checkout = Path(repository.git(root, "rev-parse", "--show-toplevel"))
        if repository.repository_name(repository.git(checkout, "config", "--get", "remote.origin.url")) == result["repository"].lower():
            if repository.app_root(checkout, result, uuid) == root:
                repository.mark_checkout(root, uuid, True)
    except (FileNotFoundError, ValueError):
        pass  # Linking is also supported from outside a checkout.



@repo_app.command()
def link(ctx: typer.Context, app_uuid: str, repository: str,
         branch: str | None = typer.Option(None, help="Release branch (defaults to the repository default)."),
         path: str | None = typer.Option(None, help="App folder relative to the repository root. Required for multiple apps."),
         accept_project_differences: bool = False, dry_run: bool = False,
         yes: bool = typer.Option(False, "--yes", "-y")) -> None:
    """Compare Git with Caraer and explicitly adopt the reviewed source."""
    review(ctx.obj, app_uuid, "/link", {"repository": repository, "branch": branch, "path": path,
           "acceptProjectDifferences": accept_project_differences}, dry_run, yes)


@repo_app.command()
def status(ctx: typer.Context, app_uuid: str | None = typer.Argument(None)) -> None:
    """Show the linked branch head and last reconciled commit and CMS revision."""
    obj = ctx.obj
    uuid = selected(obj, app_uuid)
    client = obj.api_client()
    data = apps.fetch_app(client, uuid)["data"]
    info = api.request(client, data.get("uuid") or uuid) if data.get("repositoryLinked") else {"linked": False}
    print_data(info, obj.output)


@repo_app.command()
def unlink(ctx: typer.Context, app_uuid: str | None = typer.Argument(None), yes: bool = typer.Option(False, "--yes", "-y")) -> None:
    """Disconnect a repository using the owning company's Caraer credentials."""
    obj = ctx.obj
    uuid = selected(obj, app_uuid)
    if not yes:
        typer.confirm(f"Disconnect the source repository for {uuid}?", abort=True)
    print_data(obj.api_client().request("DELETE", f"/api/v2/apps/{uuid}/repository")["data"], obj.output)
    try:
        root = find_project_root()
        if load_workspace(root).appUuid == uuid and repository.clean_validation(root):
            repository.mark_checkout(root, uuid, False)
    except (FileNotFoundError, ValueError):
        pass


@repo_app.command()
def reconcile(ctx: typer.Context, app_uuid: str | None = typer.Argument(None),
              worktree: Path | None = typer.Option(None, help="Create a separate checkout with the published CMS source."),
              accept_commit: str | None = typer.Option(None, help="Recheck the merged CMS import and accept its SHA."),
              dry_run: bool = False, yes: bool = typer.Option(False, "--yes", "-y")) -> None:
    """Prepare a review branch or record the merged CMS import."""
    if bool(worktree) == bool(accept_commit):
        raise typer.BadParameter("Choose --worktree DIR or --accept-commit SHA.")
    obj = ctx.obj
    uuid = selected(obj, app_uuid)
    if accept_commit:
        review(obj, uuid, "/reconcile", {"commit": accept_commit}, dry_run, yes)
        return
    if dry_run:
        raise typer.BadParameter("--dry-run applies to --accept-commit.")
    root = find_project_root()
    if load_workspace(root).appUuid != uuid:
        raise typer.BadParameter("Run this command inside the selected app's Git checkout.")
    client = obj.api_client()
    linked = apps.fetch_app(client, uuid)["data"].get("repositoryLinked")
    info = api.request(client, uuid) if linked else None
    print_data(repository.prepare_review(client, uuid, root, worktree, info), obj.output)


def push(ctx: AppContext, client, root: Path, uuid: str, *, version: str | None, notes: str | None,
         target: str, deploy: bool, prune: bool, retire: list[str], publish_to_all: bool,
         dry_run: bool, yes: bool, wait: bool) -> dict | None:
    from caraer_cli.app_sync import require_project_uuid
    from caraer_cli.project.release import latest_build_version, next_version, prompt_release

    info = api.request(client, uuid)
    checkout = Path(repository.git(root, "rev-parse", "--show-toplevel"))
    if repository.app_root(checkout, info, uuid) != root.resolve():
        raise typer.BadParameter("Run push from the linked app folder.")
    sha = repository.verify_checkout(checkout, info, release=True)
    if not version:
        project = require_project_uuid(client, root, load_workspace(root))
        previous = latest_build_version(client, project)
        if dry_run:
            version = next_version(previous)
        elif yes:
            raise typer.BadParameter("Provide --version for a repository build.")
        else:
            version, notes = prompt_release(previous=previous, default_notes=notes)
    body = {"commit": sha, "version": version, "notes": notes or "", "target": target, "deploy": deploy,
            "prune": prune, "retireModules": retire, "publishToAll": publish_to_all, "waitForRuntime": wait}
    preview = api.request(client, uuid, "POST", "/releases", dict(body, dryRun=True))
    print_data(preview, ctx.output)
    if dry_run:
        return None
    body.update(expectedCatalog=preview["expectedCatalog"], expectedGeneration=preview["expectedGeneration"])
    if not yes:
        typer.confirm(f"Release commit {sha} to {target}?", abort=True)
    result = api.request(client, uuid, "POST", "/releases", body)
    if result.get("awaitingRuntime"):
        from caraer_cli.app_sync import _poll_v2_runtime
        runtime = _poll_v2_runtime(client, load_workspace(root), progress=True)
        if runtime.get("runtimeStatus") != "READY":
            raise typer.BadParameter("Runtime is not ready. Check 'apps release version' and retry this version.")
        result = api.request(client, uuid, "POST", "/releases", dict(body, waitForRuntime=False))
        result["runtime"] = runtime
    return result
