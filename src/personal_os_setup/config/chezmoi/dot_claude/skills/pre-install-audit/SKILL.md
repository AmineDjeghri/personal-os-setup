---
name: pre-install-audit
description: Use before installing or updating an AUR, brew, winget, npm or PyPI package, a GitHub repo, or a curl|sh / irm|iex script. Static-audits it first.
metadata:
  hermes:
    origin: repo:personal-os-setup
---

# Pre-install audit

Reads third-party install code and metadata **before** it runs and returns `OK` / `REVIEW` / `AVOID` with the exact
lines that triggered it. Fetch-and-read only: it never builds, installs or executes the target. A clean scan lowers
the risk, it does not remove it (code can hide in a binary, an upstream tarball, or a later release).

```bash
S=~/.claude/skills/pre-install-audit/scripts/audit.py
```

## Install: one target

| About to run                                      | Command                                   | Platform      |
|---------------------------------------------------|-------------------------------------------|---------------|
| `paru -S <pkg>`, `yay -S <pkg>`, `makepkg`        | `python3 $S aur <pkg>`                    | Arch          |
| `brew install <formula>`                          | `python3 $S brew <formula>`               | macOS         |
| `brew install --cask <cask>`                      | `python3 $S cask <cask>`                  | macOS         |
| `brew tap user/x && brew install x`               | `python3 $S brew user/x/<formula>`        | macOS         |
| `winget install --id <Id>`                        | `python3 $S winget <Id>`                  | Windows       |
| `npm i -g <pkg>`, `npx <pkg>`                     | `python3 $S npm <pkg>[@version]`          | all           |
| `pip` / `uv` / `pipx install <pkg>`               | `python3 $S pypi <pkg>[==version]`        | all           |
| `curl … \| sh`, `irm … \| iex`, an installer URL  | `python3 $S url <https://…>`              | all           |
| `git clone … && ./install.sh`, `pip install git+` | `python3 $S github <owner/repo>`          | all           |
| A local checkout or downloaded file               | `python3 $S path <dir-or-file>`           | all           |

Options: `--from <version>` diffs against the version you have (aur, npm, winget); `--json` for machine output;
`--force` / `--no-record`: see "Saved verdicts" below.

## Updates: everything pending

| Manager  | Command                                   | Reads (read-only)         | Compares against              |
|----------|-------------------------------------------|---------------------------|-------------------------------|
| AUR      | `python3 $S updates` (default on Arch)    | `paru -Qua` / `yay -Qua`  | your installed version (diff) |
| Homebrew | `python3 $S updates` (default on macOS)   | `brew outdated --json=v2` | nothing: full audit           |
| winget   | `python3 $S updates` (default on Windows) | `winget upgrade`          | your installed version        |
| npm      | `python3 $S updates --manager npm`        | `npm outdated -g --json`  | your installed version        |

- Pasted list instead: append `-` and pipe it in (`paru -Qua | python3 $S updates -`,
  `brew outdated --greedy --json=v2 | python3 $S updates --manager brew -`). `name old -> new` lines work for every manager.
- Output: one table worst first, details for non-OK rows, `OK to update` / `Hold back`, and a suggested upgrade
  command for the OK ones. **Never run that command as part of the audit.**
- PyPI has no updates mode: audit each package with `pypi <pkg>==<new>`.

## Saved verdicts and `latest`

- Every audit of a catalog's newest version (aur, brew, cask, winget, npm; single target or `updates`) appends its
  verdict to `audits.jsonl`: in `paths.shared_records` of `~/.config/personal-os-setup/settings.yaml` (the vault's
  `home-lab/records/`, shared with the Hermes box), else in the local state folder. An identical request is then
  answered from it (`already audited <date> on <host> … --force to audit again`), same exit code.
- Identical = same manager, package, version and **fingerprint** (AUR `LastModified`, cask sha256, formula checksum,
  npm integrity; winget: version only), so a PKGBUILD edited without a version bump is audited again. A full audit
  covers any later request; a `--from X` diff only covers another diff from X. Findings are not stored: `--force`.
- `--no-record` neither reads nor writes verdicts. ERROR (audit did not run) is never saved.
- `python3 $S latest <manager> <package> [--json]`: newest catalog version + fingerprint, read-only (the box's
  watchtower uses it to spot new versions). Official repos (pacman, apt) are refused, exit 3.

## Exit codes

| Code | Meaning                                                              |
|------|----------------------------------------------------------------------|
| 0    | OK                                                                   |
| 1    | REVIEW: open the flagged lines and decide                            |
| 2    | AVOID: do not install                                                |
| 3    | the audit did not run (network, usage, not found): **not a verdict** |

## What it checks

