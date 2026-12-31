#!/bin/bash
# All global skills: copies the manifest and authored package to ~/.apm, then `apm install -g`.
# Run by chezmoi apply and the Skills tab/just (STRICT=1: fail without apm; FORCE=1: overwrite live edits).
set -eu
PATH=$PATH:$HOME/.local/bin
if ! command -v apm >/dev/null 2>&1; then
    echo 'skills: SKIPPED, apm not found (uv tool install apm-cli==1.0.2)' >&2
    [ "${STRICT:-0}" != 1 ]
    exit
fi
# chezmoi runs a temp copy of this script; its source dir may be the repo root.
for src in "${CHEZMOI_SOURCE_DIR:-}" "${CHEZMOI_SOURCE_DIR:-}/src/personal_os_setup/config/chezmoi" "${0%/*}/.."; do
    [ -f "$src/dot_apm/apm.yml" ] && break
done
export APM_HOME="$HOME/.apm" # apm.yml names the package as ~/.apm/personal-skills
pkg=$APM_HOME/personal-skills
rm -rf "$pkg"
mkdir -p "$pkg/.apm"
cp -R "$src/dot_claude/skills" "$pkg/.apm/skills"
find "$pkg" \( -name __pycache__ -o -name .DS_Store \) -prune -exec rm -rf {} +
printf 'name: personal-skills\nversion: 1.0.0\n' >"$pkg/apm.yml"
cp "$src/dot_apm/apm.yml" "$APM_HOME/"
force=
[ "${FORCE:-}" != 1 ] || force=--force
# --no-frozen: authored content differs from the local lock after an edit; third-party pins are SHAs in apm.yml.
if ! apm install -g --no-frozen $force; then
    echo 'skills: install FAILED (see above)' >&2
    [ "${STRICT:-0}" != 1 ] # a chezmoi apply carries on; just and the TUI report it
fi
