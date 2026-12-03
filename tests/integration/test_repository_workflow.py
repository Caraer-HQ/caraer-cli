"""User entry points with local Git and synthetic platform and registry data."""
import base64
import io
import json
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import Mock

import pytest
import typer
from typer.testing import CliRunner

from caraer_cli import app_sync
from caraer_cli.api import repository as api
from caraer_cli.commands import apps
from caraer_cli.context import AppContext
from caraer_cli.project import repository, repository_pack
from caraer_cli.project.scaffold import scaffold_app_project
from caraer_cli.state.config import CliConfig, ProfileConfig

APP = "55555555-0000-0000-0000-000000000001"
FOLDER = "apps/site"
MODULE = """---
export const manifest = { name: '%s', label: 'Module', kind: 'section', category: 'content', fields: [] };
---
<div>%s</div>
"""


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def write_module(root, name, text):
    entry = root / "content/app/modules" / name / "index.astro"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(MODULE % (name, text))
    return entry


@pytest.fixture
def repo(tmp_path, monkeypatch):
    origin = tmp_path / "source"
    origin.mkdir()
    git(origin, "init", "-b", "main")
    git(origin, "config", "user.name", "Fixture")
    git(origin, "config", "user.email", "fixture@example.test")
    app = origin / FOLDER
    scaffold_app_project(app, app_uuid=APP, src_dir="content", sample_module=None, sample_function=None, template="default",
                         app_payload=apps.build_public_app_placeholder(label="Demo", name="demo"))
    write_module(app, "schedule", "old schedule")
    (app / "content/app/modules/schedule/design.md").write_text("Keep local design notes")
    (origin / "README.md").write_text("Monorepo documentation")
    git(origin, "add", ".")
    git(origin, "commit", "-qm", "base")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{origin.as_uri()}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/acme/demo.git")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    return origin


@pytest.fixture
def cli(monkeypatch):
    profile = ProfileConfig(base_url="http://localhost", app_uuid=APP)
    context = AppContext(CliConfig(active_profile="dev", profiles={"dev": profile}), "dev", profile, "test", "json", False)
    app = typer.Typer()
    app.add_typer(apps.app, name="apps")

    @app.callback()
    def setup(ctx: typer.Context):
        ctx.obj = context

    return lambda *args: CliRunner().invoke(app, ["apps", *map(str, args)])


def success(result):
    assert result.exit_code == 0, (result.output, result.exception)


def package(sha_dir, repo, *, registry=None, deployed=None, **request):
    sha_dir.mkdir()
    snapshot = sha_dir / "source.zip"
    with snapshot.open("wb") as target:
        subprocess.run(["git", "-C", str(repo), "archive", "--prefix=owner-repo-sha/", "--format=zip", "HEAD"],
                       stdout=target, check=True)
    if registry:
        (sha_dir / "catalog.tgz").write_bytes(registry)
    if deployed:
        (sha_dir / "deployed.zip").write_bytes(deployed)
    (sha_dir / "request.json").write_text(json.dumps(
        {"appUuid": APP, "package": "@caraer/demo", "version": "0.1.52", "path": FOLDER} | request))
    # Same interpreter arguments as the backend worker.
    return subprocess.run([sys.executable, "-I", "-m", "caraer_cli.project.repository_pack", str(sha_dir)],
                          capture_output=True, text=True)


