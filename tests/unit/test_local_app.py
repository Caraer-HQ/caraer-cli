from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from caraer_cli.commands.apps import build_public_app_placeholder
from caraer_cli.local_app import (
    discover_local_app_files,
    load_local_app,
    looks_like_local_app_ref,
    looks_like_uuid,
    local_app_summary,
    resolve_app_file_path,
)
from caraer_cli.project.cms_pins import PUBLISHED_RUNTIME_SPEC, PUBLISHED_TOKENS_SPEC
from caraer_cli.project.scaffold import (
    ensure_package_json,
    ensure_tsconfig,
    install_npm_dependencies,
    scaffold_app_project,
)


def test_looks_like_uuid() -> None:
    assert looks_like_uuid("550e8400-e29b-41d4-a716-446655440000")
    assert not looks_like_uuid("app.caraer.yaml")


def test_looks_like_local_app_ref(tmp_path) -> None:
    path = tmp_path / "app.caraer.yaml"
    path.write_text("label: Demo\n", encoding="utf-8")
    assert looks_like_local_app_ref(str(path))
    assert looks_like_local_app_ref("app.caraer.yaml")
    assert looks_like_local_app_ref("./apps/my.yaml")
    assert not looks_like_local_app_ref("550e8400-e29b-41d4-a716-446655440000")


def test_discover_and_summarize_local_app(tmp_path) -> None:
    path = tmp_path / "app.caraer.yaml"
    path.write_text("name: demo\nlabel: Demo\n", encoding="utf-8")
    found = discover_local_app_files(tmp_path)
    assert path.resolve() in found
    summary = local_app_summary(path)
    assert summary["source"] == "local"
    assert summary["name"] == "demo"
    assert summary["label"] == "Demo"


def test_scaffold_app_project_layout(tmp_path: Path) -> None:
    root = tmp_path / "my_app"
    payload = build_public_app_placeholder(label="My App", name="my_app")
    result = scaffold_app_project(
        root,
        app_payload=payload,
        sample_function="hello-world",
        runtime="python312",
        template="default",
    )

    assert (root / "caraer.json").is_file()
    assert not (root / "caraer.project.json").exists()
    manifest = root / "src" / "app" / "app.caraer.yaml"
    assert manifest.is_file()
    assert (root / "src" / "app" / "functions" / "hello-world.py").is_file()
    assert not (root / "src" / "app" / "functions" / "hello-world" / "function.caraer.json").exists()
    assert not (root / "src" / "app" / "webhooks").exists()
    assert result["inbound_dir"].is_dir()
    assert result["schedules_dir"].is_dir()
    assert (root / "src" / "app" / "inbound" / ".gitkeep").is_file()
    assert (root / "src" / "app" / "schedules" / ".gitkeep").is_file()
    hello_module = root / "src" / "app" / "modules" / "section" / "hello_world"
    assert (hello_module / "hello_world.astro").is_file()
    assert (hello_module / "types.d.ts").is_file()
    assert result["sample_module"].resolve() == hello_module.resolve()
    hello_src = (root / "src" / "app" / "functions" / "hello-world.py").read_text(encoding="utf-8")
    assert "record.candidate.created" in hello_src
    assert (root / ".gitignore").is_file()

    lifecycle = root / "src" / "app" / "lifecycle"
    assert result["lifecycle_dir"].resolve() == lifecycle.resolve()
    assert len(result["lifecycle_hooks"]) == 4
    for stem, topic in (
        ("install", "app.installed"),
        ("uninstall", "app.uninstalled"),
        ("rotate", "app.rotated"),
        ("update", "app.updated"),
    ):
        hook = lifecycle / f"{stem}.py"
        assert hook.is_file()
        hook_src = hook.read_text(encoding="utf-8")
        assert topic in hook_src
        assert f'"lifecycle": "{stem}"' in hook_src or f"lifecycle" in hook_src
        assert not (root / "src" / "app" / "functions" / f"on-{stem}").exists()

    workspace = json.loads((root / "caraer.json").read_text(encoding="utf-8"))
    assert "projectUuid" not in workspace
    assert workspace["platformVersion"] == "2026.2.1"
    assert workspace.get("runtime") == "python312"

    text = manifest.read_text(encoding="utf-8")
    assert "runtime: python312" in text
    assert "authMethod: OAUTH2" in text
    assert "showInstallerCredentials: false" in text
    assert "oauthRedirectUris:" in text
    assert "http://localhost:3000/oauth/callback" in text
    assert "pricingPlans" not in text
    assert "# Edit appBars above when needed" in text
    assert "# Example scopes" in text
    assert "caraer apps add setting" in text
    assert "add lifecycle-hook" in text

    app_json = load_local_app(manifest)
    assert app_json["name"] == "my_app"
    assert "requiredScopes" in app_json
    assert "pricingPlans" not in app_json
    # Function code must not live inside the app YAML.
    assert "functions" not in app_json
    assert "serverlessFunctions" not in app_json

    resolved = resolve_app_file_path(root)
    assert resolved == result["app_file"].resolve()

    found = discover_local_app_files(tmp_path)
    assert result["app_file"].resolve() in found


