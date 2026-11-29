"""Machine-local settings: ~/.config/personal-os-setup/settings.yaml (never in git).

Same file and same reader in every personal-os-setup skill (copied, not imported: skills deploy independently).
Documented by config/settings.example.yaml in the repo. Only two-level `section: {key: value}` is used, so a
missing PyYAML falls back to a minimal reader.
"""

import os
from pathlib import Path


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def settings_path():
    return Path(os.environ.get("POS_SETTINGS") or config_home() / "personal-os-setup" / "settings.yaml")


def _minimal_yaml(text):
    """`section:` lines and indented `key: value` lines; values stripped of quotes and `# comments`."""
    out, section = {}, None
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.strip().partition(":")
        value = value.strip().strip("'\"")
        if not raw[0].isspace():
            section = key if not value else None
            if value:
                out[key] = value
            else:
                out.setdefault(key, {})
        elif section is not None:
            out[section][key] = value
    return out


def load():
    path = settings_path()
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    try:
        import yaml

        return yaml.safe_load(text) or {}
    except ImportError:
        return _minimal_yaml(text)


def _path(value):
    return Path(os.path.expandvars(str(value))).expanduser() if value else None


def state_dir(tool):
    """Local working state of one tool: paths.state/<tool> (default ~/.local/state/personal-os-setup/<tool>)."""
    base = _path((load().get("paths") or {}).get("state"))
    if base is None:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "personal-os-setup"
    return base / tool


def shared_records_dir():
    """paths.shared_records (a folder synced between machines, e.g. the vault's home-lab/records), or None."""
    return _path((load().get("paths") or {}).get("shared_records"))