def test_packer_uses_selected_app_and_separates_env_names_from_values(repo, tmp_path):
    app = repo / FOLDER
    (app / ".env").write_text("ACCESS_TOKEN=fixture-secret")
    (app / "content/app/.env.local").write_text("fixture-secret")
    asset = app / "content/app/modules/schedule/image.png"
    asset.write_bytes(b"\x00\xff")
    git(repo, "add", "-f", str(app / ".env"), str(app / "content/app/.env.local"), str(asset))
    git(repo, "commit", "-qm", "files")
    deployed = io.BytesIO()
    with zipfile.ZipFile(deployed, "w") as archive:
        archive.writestr(".env", "ACCESS_TOKEN=fixture-secret\nexport SECOND_KEY=x")
    a = tmp_path / "a"
    result = package(a, repo, deployed=deployed.getvalue())
    assert result.returncode == 0, result.stderr
    report = json.loads((a / "result.json").read_text())
    assert report["environmentKeys"] == ["ACCESS_TOKEN", "SECOND_KEY"]
    assert report["modules"][0]["name"] == "schedule"
    with zipfile.ZipFile(a / "project.zip") as z:
        assert all(".env" not in p and "README" not in p and FOLDER not in p for p in z.namelist())
        assert "content/app/.build/manifest.json" in z.namelist()
    with tarfile.open(a / "package.tgz") as t:
        assert t.extractfile("package/modules/schedule/image.png").read() == asset.read_bytes()
    b = tmp_path / "b"
    result = package(b, repo, registry=(a / "package.tgz").read_bytes(), deployed=(a / "project.zip").read_bytes())
    assert result.returncode == 0, result.stderr
    same = json.loads((b / "result.json").read_text())
    assert same["moduleDifferences"] == same["projectDifferences"] == []
    write_module(app, "hero", "new hero")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "hero")
    c = tmp_path / "c"
    assert package(c, repo, registry=(a / "package.tgz").read_bytes()).returncode == 0
    assert "modules/hero/index.astro" in json.loads((c / "result.json").read_text())["moduleDifferences"]
    assert package(tmp_path / "wrong", repo, appUuid="different").returncode != 0


def test_adoption_requires_an_explicit_app_folder_for_monorepos(repo, tmp_path):
    (repo / "caraer.json").write_text(json.dumps({"name": "another", "appUuid": "another-app"}))
    git(repo, "add", "caraer.json")
    git(repo, "commit", "-qm", "root workspace")
    implicit = package(tmp_path / "ambiguous", repo, path=".", autoRoot="true")
    assert implicit.returncode != 0 and "Choose --path explicitly" in implicit.stderr
    explicit = package(tmp_path / "selected", repo, path=FOLDER)
    assert explicit.returncode == 0, explicit.stderr


def test_worker_packages_deliberate_final_retirement(repo, tmp_path):
    git(repo, "rm", "-rq", FOLDER + "/content/app/modules")
    git(repo, "commit", "-qm", "explicitly remove last module")
    release = tmp_path / "empty-release"
    assert package(release, repo, retireLastModule="true").returncode == 0
    assert json.loads((release / "result.json").read_text())["modules"] == []
    with tarfile.open(release / "package.tgz") as archive:
        manifest = json.load(archive.extractfile("package/package.json"))
        assert manifest["name"] == "@caraer/demo" and manifest["version"] == "0.1.52"


@pytest.mark.parametrize("path", ["../outside", "/absolute", "a//b", "a/../b", "a\\b"])
def test_worker_rejects_non_relative_folder(path):
    with pytest.raises(ValueError):
        repository_pack.safe_parts(path)


def test_worker_rejects_symlink_before_packing(tmp_path):
    source = tmp_path / "source.zip"
    member = zipfile.ZipInfo("owner-commit/apps/site/content/link")
    member.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(source, "w") as z:
        z.writestr(member, "elsewhere")
    with pytest.raises(ValueError, match="symbolic link"):
        repository_pack.extract_workspace(source, FOLDER, tmp_path / "extracted")