def test_node_init_writes_tsconfig_and_module_package_json(tmp_path: Path) -> None:
    root = tmp_path / "cms_app"
    payload = build_public_app_placeholder(label="CMS App", name="cms_app")
    scaffold_app_project(
        root,
        app_payload=payload,
        sample_function=None,
        runtime="nodejs22",
        template="default",
    )

    tsconfig = json.loads((root / "tsconfig.json").read_text(encoding="utf-8"))
    assert tsconfig["compilerOptions"]["moduleResolution"] == "bundler"
    assert "src/**/*" in tsconfig["include"]

    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    assert package["type"] == "module"
    assert "three" not in package.get("dependencies", {})
    assert "@types/three" not in package.get("devDependencies", {})
    assert package["devDependencies"]["@caraer/client"] == "^2.0.366"
    assert package["scripts"]["dev"] == "caraer apps local dev"
    assert package["scripts"]["push"] == "caraer apps push"
    assert package["dependencies"]["@caraer/cms-runtime"] == PUBLISHED_RUNTIME_SPEC
    assert package["dependencies"]["@caraer/cms-tokens"] == PUBLISHED_TOKENS_SPEC
    assert (root / "src" / "app" / "modules" / "section" / "hello_world" / "hello_world.astro").is_file()
    assert (root / "src" / "app" / "modules" / "section" / "hello_world" / "types.d.ts").is_file()
    assert ensure_tsconfig(root) is None


def test_existing_package_json_is_left_alone(tmp_path: Path) -> None:
    root = tmp_path / "legacy"
    root.mkdir()
    (root / "package.json").write_text(
        json.dumps({"name": "legacy", "private": True, "devDependencies": {}}, indent=2)
        + "\n",
        encoding="utf-8",
    )

    assert ensure_package_json(root, "legacy") is None
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    assert package["devDependencies"] == {}
    assert package["scripts"]["dev"] == "caraer apps local dev"


def test_existing_dev_script_is_left_alone(tmp_path: Path) -> None:
    root = tmp_path / "custom"
    root.mkdir()
    (root / "package.json").write_text(
        json.dumps({"name": "custom", "scripts": {"dev": "astro dev"}}, indent=2) + "\n",
        encoding="utf-8",
    )

    assert ensure_package_json(root, "custom") is None
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    assert package["scripts"]["dev"] == "astro dev"


def test_legacy_json_manifest_still_loads(tmp_path: Path) -> None:
    path = tmp_path / "app.caraer.json"
    path.write_text('{"name":"legacy","label":"Legacy"}\n', encoding="utf-8")
    data = load_local_app(path)
    assert data["name"] == "legacy"


def test_install_npm_dependencies_skips_without_package_json(tmp_path: Path) -> None:
    assert install_npm_dependencies(tmp_path) is False


def test_install_npm_dependencies_runs_npm_install(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    with (
        patch("caraer_cli.project.scaffold.shutil.which", return_value="/usr/bin/npm"),
        patch("caraer_cli.project.scaffold.subprocess.run") as run,
    ):
        run.return_value.returncode = 0
        run.return_value.stderr = ""
        run.return_value.stdout = ""
        assert install_npm_dependencies(tmp_path) is True
    run.assert_called_once()
    assert run.call_args.args[0] == ["/usr/bin/npm", "install", "--loglevel", "info"]
    assert run.call_args.kwargs["cwd"] == tmp_path


def test_install_npm_dependencies_failure_does_not_report_success(tmp_path: Path, capsys) -> None:
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    with (
        patch("caraer_cli.project.scaffold.shutil.which", return_value="/usr/bin/npm"),
        patch("caraer_cli.project.scaffold.subprocess.run") as run,
    ):
        run.return_value.returncode = 1
        try:
            install_npm_dependencies(tmp_path)
        except RuntimeError as exc:
            assert "npm install failed" in str(exc)
        else:
            raise AssertionError("expected RuntimeError")
    output = capsys.readouterr().err
    assert "… Installing npm dependencies" in output
    assert "✓" not in output


def test_install_npm_dependencies_requires_npm(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    with patch("caraer_cli.project.scaffold.shutil.which", return_value=None):
        try:
            install_npm_dependencies(tmp_path)
        except RuntimeError as exc:
            assert "npm is required" in str(exc)
        else:
            raise AssertionError("expected RuntimeError")


def test_website_template_scaffolds_header_hero_and_page(tmp_path: Path) -> None:
    root = tmp_path / "website"
    result = scaffold_app_project(
        root,
        app_payload=build_public_app_placeholder(label="Website", name="website"),
        sample_function="hello-world",
        runtime="nodejs22",
        template="website",
    )

    modules = root / "src" / "app" / "modules"
    assert not (modules / "hello_world").exists()
    header = (modules / "header" / "site_header" / "site_header.astro").read_text(encoding="utf-8")
    hero = (modules / "section" / "hero" / "hero.astro").read_text(encoding="utf-8")
    home = (modules / "page" / "home" / "home.astro").read_text(encoding="utf-8")
    assert '"kind": "header"' in header
    assert '"kind": "section"' in hero
    assert '"kind": "page"' in home
    assert "type Props = ModuleProps<SiteHeaderFields>" in header
    assert "as ModuleProps" not in header
    assert [path.name for path in result["sample_modules"]] == [
        "site_header",
        "hero",
        "features",
        "call_to_action",
        "site_footer",
        "home",
    ]
