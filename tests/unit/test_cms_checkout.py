import base64
import io
import json
import tarfile
from unittest.mock import MagicMock

import zipfile

import typer
from typer.testing import CliRunner

from caraer_cli import app_sync
from caraer_cli.commands import apps
from caraer_cli.context import AppContext
from caraer_cli.state.config import CliConfig, ProfileConfig


def package(version, files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, content in {
            "package.json": json.dumps({"name": "@caraer/demo", "version": version}),
            **files,
        }.items():
            data = content.encode()
            info = tarfile.TarInfo("package/" + name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return base64.b64encode(buffer.getvalue()).decode()


def test_two_editors_pull_rebase_and_publish(tmp_path, monkeypatch):
    module = """---
export const manifest = { name: 'schedule', label: 'Schedule', kind: 'section', category: 'content', fields: [] };
---
<div>original</div>
"""
    files = {"modules/schedule/index.astro": module}
    catalog = {"version": "0.1.50", "package": "@caraer/demo", "modules": ["schedule"]}
    app_uuid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    remote = apps.build_public_app_placeholder(label="Demo", name="demo")
    remote.update(uuid=app_uuid, platformVersion=2)
    captured = []
    deployed = io.BytesIO()
    with zipfile.ZipFile(deployed, "w") as archive:
        archive.writestr("src/app/modules/schedule/index.astro", module.replace("original", "deployed"))
        archive.writestr("src/app/modules/obsolete/index.astro", module.replace("schedule", "obsolete"))
        archive.writestr("src/app/shared/build.txt", "0.1.44")
    monkeypatch.setattr(app_sync, "get_cached_project_uuid", lambda root: "project")
    monkeypatch.setattr(app_sync.projects_api, "download_deployed_source", lambda *a: deployed.getvalue())
    monkeypatch.setattr(app_sync.projects_api, "get_project", lambda *a: {"data": {"activeVersion": "0.1.44"}})

    def request(method, path, **kwargs):
        if path.endswith("/source"):
            return {"data": {**catalog, "tarballBase64": package(catalog["version"], files)}}
        if path.endswith("/package"):
            captured.append(kwargs["json_body"])
            return {"data": []}
        raise AssertionError(path)

    profile = ProfileConfig(base_url="http://localhost", app_uuid=app_uuid)
    context = AppContext(config=CliConfig(active_profile="dev", profiles={"dev": profile}),
                         profile_name="dev", profile=profile, token="test", output="json", debug=False)
    cli = typer.Typer()
    cli.add_typer(apps.app, name="apps")

    @cli.callback()
    def setup(ctx: typer.Context):
        ctx.obj = context

    client = MagicMock()
    client.request.side_effect = request
    monkeypatch.setattr(AppContext, "api_client", lambda self: client)
    monkeypatch.setattr(app_sync.apps_api, "fetch_app", lambda *a, **k: {"data": remote})
    monkeypatch.setattr(app_sync, "ensure_linked", lambda c, r, cfg, **k: cfg)
    for name in ["pull_functions", "pull_webhooks", "pull_schedules", "pull_inbound",
                 "pull_external_oauth_providers", "push_webhooks", "push_schedules", "push_inbound",
                 "push_external_oauth_providers", "push_manifest"]:
        monkeypatch.setattr(app_sync, name, MagicMock(return_value={}))
    functions = MagicMock(return_value={})
    monkeypatch.setattr(app_sync, "push_functions", functions)
    monkeypatch.setattr(app_sync, "_selected_company_subdomain", lambda c: None)
    monkeypatch.setattr(apps, "_save_selection", lambda *a, **k: None)
    runner = CliRunner()
    root = tmp_path / "editor"
    pull = ["apps", "pull", app_uuid, "--dir", str(root), "--no-select"]
    push = ["apps", "push", "--file", str(root), "--no-deploy", "--yes", "--version", "0.1.46"]
    result = runner.invoke(cli, pull)
    assert result.exit_code == 0, (result.output, result.exception)
    assert (root / "src/app/shared/build.txt").read_text() == "0.1.44"
    assert (root / "src/app/modules/schedule/index.astro").read_text() == module
    assert not (root / "src/app/modules/obsolete").exists()
    files["modules/hero/index.astro"] = module.replace("schedule", "hero")
    catalog.update(version="0.1.52", modules=["hero", "schedule"])
    result = runner.invoke(cli, push)
    assert result.exit_code != 0 and "CMS catalog changed" in result.output, (result.output, result.exception)
    functions.assert_not_called()
    result = runner.invoke(cli, pull)
    assert result.exit_code == 0, (result.output, result.exception)
    (root / "src/app/modules/schedule/index.astro").write_text(module.replace("original", "edited"))
    result = runner.invoke(cli, push)
    assert result.exit_code == 0, (result.output, result.exception)
    payload, = captured
    assert payload["expectedCatalogVersion"] == "0.1.52"
    assert payload["version"] == "0.1.53"
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(payload["tarballBase64"]))) as packed:
        assert packed.extractfile("package/modules/hero/index.astro").read().decode() == files["modules/hero/index.astro"]
        assert b"edited" in packed.extractfile("package/modules/schedule/index.astro").read()