def test_link_clone_fast_forward_release_and_unlink(cli, repo, tmp_path, monkeypatch):
    base = git(repo, "rev-parse", "HEAD")
    state = {"linked": False, "repository": "acme/demo", "path": FOLDER, "branch": "main",
             "baselineCommit": base, "baselineCatalog": "0.1.50", "publishedCatalog": "0.1.50", "head": base}
    releases = []
    calls = []
    client = Mock()
    monkeypatch.setattr(AppContext, "api_client", lambda obj: client)
    monkeypatch.setattr(apps.apps_api, "fetch_app", lambda *a, **k: {"data": {"uuid": APP, "repositoryLinked": state["linked"]}})
    monkeypatch.setattr(api, "user_token", lambda c, u: "developer-grant")

    def request(method, path, **kwargs):
        calls.append((method, path))
        if method == "DELETE":
            assert "github_user_token" not in kwargs
            state["linked"] = False
            return {"data": {"linked": False}}
        assert kwargs["github_user_token"] == "developer-grant"
        body = kwargs.get("json_body") or {}
        if path.endswith("/link"):
            if body.get("apply"):
                assert body["expectedHead"] == base and body["expectedCatalog"] == "0.1.50"
                state["linked"] = True
            return {"data": {"commit": base, "head": base, "catalog": "0.1.50", "activeBuild": "build",
                             "moduleDifferences": [], "projectDifferences": []}}
        if path.endswith("/releases"):
            releases.append(body)
            return {"data": {"appUuid": APP, "sourceCommit": body["commit"], "target": body["target"],
                             "expectedCatalog":"0.1.50", "expectedGeneration":"fixture"}}
        return {"data": state.copy()}

    client.request.side_effect = request
    success(cli("repo", "status", APP))
    assert not calls
    success(cli("repo", "link", APP, "acme/demo", "--path", FOLDER, "--branch", "main", "--yes"))
    clone = tmp_path / "developer"
    success(cli("pull", APP, "--dir", clone, "--no-select"))
    assert (clone / "README.md").exists()
    root = clone / FOLDER
    monkeypatch.chdir(root)
    success(cli("validate"))
    success(cli("repo", "status"))
    readme = clone / "README.md"
    readme.write_text("developer changes")
    assert cli("push", "--yes", "--version", "1.0.0").exit_code != 0
    assert cli("pull", APP, "--dir", clone, "--no-select").exit_code != 0
    assert readme.read_text() == "developer changes" and releases == []
    readme.write_text("Monorepo documentation")
    git(clone, "switch", "-c", "feature")
    assert cli("pull", APP, "--dir", clone, "--no-select").exit_code != 0
    assert git(clone, "branch", "--show-current") == "feature"
    git(clone, "switch", "main")
    write_module(repo / FOLDER, "schedule", "new schedule")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "schedule")
    state["head"] = git(repo, "rev-parse", "HEAD")
    assert cli("push", "--yes", "--version", "1.0.0").exit_code != 0
    assert git(clone, "status", "--porcelain") == ""
    success(cli("pull", APP, "--no-select"))
    success(cli("push", "--yes", "--version", "1.0.0", "--target", "sandbox"))
    assert [r.get("dryRun", False) for r in releases] == [True, False]
    assert all(r["commit"] == state["head"] and r["target"] == "sandbox" for r in releases)
    assert all("archiveBase64" not in r and "tarballBase64" not in r for r in releases)
    monkeypatch.setattr(api, "user_token", lambda *a: pytest.fail("GitHub offline"))
    success(cli("repo", "unlink", APP, "--yes"))
    success(cli("repo", "status", APP))
    assert git(clone, "rev-parse", "HEAD") == state["head"]


def test_reconcile_prepares_independent_branch_preserving_both_editors(cli, repo, tmp_path, monkeypatch):
    base = git(repo, "rev-parse", "HEAD")
    # The catalog has a new hero on the old schedule baseline.
    write_module(repo / FOLDER, "hero", "CMS hero")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "synthetic catalog")
    distant = tmp_path / "package"
    assert package(distant, repo).returncode == 0
    git(repo, "switch", "-c", "release", base)
    write_module(repo / FOLDER, "schedule", "Git schedule")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Git editor")
    head = git(repo, "rev-parse", "HEAD")
    git(repo, "remote", "add", "origin", "https://github.com/acme/demo.git")
    info = {"linked": True, "path": FOLDER, "branch": "release", "repository": "acme/demo",
            "baselineCommit": base, "head": head}
    client = Mock()
    client.request.return_value = {"data": {"package": "@caraer/demo", "version": "0.1.52", "modules": ["schedule","hero"],
                                  "tarballBase64": base64.b64encode((distant / "package.tgz").read_bytes()).decode()}}
    monkeypatch.setattr(AppContext, "api_client", lambda obj: client)
    monkeypatch.setattr(apps.apps_api, "fetch_app", lambda *a: {"data": {"repositoryLinked": True}})
    monkeypatch.setattr(api, "request", lambda *a: info)
    monkeypatch.setattr(api, "user_token", lambda *a: "fixture")
    monkeypatch.chdir(repo / FOLDER)
    review = tmp_path / "cms-review"
    success(cli("repo", "reconcile", "--worktree", review))
    assert "Git schedule" in (repo / FOLDER / "content/app/modules/schedule/index.astro").read_text()
    assert "CMS hero" in (review / FOLDER / "content/app/modules/hero/index.astro").read_text()
    assert (review / FOLDER / "content/app/modules/schedule/design.md").is_file()
    git(review, "add", ".")
    git(review, "commit", "-qm", "reviewed import")
    git(repo, "merge", "--no-edit", git(review, "rev-parse", "HEAD"))
    merged = tmp_path / "merged"
    assert package(merged, repo).returncode == 0
    with tarfile.open(merged / "package.tgz") as archive:
        assert b"CMS hero" in archive.extractfile("package/modules/hero/index.astro").read()
        assert b"Git schedule" in archive.extractfile("package/modules/schedule/index.astro").read()


