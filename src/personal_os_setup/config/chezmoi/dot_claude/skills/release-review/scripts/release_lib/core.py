"""Shared primitives: HTTP with an optional GitHub token, version keys. Nothing here changes the machine."""

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "release-review/1 (+https://github.com/AmineDjeghri/personal-os-setup)"
MAX_BODY = 16 * 1024 * 1024  # 30 chezmoi releases with their asset lists already pass 4 MB
_token = None


class ReviewError(Exception):
    """The review could not run (config, network, usage): exit 3, never a result."""


def github_token():
    """GH_TOKEN, else GITHUB_TOKEN, else the `gh auth login` session; None when there is none."""
    global _token
    if _token is None:
        _token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        if not _token and shutil.which("gh"):
            try:
                out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=15)
                _token = out.stdout.strip() if out.returncode == 0 else ""
            except (OSError, subprocess.SubprocessError):
                _token = ""
    return _token or None


def get(url, accept=None, data=None):
    """GET (or POST with `data`) text. 404 returns None; other failures raise ReviewError."""
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    if urllib.parse.urlparse(url).hostname == "api.github.com" and github_token():
        headers["Authorization"] = f"Bearer {github_token()}"  # never sent to any other host
    if data is not None:
        headers["Content-Type"] = "application/json"
    for attempt in (1, 2):  # one retry: GitHub's GraphQL endpoint answers 502/504 now and then
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(MAX_BODY + 1)
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (502, 503, 504) and attempt == 1:
                time.sleep(3)
                continue
            hint = " (GitHub rate limit: set GH_TOKEN or run gh auth login)" if e.code in (403, 429) else ""
            raise ReviewError(f"{url}: HTTP {e.code}{hint}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ReviewError(f"{url}: {getattr(e, 'reason', e)}") from e
    if len(body) > MAX_BODY:
        raise ReviewError(f"{url}: response larger than {MAX_BODY // 1024 // 1024} MB")
    return body.decode("utf-8", "replace")


def get_json(url, accept="application/vnd.github+json", payload=None):
    text = get(url, accept, json.dumps(payload).encode() if payload is not None else None)
    return None if text is None else json.loads(text)


_EPOCH = re.compile(r"^\d+:")
_NUMBERS = re.compile(r"\d+(?:\.\d+)*")


def version_key(version):
    """Comparable key from a tag or package version: 'v5.6.0', '5.6.0-1.1', '1:0.42.0-3', '26.08.04'.

    The pacman epoch and package release (after '-') are dropped, trailing zeros too, so 'v1.2' == '1.2.0'.
    Returns None when the string holds no number (a '-git' revision, 'tip', 'nightly').
    """
    if version is None:
        return None
    text = _EPOCH.sub("", str(version).strip())
    match = _NUMBERS.search(text)
    if not match:
        return None
    parts = [int(p) for p in match.group().split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)