def test_invalid_package_keeps_previous_tree_and_revision(tmp_path):
    import pytest
    from caraer_cli.project import module_checkout
    from caraer_cli.project.schema import ProjectConfig

    config = ProjectConfig(name="demo")
    entry = tmp_path / "src/app/modules/kept/index.astro"
    entry.parent.mkdir(parents=True)
    entry.write_text("previous")
    module_checkout.remember(tmp_path, "app", "1.0.0")
    for files in [{"modules/../outside": "no"}, {"modules/kept/asset.txt": "missing entry"}]:
        with pytest.raises(ValueError):
            module_checkout.restore(tmp_path, config, "app", {
                "package": "@caraer/demo", "version": "1.0.1", "modules": ["kept"],
                "tarballBase64": package("1.0.1", files),
            })
        assert entry.read_text() == "previous"
        assert module_checkout.baseline(tmp_path, "app") == "1.0.0"


def test_release_version_reports_matching_deploy_and_installation(monkeypatch):
    from caraer_cli.api import projects
    from caraer_cli.project import schema
    from types import SimpleNamespace

    profile = ProfileConfig(base_url="http://localhost", company_uuid="test-company")
    context = AppContext(config=CliConfig(active_profile="dev", profiles={"dev": profile}),
                         profile_name="dev", profile=profile, token="test", output="json", debug=False)
    monkeypatch.setattr(app_sync, "require_project_uuid", lambda *a: "project")
    monkeypatch.setattr(app_sync, "resolve_app_root", lambda **kw: ".")
    monkeypatch.setattr(schema, "load_workspace", lambda root: SimpleNamespace(appUuid="app"))
    install = {"companyUuid": "test-company", "version": "1.2.1", "cmsAcceptedVersion": "1.2.1"}
    project = {"activeBuildUuid": "build", "activeDeployUuid": "deploy", "selectedInstallation": install,
               "repositoryLinked": True}
    from caraer_cli.api import repository
    monkeypatch.setattr(repository, "request", lambda *a: {"head": "b" * 40, "latestPublishedPackage": "1.5.0"})
    monkeypatch.setattr(projects, "get_project", lambda *a: {"data": project})
    monkeypatch.setattr(projects, "list_builds", lambda *a: {"data": [
        {"uuid": "newer", "version": "2.0.0"}, {"uuid": "build", "version": "1.3.0", "sourceCommit": "a" * 40}]})
    monkeypatch.setattr(projects, "list_deploys", lambda *a: {"data": [
        {"uuid": "other", "target": "production"}, {"uuid": "deploy", "target": "sandbox", "status": "SUCCEEDED",
                                                  "buildUuid": "build", "activatedAt": 17}]})
    cli = typer.Typer()
    cli.add_typer(apps.app, name="apps")

    @cli.callback()
    def setup(ctx: typer.Context):
        ctx.obj = context

    result = CliRunner().invoke(cli, ["apps", "release", "version"])
    assert result.exit_code == 0, result.exception
    assert '"activeDeployTarget": "sandbox"' in result.output
    assert '"liveVersion": "1.3.0"' in result.output
    assert '"cmsAcceptedVersion": "1.2.1"' in result.output
    assert '"latestPublishedPackage": "1.5.0"' in result.output
    assert "a" * 40 in result.output and "b" * 40 in result.output

    monkeypatch.setattr(projects, "list_deploys", lambda *a: {"data": [
        {"uuid": "deploy", "target": "sandbox", "status": "PENDING", "buildUuid": "build"}]})
    pending = CliRunner().invoke(cli, ["apps", "release", "version"])
    assert pending.exit_code == 0, pending.exception
    assert '"activeProjectVersion": "1.3.0"' in pending.output
    assert '"liveVersion": "unknown"' in pending.output
