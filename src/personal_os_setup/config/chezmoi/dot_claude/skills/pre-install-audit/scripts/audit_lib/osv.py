"""OSV.dev for npm/PyPI: versions reported as malicious (OpenSSF malicious-packages feed) and known vulns."""

from .core import Finding, post_json

API = "https://api.osv.dev/v1/query"


def findings(name, ver, vulns):
    """Pure (unit-testable). MAL-* = reported malicious: AVOID. Other ids: a note, not a verdict."""
    notes, sev = [], []
    mal = [v for v in vulns if v.get("id", "").startswith("MAL-") or any(a.startswith("MAL-") for a in v.get("aliases", []))]
    for v in mal:
        sev.append(Finding("AVOID", "known-malicious", name, 0, v["id"], (v.get("summary") or "reported as malicious") + " (OSV)"))
    other = sorted(v["id"] for v in vulns if v not in mal)
    if other:
        more = f" (+{len(other) - 5} more)" if len(other) > 5 else ""
        notes.append(f"osv: {len(other)} known vulnerabilit{'y' if len(other) == 1 else 'ies'} in {ver}: {', '.join(other[:5])}{more}")
    elif not mal:
        notes.append("osv: no reports for this version")
    return notes, sev


def check(ecosystem, name, ver):
    """ecosystem: 'npm' or 'PyPI'. Advisory: a failed lookup is a note, never an error."""
    try:
        data = post_json(API, {"package": {"name": name, "ecosystem": ecosystem}, "version": ver})
    except Exception as e:  # noqa: BLE001
        return [f"osv: lookup failed ({type(e).__name__})"], []
    return findings(name, ver, data.get("vulns", []))
