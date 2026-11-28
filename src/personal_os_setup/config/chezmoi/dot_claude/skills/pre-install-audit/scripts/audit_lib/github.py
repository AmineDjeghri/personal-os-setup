"""GitHub repo: owner/repo metadata, shallow clone, install-hook scan."""

from pathlib import Path

from .core import Finding, clone, get_json, history, iso_age_days, scan_tree

NAME = "GitHub"


def meta(slug):
    """Repo + owner trust signals. Advisory: on rate limit, returns a note and no findings."""
    notes, sev = [], []
    try:
        r = get_json(f"https://api.github.com/repos/{slug}")
        u = get_json(r["owner"]["url"])
    except Exception as e:  # noqa: BLE001 - rate limit etc.: metadata is advisory, the scan still runs
        return [f"github metadata unavailable: {e}"], []
    notes.append(f"stars={r['stargazers_count']} forks={r['forks_count']} created={iso_age_days(r['created_at'])}d ago pushed={iso_age_days(r['pushed_at'])}d ago")
    notes.append(f"owner={u['login']} ({u['type']}) account_age={iso_age_days(u['created_at'])}d public_repos={u['public_repos']}")
    notes.append(f"archived={r['archived']} fork={r['fork']} license={(r.get('license') or {}).get('spdx_id')} default_branch={r['default_branch']}")
    if r["fork"]:
        sev.append(Finding("REVIEW", "is-fork", slug, 0, (r.get("parent") or {}).get("full_name", ""), "fork: compare against the original, forks are a common impersonation vector"))
    if r["stargazers_count"] < 10:
        sev.append(Finding("REVIEW", "low-stars", slug, 0, str(r["stargazers_count"]), "very few stars"))
    if iso_age_days(r["created_at"]) < 30:
        sev.append(Finding("REVIEW", "new-repo", slug, 0, "", "repo is under 30 days old"))
    return notes, sev


def audit(target, tmp, previous=None):
    slug = target.removeprefix("https://github.com/").removesuffix(".git").strip("/")
    notes, sev = meta(slug)
    repo = Path(tmp) / slug.replace("/", "_")
    clone(f"https://github.com/{slug}.git", repo)
    n2, s2 = history(repo)
    findings, files = scan_tree(repo, only_hooks=True)
    return notes + n2, sev + s2 + findings, files
