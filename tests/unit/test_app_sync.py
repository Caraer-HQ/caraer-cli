from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from caraer_cli.commands.apps import build_public_app_placeholder
from caraer_cli.project.scaffold import scaffold_app_project


def test_selected_company_subdomain_from_name_when_settings_missing() -> None:
    from caraer_cli.app_sync import _selected_company_subdomain
    from caraer_cli.api.client import RequestContext

    client = MagicMock()
    client.context = RequestContext(
        base_url="https://v2.api.caraer.com",
        token="t",
        company_uuid="2fd47cff-fed8-4ca3-a136-b651e79b8519",
    )
    client.request.side_effect = Exception("no website settings")
    with patch(
        "caraer_cli.api.auth.companies",
        return_value={
            "data": [
                {
                    "uuid": "2fd47cff-fed8-4ca3-a136-b651e79b8519",
                    "name": "FCG",
                }
            ]
        },
    ):
        assert _selected_company_subdomain(client) == "fcg"


def test_selected_company_subdomain_prefers_explicit_field() -> None:
    from caraer_cli.app_sync import _selected_company_subdomain
    from caraer_cli.api.client import RequestContext

    client = MagicMock()
    client.context = RequestContext(
        base_url="https://v2.api.caraer.com",
        token="t",
        company_uuid="company-1",
    )
    with patch(
        "caraer_cli.api.auth.companies",
        return_value={"data": [{"uuid": "company-1", "name": "Caraer Development", "subdomain": "caraer-development"}]},
    ):
        assert _selected_company_subdomain(client) == "caraer-development"


def test_canonicalize_app_uuid_resolves_name() -> None:
    client = MagicMock()
    client_response = {"data": {"uuid": "f66e0650-26ab-4bd0-942f-10e0c52a6ff8", "name": "demo"}}
    with patch("caraer_cli.app_sync.apps_api.get_app", return_value=client_response):
        from caraer_cli.app_sync import _canonicalize_app_uuid

        assert _canonicalize_app_uuid(client, "demo") == "f66e0650-26ab-4bd0-942f-10e0c52a6ff8"


@pytest.mark.parametrize("publish_to_all", [False, True])
def test_push_app_pipeline_order(tmp_path: Path, publish_to_all: bool) -> None:
    root = tmp_path / "demo"
    scaffold_app_project(
        root,
        app_payload=build_public_app_placeholder(label="Demo", name="demo"),
        app_uuid="app-1",
        sample_function=None,
        force=True,
        platform_version="2026.2",
    )
    wh = root / "src" / "app" / "webhooks" / "hook.json"
    wh.write_text(
        json.dumps(
            {
                "topic": "record.created",
                "deliveryMode": "HTTP",
                "url": "https://example.com",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    calls: list[str] = []

    def track_manifest(*_a, **_k):
        calls.append("manifest")
        return {"uuid": "app-1", "name": "demo", "label": "Demo"}

    def track_functions(*_a, **_k):
        calls.append("functions")
        if publish_to_all:
            return {"build": {"version": "1.0.1", "releaseNotes": "Confirmed notes"}, "deploy": {"uuid": "deploy-1"}}
        return {"mode": "legacy", "functions": []}

    def track_webhooks(*_a, **_k):
        calls.append("webhooks")
        return {"webhooks": [{"action": "created"}], "deleted": []}

    def track_schedules(*_a, **_k):
        calls.append("schedules")
        return {"pushed": 0}

    def track_inbound(*_a, **_k):
        calls.append("inbound")
        return {"pushed": 0}

    def track_oauth(*_a, **_k):
        calls.append("oauth")
        return {"pushed": 0, "skipped": True}

    client = MagicMock()
    client.request.return_value = {"data": {"version": "", "modules": []}}
    with (
        patch("caraer_cli.app_sync.ensure_linked", side_effect=lambda c, r, cfg, **k: cfg),
        patch("caraer_cli.app_sync.push_manifest", side_effect=track_manifest),
        patch("caraer_cli.app_sync.push_functions", side_effect=track_functions),
        patch("caraer_cli.app_sync.push_webhooks", side_effect=track_webhooks),
        patch("caraer_cli.app_sync.push_schedules", side_effect=track_schedules),
        patch("caraer_cli.app_sync.push_inbound", side_effect=track_inbound),
        patch("caraer_cli.app_sync.push_external_oauth_providers", side_effect=track_oauth),
        patch(
            "caraer_cli.app_sync.push_cms_modules",
            side_effect=lambda *_a, **_k: calls.append("cms") or {"modules": 0},
        ) as publish_modules,
    ):
        from caraer_cli.app_sync import push_app

        result = push_app(
            client, root, app_uuid="app-1", deploy=publish_to_all,
            legacy_functions=not publish_to_all, publish_to_all=publish_to_all,
            version="1.0.0",
        )

    assert calls == [
        "manifest",
        "functions",
        "manifest",
        "webhooks",
        "schedules",
        "inbound",
        "oauth",
        "cms",
    ]
    assert result["appUuid"] == "app-1"
    assert "schedules" in result
    assert "inbound" in result
    assert "externalOAuthProviders" in result
    assert publish_modules.call_args.kwargs["version"] == ("1.0.1" if publish_to_all else "1.0.0")
    assert publish_modules.call_args.kwargs["publish_to_all"] is publish_to_all


def test_push_app_stops_on_validation_errors(tmp_path: Path, capsys) -> None:
    root = tmp_path / "demo"
    scaffold_app_project(
        root,
        app_payload=build_public_app_placeholder(label="Demo", name="demo"),
        app_uuid="app-1",
        sample_function=None,
        force=True,
        platform_version="2026.2",
    )
    bad = root / "src" / "app" / "modules" / "Hero-2"
    bad.mkdir(parents=True)
    (bad / "index.astro").write_text(
        "---\n"
        "export const manifest = { name: 'Hero-2', label: 'Hero', "
        'kind: "section", category: "content", fields: [] } '
        "satisfies ModuleManifest;\n---\n<div />\n",
        encoding="utf-8",
    )
    client = MagicMock()
    from caraer_cli.app_sync import push_app

    try:
        push_app(client, root, app_uuid="app-1", legacy_functions=True)
    except ValueError as exc:
        assert "validation error" in str(exc)
    else:
        raise AssertionError("expected validation to stop the push")
    client.request.assert_not_called()
    assert "✓ Validating local app" not in capsys.readouterr().err
