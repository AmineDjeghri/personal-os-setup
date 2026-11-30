"""Saved verdicts: one JSON line per audit, so the same version from the same source is not audited twice.

Where: <paths.shared_records>/audits.jsonl when settings.yaml sets it (a folder synced between machines, e.g. the
vault's home-lab/records with `merge=union` in its .gitattributes), else <paths.state>/pre-install-audit/audits.jsonl.
Append-only: several machines may write the same file; readers take the newest matching line.
"""

import json
import platform
from datetime import UTC, datetime

from . import settings

FILE = "audits.jsonl"


def path():
    shared = settings.shared_records_dir()
    return (shared if shared else settings.state_dir("pre-install-audit")) / FILE


def read(where=None):
    p = where or path()
    out = []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue  # a half-written line (crash, merge) is skipped, never fatal
        if isinstance(rec, dict) and {"manager", "package", "version", "verdict"} <= set(rec):
            out.append(rec)
    return out


def find(manager, package, version, fingerprint=None, previous=None, where=None):
    """Newest verdict that covers this request, or None.

    Same manager, package, version and fingerprint (a different fingerprint = the content changed after that
    audit; no fingerprint, as for winget = version match only). A full audit (`from` empty) covers every request;
    a diff audit (`from` X) only covers a request diffing from the same X, since it judged the change alone.
    """
    hits = [r for r in read(where)
            if (r["manager"], r["package"], str(r["version"])) == (manager, package, str(version))
            and r.get("fingerprint") == fingerprint and r["verdict"] in ("OK", "REVIEW", "AVOID")
            and r.get("from") in (None, previous)]
    return max(hits, key=lambda r: r.get("at", "")) if hits else None


def add(manager, package, version, fingerprint, verdict, previous=None, findings=0, where=None):
    """Append one verdict. Only real verdicts are saved: an audit that did not run (ERROR) is not a record."""
    if verdict not in ("OK", "REVIEW", "AVOID"):
        return None
    rec = {"at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "host": platform.node() or "unknown",
           "manager": manager, "package": package, "version": str(version), "fingerprint": fingerprint,
           "from": previous, "verdict": verdict, "findings": findings}
    p = where or path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec
