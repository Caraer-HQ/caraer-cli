"""Portable previews use the standard CMS catalog and a single TSX authoring entry."""
import json
from pathlib import Path
import shutil
import subprocess

from caraer_cli.project.paths import modules_dir

BUNDLE = Path(__file__).resolve().parents[1] / "module_sdk"

def field(name, label, kind="SINGLE_LINE", **kwargs):
    return {"name":name, "label":label, "type":kind, **kwargs}

def choice(name,label,items):
    return field(name,label,"SINGLE_SELECT",defaultValue=items[0],
                 options=[{"name":n,"label":n.capitalize()} for n in items])

FIELDS = [
    field("title_property","Record title","PROPERTY_SINGLE_SELECT",required=True),
    field("related_object","Related object","OBJECT_SINGLE_SELECT",required=True),
    field("relation","Relation",required=True),
    field("related_title","Related record title",required=True),
    field("chart_value","Chart value property",required=True),
    choice("title_format","Related title format",["text","month"]),
    field("filter_property","Filter property (optional)"),
    field("filter_value","Exact value for list and same-source total"),
    field("metric_label","Metric label"),
    field("list_label","List label"),
    field("sort_property","Sort property",defaultValue="createdAt"),
    choice("direction","Order",["desc","asc"]),
    choice("limit","Number of records",["5","3","10","20"]),
    field("aggregate_object","Aggregate object (optional)","OBJECT_SINGLE_SELECT"),
    field("aggregate_relation","Aggregate relation (optional)"),
    field("aggregate_property","Aggregate value property (optional)"),
    choice("operation","Operation",["sum","count","average","min","max"]),
    field("currency","Source currency (ISO code)"),
    field("display_currency","Converted currency (ISO code)"),
]

LAYOUT = """import { Card, RecordLink, Metric, RevenueChart3D, RelatedRecords } from "@caraer/module-sdk";

export default (
  <Card>
    <RecordLink mode="detail" />
    <Metric label="Total" />
    <RevenueChart3D mode="sidebar" />
    <RelatedRecords mode="sidebar" alternate="detail" />
  </Card>
);
"""
GUIDE = """
## App modules

Use `caraer modules registry` to inspect approved capabilities. A static SDK
layout can render inline. Custom React, including shared or third-party imports,
runs as a whole in an iframe. Edit `dashboard/<name>/module.tsx` for aggregate
widgets. Use `useDashboard()` for totals and ordered buckets by single-select option.

Edit the preview in `src/app/modules/preview/<name>/module.tsx` or `src/app/modules/<name>/module.tsx` in a flat project. The Astro file adapts the
manifest to the existing catalog and provides a static fallback. Keep credentials
out of the module. Configure installation grants for the source and target objects,
the relation, the selected fields and the sort property. The viewer must also have access.

Run `caraer modules validate` to see the selected renderer. Set `render` in
`module.json` to `native` to reject incompatible imports or `iframe` to force
isolation. Use `caraer modules dev` for fixture data, then `caraer modules publish`
to use the normal app release workflow. Publishing can deploy the linked app.
"""
def scaffold_sdk(root,config,name,label=None,force=False,kind="preview"):
    from caraer_cli.project.module_layout import destination
    path = destination(modules_dir(root, config.srcDir), "app", name, kind)
    if path.exists() and not force:
        raise FileExistsError(path)
    path.mkdir(parents=True,exist_ok=True)
    manifest=dict(name=name,kind="preview",label=label or name.replace("_"," ").title(),
                  category="previews",fields=FIELDS,recordPreview={"titleField":"title_property"})
    layout=LAYOUT
    if kind=="dashboard":
        manifest.update(kind="dashboard",category="listing",fields=[])
        manifest.pop("recordPreview")
        layout='import {useDashboard} from "@caraer/module-sdk";\nexport default function Dashboard(){const {buckets}=useDashboard();return <ol>{buckets.map(b=><li key={b.name}>{b.label} · {b.count}</li>)}</ol>}\n'
    (path/"module.tsx").write_text(layout)
    (path/"module.json").write_text('{"render":"auto"}\n')
    (path/(name+".astro")).write_text("---\nexport const manifest = "+json.dumps(manifest,indent=2)+
        ";\nconst { fields } = Astro.props;\n---\n<span data-caraer-field='title_property'>{fields.title_property}</span>\n")
    pkg=root/"package.json"
    meta=json.loads(pkg.read_text()) if pkg.exists() else {"private":True,"name":config.name}
    meta.setdefault("devDependencies",{})["@caraer/module-sdk"]="file:./.caraer-sdk"
    for dependency, version in (("react", "19.2.8"), ("react-dom", "19.2.8"),
                                ("@types/react", "19.3.4"), ("typescript", "5.9.3")):
        if dependency not in meta.get("dependencies", {}):
            meta["devDependencies"].setdefault(dependency, version)
    pkg.write_text(json.dumps(meta,indent=2)+"\n")
    from caraer_cli.project.scaffold import TSCONFIG_CONTENTS
    tsconfig = root / "tsconfig.json"
    if not tsconfig.exists() or tsconfig.read_text() == TSCONFIG_CONTENTS:
        project = json.loads(TSCONFIG_CONTENTS)
        project["compilerOptions"].update(jsx="react-jsx", allowImportingTsExtensions=True)
        tsconfig.write_text(json.dumps(project, indent=2) + "\n")
    shutil.copytree(BUNDLE,root/".caraer-sdk",dirs_exist_ok=True)
    from caraer_cli.project.module_layout import MODULE_GUIDE
    readme=root/"README.md"
    current=readme.read_text() if readme.exists() else "# Your Caraer app\n"+MODULE_GUIDE
    if "## App modules" not in current.splitlines():
        readme.write_text(current+GUIDE)
    return path

