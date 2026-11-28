"""A script/file you are about to run (curl | sh, irm | iex targets), or a local path."""

import urllib.parse
from pathlib import Path

from .core import AuditError, Finding, download, host_of, scan_tree

NAME = "URL"


def audit(url, tmp, previous=None):
    p, sha, data = download(url, Path(tmp) / (Path(urllib.parse.urlparse(url).path).name or "download"), limit=8 * 1024 * 1024)
    notes = [f"{len(data)} bytes from {host_of(url)}; sha256 below, pin it if you run it", "sha256=" + sha]
    sev = []
    if url.startswith("http://"):
        sev.append(Finding("AVOID", "plain-http", url, 0, "", "downloaded over plain HTTP: tamperable in transit"))
    findings, files = scan_tree(p)  # a single file is scanned as install-time code: you are about to run it
    return notes, sev + findings, files


def audit_path(target, tmp=None, previous=None):
    if not Path(target).exists():
        raise AuditError(f"{target}: no such file or directory")
    findings, files = scan_tree(target)
    return [], findings, files
