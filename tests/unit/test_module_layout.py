import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from caraer_cli.commands.apps import app, build_public_app_placeholder
from caraer_cli.project import module_checkout
from caraer_cli.project.module_layout import module_directories, source_entry
from caraer_cli.project.modules_publish import pack_tarball, stage_package
from caraer_cli.project.modules_sync import MODULE_KINDS, discover_local_modules
from caraer_cli.project.scaffold import scaffold_app_project


def new_project(root, template="default"):
    return scaffold_app_project(root, app_payload=build_public_app_placeholder(
        label="Example", name="example"), template=template)["config"]


def add(monkeypatch, root, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr("caraer_cli.project.scaffold.install_npm_dependencies", lambda _: False)
    return CliRunner().invoke(app, ["add", "module", *args], obj=SimpleNamespace(pinned_app_file=None))


@pytest.mark.parametrize("template,entry", [
    ("default", "section/hello_world/hello_world.astro"),
    ("app-module", "preview/record_insights/module.tsx"),
    ("website", "page/home/home.astro"),
])
def test_new_projects_group_sources_and_share_imports(tmp_path, template, entry):
    root = tmp_path / "example"
    new_project(root, template)
    base = root / "src/app/modules"
    assert all((base / name).is_dir() for name in (*MODULE_KINDS, "_shared"))
    assert (base / entry).is_file()
    guide = (root / "README.md").read_text()
    assert all(f"`{kind}/`" in guide for kind in MODULE_KINDS)
    assert "caraer apps push --dry-run" in guide
    assert json.loads((root / "package.json").read_text())["imports"]["#shared/*"] == "./src/app/modules/_shared/*"


def test_targets_roundtrip_as_one_catalog(tmp_path, monkeypatch):
    root = tmp_path / "example"
    config = new_project(root)
    result = add(monkeypatch, root, "hero", "--target", "cms", "--framework", "react")
    assert result.exit_code == 0, (result.output, result.exception)
    result = add(monkeypatch, root, "customer", "--target", "app")
    assert result.exit_code == 0, (result.output, result.exception)
    base = root / "src/app/modules"
    component = base / "_shared/Label.tsx"
    component.write_text("export default function Label(){return <span>Shared</span>}")
    for file in [base / "preview/customer/module.tsx", base / "section/hero/react/HeroIsland.tsx"]:
        file.write_text('import Label from "#shared/Label.tsx";\n' + file.read_text())
    found = discover_local_modules(root, config)
    assert [m.name for m in found] == ["customer", "hello_world", "hero"]
    assert source_entry(found[0].entry) == "preview/customer/customer.astro"
    folder, _ = stage_package(root, config, app_name="example", version="1.0.2", destination=tmp_path / "out")
    meta = json.loads((folder / "package.json").read_text())
    assert meta["imports"]["#shared/*"] == "./modules/_shared/*"
    assert meta["exports"]["./modules/hero/index.astro"] == "./modules/hero/hero.astro"
    assert (folder / "modules/customer/module.tsx").is_file()
    assert len(list((folder / "modules").rglob("Label.tsx"))) == 1
    archive = pack_tarball(folder)
    module_checkout.restore(root, config, "example", {
        "version":"1.0.2", "package":meta["name"], "modules":[m.name for m in found],
        "tarballBase64":base64.b64encode(archive.read_bytes()).decode()
    })
    assert (base / "section/hero/react/HeroIsland.tsx").is_file()
    assert (base / "preview/customer/module.tsx").is_file()
    assert component.is_file()


def test_old_apps_and_preexisting_group_names_stay_flat(tmp_path, monkeypatch):
    root = tmp_path / "example"
    config = new_project(root)
    base = root / "src/app/modules"
    (base/"section/hello_world").rename(base/"hello_world")
    for kind in MODULE_KINDS:
        (base / kind / ".gitkeep").unlink()
        (base / kind).rmdir()
    for name in ("cms", "app", "section", "preview"):
        (base / name).mkdir()
        (base / name / "index.astro").write_text("<p>existing module</p>")
    assert add(monkeypatch, root, "sales", "--target", "app").exit_code == 0
    assert add(monkeypatch, root, "banner", "--target", "cms").exit_code == 0
    assert (base / "sales/module.tsx").is_file()
    assert (base / "banner/banner.astro").is_file()
    assert len(discover_local_modules(root, config)) == 7


def test_duplicate_names_and_invalid_target_kinds_are_rejected(tmp_path, monkeypatch):
    root = tmp_path / "example"
    new_project(root)
    assert add(monkeypatch, root, "banner", "--target", "app", "--kind", "header").exit_code != 0
    base = root / "src/app/modules"
    (base / "dashboard/hello_world").mkdir()
    with pytest.raises(ValueError, match="Duplicate module name"):
        module_directories(base)

def test_prior_two_group_layout_stays_in_place(tmp_path, monkeypatch):
    root = tmp_path / "example"
    new_project(root)
    base = root / "src/app/modules"
    (base / "section").rename(base / "cms")
    (base / "preview").rename(base / "app")
    for kind in MODULE_KINDS - {"section", "preview"}:
        (base / kind / ".gitkeep").unlink()
        (base / kind).rmdir()
    assert add(monkeypatch, root, "site", "--kind", "page").exit_code == 0
    assert add(monkeypatch, root, "pipeline", "--kind", "dashboard").exit_code == 0
    assert (base / "cms/site/site.astro").is_file()
    assert (base / "app/pipeline/module.tsx").is_file()


@pytest.mark.parametrize("kind", sorted(MODULE_KINDS))
def test_add_routes_by_kind(tmp_path, monkeypatch, kind):
    root = tmp_path / "example"
    new_project(root)
    result = add(monkeypatch, root, "example_item", "--kind", kind)
    assert result.exit_code == 0, (result.output, result.exception)
    folder = root / "src/app/modules" / kind / "example_item"
    assert (folder / "example_item.astro").is_file()
    assert (folder / "module.tsx").exists() == (kind in {"preview", "dashboard"})