def has_sdk_source(directory: Path) -> bool:
    """Cheap candidate check. The TypeScript parser makes the final decision."""
    source = directory / "module.tsx"
    return source.is_file() and "@caraer/module-sdk" in source.read_text(encoding="utf-8")


def inspect_sdk(root,config):
    result={}
    from caraer_cli.project.module_layout import module_directories
    for directory in module_directories(modules_dir(root, config.srcDir)):
        entry = directory / "module.tsx"
        manifest=entry.with_name("module.json")
        if not has_sdk_source(entry.parent):
            continue  # An existing Astro module may have a TSX helper.
        if manifest.is_file():
            from jsonschema import Draft202012Validator
            schemas=Path(__file__).resolve().parents[1]/"schemas"
            if not schemas.is_dir(): schemas=schemas.parent.parent/"schemas"
            options=json.loads(manifest.read_text())
            errors=list(Draft202012Validator(json.loads((schemas/"module.schema.json").read_text())).iter_errors(options))
            if errors: raise ValueError(f"{manifest}: {errors[0].message}")
            if "viewRecords" in options:
                from caraer_cli.project.modules_manifest import parse_manifest_file
                astro = directory / f"{directory.name}.astro"
                if not astro.is_file():
                    astro = directory / "index.astro"
                if not astro.is_file() or parse_manifest_file(astro).get("kind") != "dashboard":
                    raise ValueError(f"{manifest}: viewRecords requires a dashboard module")
        compiler=root/".caraer-sdk"/"compiler.mjs"
        if not compiler.is_file():
            raise ValueError("Missing SDK compiler. Add a preview using caraer apps add module.")
        run=subprocess.run(["node",str(compiler),str(entry.parent)],cwd=root,text=True,capture_output=True)
        if run.returncode:
            raise ValueError(run.stderr.strip())
        layout = json.loads(run.stdout)
        if layout is None:
            continue
        result[entry.parent.name] = layout
    return result
