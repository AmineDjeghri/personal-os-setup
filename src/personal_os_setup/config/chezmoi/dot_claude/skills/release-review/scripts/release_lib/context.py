"""The config an app reads, for the LLM: every file of its chezmoi folder, with the path it gets on the machine."""

from pathlib import Path

FILE_CAP = 20 * 1024
APP_CAP = 80 * 1024
SKIP_DIRS = {"__pycache__", ".git"}
# chezmoi source-state attribute prefixes (https://www.chezmoi.io/reference/source-state-attributes/)
PREFIXES = ("after_", "before_", "create_", "empty_", "encrypted_", "exact_", "executable_", "external_",
            "literal_", "modify_", "once_", "onchange_", "private_", "readonly_", "remove_", "symlink_")


def target_name(part):
    """One chezmoi source path component -> its target name ('private_dot_ssh' -> '.ssh')."""
    changed = True
    while changed:
        changed = False
        for prefix in PREFIXES:
            if part.startswith(prefix):
                part, changed = part[len(prefix):], True
    if part.startswith("dot_"):
        part = "." + part[4:]
    return part.removesuffix(".tmpl")


def is_external(rel):
    """True for a config path outside the chezmoi source: absolute or ~/ (a file only this box has)."""
    return rel.startswith(("/", "~/"))


def describe(rel):
    """'dot_config/hypr/binds.lua' -> ('~/.config/hypr/binds.lua', ''), scripts and templates labelled."""
    if is_external(rel):
        return str(Path(rel).expanduser()), ""
    parts = Path(rel).parts
    name = parts[-1]
    if name.startswith("run_"):
        return f"script ({'once' if '_once_' in name else 'on change' if '_onchange_' in name else 'every apply'})", ""
    label = " (template)" if name.endswith(".tmpl") else ""
    return "~/" + "/".join(target_name(p) for p in parts), label


def find_folders(root, names):
    """Folders under <chezmoi>/dot_config whose target name matches one of `names` (case-insensitive)."""
    base = Path(root) / "dot_config"
    if not base.is_dir():
        return []
    wanted = {n.lower() for n in names if n}
    return [f"dot_config/{d.name}/" for d in sorted(base.iterdir())
            if d.is_dir() and target_name(d.name).lower() in wanted]


def candidate_names(entry, pkg=None):
    names = [entry["name"], (entry.get("repo") or "/").split("/")[1]]
    if pkg:
        for suffix in ("-bin", "-git", "-appimage"):
            names.append(pkg.name.removesuffix(suffix))
    return names


def files_of(root, rels):
    """(rel, path) for every file under the given chezmoi-relative files/folders, sorted, junk skipped."""
    out = []
    for rel in rels:
        if is_external(rel):  # a missing external path is skipped, not an error
            base = Path(rel).expanduser()
            found = [base] if base.is_file() else sorted(f for f in base.rglob("*") if f.is_file()) if base.is_dir() else []
            out += [(str(f), f) for f in found if not (SKIP_DIRS & set(f.parts)) and f.suffix != ".pyc"]
            continue
        path = Path(root) / rel
        if path.is_file():
            out.append((rel.rstrip("/"), path))
        elif path.is_dir():
            for f in sorted(path.rglob("*")):
                if f.is_file() and not (SKIP_DIRS & set(f.relative_to(root).parts)) and f.suffix != ".pyc":
                    out.append((f.relative_to(root).as_posix(), f))
    return out


def render(root, rels, file_cap=FILE_CAP, app_cap=APP_CAP):
    """Markdown: each file with its target path and content, capped per file and per app."""
    out, budget = [], app_cap
    for rel, path in files_of(root, rels):
        data = path.read_bytes()
        target, label = describe(rel)
        head = f"### `{rel}` → {target}{label}"
        if b"\0" in data[:4096]:
            out.append(f"{head}\n(binary, {len(data)} bytes: not shown)")
            continue
        text = data.decode("utf-8", "replace")
        shown = text[: min(file_cap, max(budget, 0))]
        budget -= len(shown)
        note = "" if len(shown) == len(text) else f"\n… cut: {len(text) - len(shown)} more characters in {rel}"
        out.append(f"{head}\n```\n{shown}\n```{note}" if shown else f"{head}\n(not shown: over the {app_cap // 1024} KB cap)")
    return "\n\n".join(out) if out else "(no config files in this repo for this app)"
