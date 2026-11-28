"""Parsing pending-update lists shared by every manager: the generic `name old -> new` form."""

import re

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# optional menu index ("2  "), optional "repo/" prefix, name, old, ->, new
ARROW = re.compile(r"^\s*(?:\d+\s+)?(?:([\w-]+)/(?=[^/\s]+\s))?(@?[A-Za-z0-9._+/-]+)\s+(\S+)\s+->\s+(\S+)")


def parse_arrows(text):
    """[{name, old, new, repo}] from `name old -> new` lines; prompts (`::`) and headers are ignored."""
    out = []
    for line in ANSI.sub("", text).splitlines():
        m = ARROW.match(line)
        if m and not line.lstrip().startswith(("::", "==>")):
            repo, name, old, new = m.groups()
            out.append({"name": name, "old": old, "new": new, "repo": repo})
    return out
