"""Validate portable modules and reuse the standard authenticated release flow."""
import json
import subprocess
import sys

import typer
from caraer_cli.app_sync import resolve_app_root
from caraer_cli.project.sdk import BUNDLE, inspect_sdk
from caraer_cli.project.schema import load_workspace

app = typer.Typer(no_args_is_help=True, help="Inspect, validate, preview and publish app modules.")

def project(ctx):
    root=resolve_app_root(app_file=ctx.obj.pinned_app_file)
    return root,load_workspace(root)

@app.command()
def registry():
    """Show approved packages, host capabilities and runtime version."""
    typer.echo((BUNDLE/"registry.json").read_text())

@app.command()
def validate(ctx:typer.Context):
    """Explain native eligibility and iframe selection."""
    root,config=project(ctx)
    layouts=inspect_sdk(root,config)
    if not layouts:
        raise typer.BadParameter("No app module found")
    for name,item in layouts.items():
        typer.echo(f"{name}  {item['mode']}  runtime {item['runtime']}  {item.get('reason','')}")

@app.command()
def publish(ctx:typer.Context):
    """Validate first, then use apps push for the entire linked project."""
    validate(ctx)
    root,_=project(ctx)
    raise typer.Exit(subprocess.call([sys.executable,"-m","caraer_cli.main","apps","push","--file",str(root)],cwd=root))

@app.command()
def dev(ctx:typer.Context,port:int=typer.Option(4175,min=1024,max=65535)):
    """Preview a fixture in a local-only browser without company credentials."""
    root,config=project(ctx)
    validate(ctx)
    from caraer_cli.project.module_layout import module_directories
    from caraer_cli.project.paths import modules_dir
    from caraer_cli.project.sdk import has_sdk_source

    base = modules_dir(root, config.srcDir)
    entries = [folder.relative_to(base).as_posix() for folder in module_directories(base)
               if has_sdk_source(folder)]
    raise typer.Exit(subprocess.call(["node", str(root / ".caraer-sdk" / "dev.mjs"), str(base), str(port), *entries], cwd=root))