| Source    | Checks                                                                                                    |
|-----------|-----------------------------------------------------------------------------------------------------------|
| All       | Script rules. POSIX: pipe-to-shell, reverse shell, decode-and-exec, persistence, setuid, sudo. macOS: Gatekeeper/SIP off, quarantine strip, LaunchAgents, keychain, osascript admin prompt. PowerShell: `irm\|iex`, `-EncodedCommand`, Defender exclusions, Run keys / scheduled tasks, execution-policy bypass. Plus raw-IP URLs, shorteners, paste hosts, credential paths, obfuscated blobs. Evasion: command run from a variable (`$c …`, `\| $s`, `${!x}`), words spliced from pieces (`"cu""rl"`, `'ev'+'al'`), run-time decoding (`$'\x63…'`, `xxd -r`, `rev`, rot13, `chr()`/`fromCharCode`), addresses built at run time (`printf '%s.%s.%s.%s'`, `https://$h/`). Hard ones are AVOID. |
| AUR       | PKGBUILD and `.install` hooks, maintainer / orphan, votes, age, commit authors. Updates: only findings new since your version (AVOID always shows), `new-author`, `new-hook-file`, split packages grouped by pkgbase, `-git` packages get an upstream compare link (`vcs-upstream`) to skim. |
| brew/cask | Core and casks via the formulae.brew.sh API (Homebrew-reviewed); third-party taps cloned and flagged `third-party-tap`. Flags `sha256 :no_check`, `preflight`/`postflight`/`post_install`, `.pkg` installers (opaque root scripts), tap download hosts off the homepage without `verified:`. `test`/`livecheck` blocks ignored. |
| winget    | Manifests from `microsoft/winget-pkgs` (moderated, malware-scanned by Microsoft): plain-HTTP installer (AVOID), installer host or publisher **changed** since the previous version. The installer binary is not read. |
| npm       | `new-publisher` (not a maintainer of the previous version), install scripts and the files they run, install script added or provenance dropped since the previous version, release < 3 days, few downloads, tarball integrity. |
| PyPI      | sdist-only (build code runs on install, scanned), wheel-root `.pth` files (run at every Python start), in-tree build backend, yanked, release < 3 days, provenance, sha256. |

- npm and PyPI are also looked up on OSV.dev: a version in the OpenSSF malicious-packages feed (`MAL-*`) is AVOID;
  ordinary known vulnerabilities are listed as a note.
- Unknown name on AUR / brew / npm / PyPI → AVOID (typo or squat). winget Ids are case-sensitive here → exit 3.

## Procedure

1. Run the matching command. Done when a verdict line or the updates table is printed. Exit 3 / `ERROR`: report
   that the audit did not run; never treat it as a verdict.
2. **AVOID** → do not install; quote the line to the user. **REVIEW** → open each flagged file/line and judge whether
   it is expected for that project (an `install.js` fetching a platform binary is normal for esbuild-like packages).
   **OK** → still confirm the homepage / publisher is the project's real one.
   Evasion findings (`indirect-command`, `string-splice`, `escape-decode`, `built-address`): reconstruct the value by
   reading the script (trace the variable's assignments, decode the hex/rot13 yourself or with a one-line
   `python3 -c` on the literal) and report the real command or address. **Never run the script or `eval` the line
   to find out.** If the value cannot be resolved statically, treat it as AVOID.
3. Report: verdict, the deciding lines, and what the scan cannot see (binaries, upstream tarballs, `.pkg`).
4. Hand back the install / upgrade command only after the user agrees. Never run it as part of the audit.

## Pitfalls

- Not covered: official distro repos (pacman / apt), third-party pacman repos or keys (read the key owner and
  `pacman.conf` snippet by hand), and scanning something already installed for malware.
- Not read: compiled code, installer binaries, `.pkg` contents, platform-specific wheels other than the one picked,
  dependencies of the audited package.
- Homebrew: run `brew update` first (yourself, it refreshes the index) or `brew outdated` is stale; self-updating
  casks only appear with `--greedy`.
- Findings repeat per file as `(+N more)`: open the file for the full list.
- GitHub API calls use `GH_TOKEN`, else the `gh auth login` session (5000/h; sent to api.github.com only).
  Without either the limit is 60/h: repo metadata drops out and `winget` can stop (exit 3).
- AUR: keep paru's own PKGBUILD review on (`SkipReview` off); this skill pre-digests, it does not replace it.
- A "not found" warning from the weekly package check means the catalog entry is stale, not the audit: verify the real id
  before editing the list. winget: `gh api repos/microsoft/winget-pkgs/contents/manifests/<first-letter>/<Publisher>` (a
  missing publisher folder = not in winget; Store-only apps belong under `msstore`). Cask: `curl
  https://formulae.brew.sh/api/cask/<token>.json` (`old_tokens` shows a rename). Then re-run `latest <manager> <id>`.
- Pin what you audited (commit, version, sha256) and install exactly that: sources change after review.

## Verification

`python3 $S aur no-such-pkg-xyz` exits 2; `python3 $S path /nonexistent` exits 3; `python3 $S npm left-pad` prints a
verdict; `python3 $S latest aur yay` prints a version and an `aur-modified:` fingerprint. Tests:
`tests/skills/test_pre_install_audit.py`, `tests/skills/test_pre_install_audit_platforms.py`,
`tests/skills/test_pre_install_audit_records.py`.
