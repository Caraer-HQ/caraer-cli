import base64
import io
import json
import tarfile
from unittest.mock import MagicMock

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
