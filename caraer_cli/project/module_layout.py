"""Source organisation only. Catalog names, exports and renderer selection stay independent."""
import json
from pathlib import Path

from caraer_cli.project.modules_sync import MODULE_KINDS

LEGACY_GROUPS = ("cms", "app")
GROUPS = (*sorted(MODULE_KINDS), *LEGACY_GROUPS)


def is_group(path: Path) -> bool:
    # A flat project can already have a module literally named app or cms.
    return (path.name in GROUPS and path.is_dir()
            and not (path / "index.astro").is_file()
            and not (path / f"{path.name}.astro").is_file())


def init_groups(base: Path, groups=MODULE_KINDS) -> None:
    for name in (*sorted(groups), "_shared"):
        if (base / name).is_symlink():
            raise ValueError("Module groups must be real directories.")
        if (base / name).is_dir() and not is_group(base / name) and name != "_shared":
            continue
        folder = base / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".gitkeep").touch(exist_ok=True)


def ensure_shared_import(root: Path, base: Path) -> None:
    """Use package imports so the same TSX resolves before and after flattening."""
    package = root / "package.json"
    if not package.is_file():
        return
    shared = base / "_shared"
    if shared.is_symlink():
        raise ValueError("Shared components must live in the project.")
    if not shared.exists():
        shared.mkdir(parents=True)
        (shared / ".gitkeep").touch()
    data = json.loads(package.read_text())
    imports = data.setdefault("imports", {})
    if is_group(base / "section") and "#sections/*" not in imports:
        imports["#sections/*"] = "./" + (base / "section").relative_to(root).as_posix() + "/*"
        package.write_text(json.dumps(data, indent=2) + "\n")
    if "#shared/*" not in imports:
        imports["#shared/*"] = "./" + shared.relative_to(root).as_posix() + "/*"
        package.write_text(json.dumps(data, indent=2) + "\n")


def source_roots(base: Path) -> list[Path]:
    groups = [base / group for group in GROUPS if is_group(base / group)]
    if any(folder.is_symlink() for folder in groups):
        raise ValueError("Module groups must be real directories.")
    return [base, *groups]


def module_directories(base: Path) -> list[Path]:
    modules: dict[str, Path] = {}
    roots = source_roots(base)
    for folder in roots:
        if not folder.is_dir():
            continue
        for child in sorted(folder.iterdir()):
            if child.name.startswith((".", "_")) or child in roots or not child.is_dir():
                continue
            if child.is_symlink():
                raise ValueError(f"Module directory cannot be a symlink: {child}")
            if child.name in modules:
                raise ValueError(f"Duplicate module name {child.name}: {modules[child.name]} and {child}")
            modules[child.name] = child
    return [modules[key] for key in sorted(modules)]


def destination(base: Path, group: str, name: str, kind: str) -> Path:
    if kind not in MODULE_KINDS or group not in LEGACY_GROUPS:
        raise ValueError(f"Unknown module target or kind: {group}/{kind}")
    roots = source_roots(base)
    parent = base
    if len(roots) > 1:
        by_kind = any(folder.name in MODULE_KINDS for folder in roots[1:])
        parent = base / (kind if by_kind else group)
        if parent.exists() and not is_group(parent):
            # A pre-existing flat module can have the same name as a kind.
            parent = base
    target = parent / name
    if target in roots or target.is_symlink() or parent.is_symlink():
        raise FileExistsError(f"Module path conflicts with an existing directory: {target}")
    for path in module_directories(base):
        if path.name == name and path != target:
            raise FileExistsError(f"Module {name} already exists in {path.parent}")
    return target


def source_entry(path: Path) -> str:
    parent = path.parent.parent
    root = parent.parent if parent.parent.name == "modules" and is_group(parent) else parent
    return path.relative_to(root).as_posix()


def published_path(base: Path, path: Path) -> Path:
    relative = path.relative_to(base)
    if is_group(base / relative.parts[0]):
        return Path(*relative.parts[1:])
    return relative


def restore_groups(staged: Path, base: Path, metadata: dict) -> None:
    """Restore grouping only after validating the flat package and all its filenames."""
    groups = metadata.get("sourceGroups")
    if groups is None and len(source_roots(base)) == 1:
        return
    if groups is not None and (not isinstance(groups, dict) or
                               any(value not in GROUPS for value in groups.values())):
        raise ValueError("Invalid module source groups")
    roots = source_roots(base)
    by_kind = (any(value in MODULE_KINDS for value in groups.values()) if groups is not None
               else any(folder.name in MODULE_KINDS for folder in roots[1:]))
    previous = {item.name: folder.name for folder in roots[1:]
                for item in folder.iterdir()}
    target = staged.with_name("grouped")
    target.mkdir()
    for item in staged.iterdir():
        if groups is None:
            group = previous.get(item.name)
            if not group and not by_kind:
                group = "app" if (item / "module.tsx").is_file() else "cms"
        else:
            group = groups.get(item.name)
        folder = target / group if group and item.name != "_shared" else target
        folder.mkdir(exist_ok=True)
        item.rename(folder / item.name)
    init_groups(target, MODULE_KINDS if by_kind else LEGACY_GROUPS)
    staged.rmdir()
    target.rename(staged)


MODULE_GUIDE = """
### Module folders

Under `src/app/modules/`, use `section/` and `page/` for the CMS page editor,
`header/` and `footer/` for site chrome, `form/` for forms, `cookie_banner/` for consent,
`preview/` for individual records and `dashboard/` for aggregate widgets.
Keep names unique across folders. Share React code via `_shared/` and `#shared/Label.tsx`.

```sh
caraer apps add module job_list --target cms --kind section
caraer apps add module candidate_card --target app --kind preview
caraer apps add module hiring_pipeline --target app --kind dashboard
```

Run `caraer apps local dev --cms` to preview website modules. For SDK entries,
use `caraer modules validate` then `caraer modules dev` with `fixtures/<name>.json`.
Check the full project with `caraer apps validate` and `caraer apps push --dry-run`.
A real push can deploy the entire linked app.
"""