@pytest.mark.parametrize("existing_git", [False, True])
def test_unlinked_init_pull_validate_build_and_deploy_with_github_offline(cli, tmp_path, monkeypatch, existing_git):
    root = tmp_path / "ordinary"
    root.mkdir()
    if existing_git:
        git(root, "init", "-b", "main")
        git(root, "remote", "add", "origin", "https://github.com/acme/unrelated.git")
    monkeypatch.chdir(root)
    monkeypatch.delenv("CARAER_GITHUB_USER_TOKEN", raising=False)
    monkeypatch.setattr("caraer_cli.project.scaffold.install_npm_dependencies", lambda root: False)
    monkeypatch.setattr(api, "user_token", lambda *a: pytest.fail("unlinked app requested GitHub authorization"))
    monkeypatch.setattr(repository, "pull", lambda *a, **k: pytest.fail("unlinked pull opened GitHub"))
    remote = apps.build_public_app_placeholder(label="Ordinary", name="ordinary")
    remote.update(uuid=APP, platformVersion=2)
    calls = []
    client = Mock()
    client.context.timeout_seconds = 30

    def request(method, path, **kwargs):
        assert "github_user_token" not in kwargs and "repository" not in path
        calls.append((method, path))
        if path.endswith("/cms-modules/source"):
            return {"data": {"version": "", "modules": []}}
        if path.endswith("/cms-modules/package"):
            return {"data": []}
        if path.endswith("/builds") and method == "POST":
            body = kwargs["json_body"]
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(body["archiveBase64"]))) as z:
                assert "caraer.json" in z.namelist()
            return {"data": {"uuid": "build", "version": "1.0.0", "status": "READY"}}
        if path.endswith("/deploy") and method == "POST":
            return {"data": {"uuid": "deploy", "resultsJson": '{"schedules":[]}', "target": "sandbox"}}
        if path.endswith("/builds") and method == "GET":
            return {"data": []}
        if method == "GET" and path.endswith(APP):
            return {"data": remote}
        if path == "/api/v2/developer-projects":
            return {"data": {"uuid": "project", "appUuid": APP}}
        if method == "GET" and path.endswith("/project"):
            return {"data": {}}
        raise AssertionError((method, path))

    client.request.side_effect = request
    monkeypatch.setattr(AppContext, "api_client", lambda obj: client)
    monkeypatch.setattr(apps, "_save_selection", lambda *a, **k: None)
    for name in ("pull_functions", "pull_webhooks", "pull_schedules", "pull_inbound", "pull_external_oauth_providers",
                 "push_manifest", "track_functions"):
        monkeypatch.setattr(app_sync, name, Mock(return_value={}))
    monkeypatch.setattr(app_sync, "_selected_company_subdomain", lambda c: None)
    success(cli("init", "--app", APP, "--dir", root, "--template", "default", "--no-select"))
    # Serve a Caraer archive of the original workspace to its ordinary pull route.
    from caraer_cli.project.schema import load_workspace
    archive = app_sync.projects_api.pack_project_archive(root, load_workspace(root)).read_bytes()
    monkeypatch.setattr(app_sync.projects_api, "download_deployed_source", lambda *a: archive)
    success(cli("pull", APP, "--dir", root, "--no-select"))
    success(cli("validate"))
    success(cli("push", "--yes", "--version", "1.0.0", "--target", "sandbox"))
    assert any(m == "POST" and p.endswith("/builds") for m, p in calls)
    assert any(m == "POST" and p.endswith("/deploy") for m, p in calls)


def test_private_grant_needs_verified_transport(monkeypatch):
    from caraer_cli.api.client import CaraerApiClient, RequestContext
    monkeypatch.setenv("CARAER_GITHUB_USER_TOKEN", "synthetic-personal-grant")
    for url, verify in [("http://caraer.example",True), ("https://caraer.example",False)]:
        client = CaraerApiClient(RequestContext(url, "tenant", company_uuid=None, verify_ssl=verify))
        with pytest.raises(ValueError, match="verified HTTPS"):
            api.user_token(client, APP)
