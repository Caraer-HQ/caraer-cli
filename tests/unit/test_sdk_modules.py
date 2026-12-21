import json
from types import SimpleNamespace

import pytest

from caraer_cli.project.sdk import inspect_sdk, scaffold_sdk


def test_preview_scaffold_supplies_react_types_and_retains_existing_files(tmp_path):
    config = SimpleNamespace(srcDir="src", name="preview")
    (tmp_path / "package.json").write_text('{"dependencies":{"react":"^19.2.0"}}')
    entry = scaffold_sdk(tmp_path, config, "sales")
    package = json.loads((tmp_path / "package.json").read_text())
    assert "react" not in package["devDependencies"]
    assert package["devDependencies"]["@caraer/module-sdk"] == "file:./.caraer-sdk"
    assert "@types/react" in package["devDependencies"]
    assert json.loads((tmp_path / "tsconfig.json").read_text())["compilerOptions"]["jsx"] == "react-jsx"
    assert (entry / "module.tsx").is_file()
    assert (tmp_path / ".caraer-sdk" / "registry.json").is_file()
    with pytest.raises(FileExistsError):
        scaffold_sdk(tmp_path, config, "sales")
    (tmp_path / "tsconfig.json").write_text("// Custom config\n{}")
    scaffold_sdk(tmp_path, config, "quotes")
    assert (tmp_path / "tsconfig.json").read_text().startswith("// Custom config")
    assert (tmp_path / "README.md").read_text().count("## App modules") == 1


def test_preview_rejects_invalid_renderer_and_preserves_legacy_helpers(tmp_path):
    config = SimpleNamespace(srcDir="src", name="preview")
    path = scaffold_sdk(tmp_path, config, "sales") / "module.json"
    path.write_text('{"render":"invalid"}')
    with pytest.raises(ValueError, match="invalid"):
        inspect_sdk(tmp_path, config)
    path.with_name("module.tsx").write_text("export const helper = 1;")
    assert inspect_sdk(tmp_path, config) == {}


def test_dashboard_scaffold_uses_the_shared_sdk_and_aggregate_hook(tmp_path):
    config = SimpleNamespace(srcDir="src", name="sample")
    entry = scaffold_sdk(tmp_path, config, "pipeline", kind="dashboard")
    manifest = (entry / "pipeline.astro").read_text().split("export const manifest = ", 1)[1].split(";", 1)[0]
    assert json.loads(manifest)["kind"] == "dashboard"
    assert "useDashboard" in (entry / "module.tsx").read_text()
    assert json.loads((entry / "module.json").read_text()) == {"render": "auto"}


def test_view_records_requires_explicit_dashboard_option(tmp_path, monkeypatch):
    config = SimpleNamespace(srcDir="src", name="sample")
    dashboard = scaffold_sdk(tmp_path, config, "pipeline", kind="dashboard")
    options = dashboard / "module.json"
    options.write_text('{"viewRecords":"true"}')
    with pytest.raises(ValueError, match="boolean"):
        inspect_sdk(tmp_path, config)
    options.write_text('{"viewRecords":true}')
    monkeypatch.setattr("caraer_cli.project.sdk.subprocess.run",
                        lambda *a, **k: SimpleNamespace(returncode=0, stdout='{"mode":"iframe"}'))
    assert inspect_sdk(tmp_path, config)["pipeline"]["mode"] == "iframe"
    preview = scaffold_sdk(tmp_path, config, "card")
    (preview / "module.json").write_text('{"viewRecords":true}')
    with pytest.raises(ValueError, match="requires a dashboard"):
        inspect_sdk(tmp_path, config)

def test_preview_scaffold_includes_related_record_interaction(tmp_path):
    scaffold_sdk(tmp_path, SimpleNamespace(srcDir="src", name="preview"), "contact")
    sdk = tmp_path / ".caraer-sdk"
    registry = json.loads((sdk / "registry.json").read_text())
    assert "RelatedRecordsButton" in registry["packages"]["@caraer/module-sdk"]["components"]
    declarations = (sdk / "index.d.ts").read_text()
    assert "RelatedRecordsButton" in declarations
    assert "openRelatedRecords?" in declarations
