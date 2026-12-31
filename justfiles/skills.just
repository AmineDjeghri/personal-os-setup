# Agent skills
# Canonical repo-scoped skills live in .claude/skills; .agents/skills holds git symlinks so
# non-Claude agents (Hermes, Codex, OpenCode, skills CLI) see the same files.
# Global skills are installed by APM from the chezmoi source (FORCE=1 overwrites live edits).

CLAUDE_SKILLS := ".claude/skills"
AGENTS_SKILLS := ".agents/skills"
SKILLS_CLI := "uv run python -m personal_os_setup.tasks.system.skills"

# Create/refresh .agents/skills symlinks -> .claude/skills
[group('skills')]
skills-link:
    #!/usr/bin/env bash
    set -e
    mkdir -p {{ AGENTS_SKILLS }}
    # Prune dangling symlinks left behind by deleted skills
    for l in {{ AGENTS_SKILLS }}/*; do
        [ -L "$l" ] && [ ! -e "$l" ] && rm -f "$l" && printf "{{ YELLOW }}pruned{{ NC }} $l\n"
    done || true
    for d in {{ CLAUDE_SKILLS }}/*/; do
        [ -d "$d" ] || continue
        name=${d%/}; name=${name##*/}
        ln -sfn ../../{{ CLAUDE_SKILLS }}/$name {{ AGENTS_SKILLS }}/$name && printf "{{ GREEN }}linked{{ NC }} $name\n" || exit 1
    done

# Verify every .claude/skills skill has a working .agents/skills symlink
[group('skills')]
skills-check:
    #!/usr/bin/env bash
    rc=0
    for d in {{ CLAUDE_SKILLS }}/*/; do
        [ -d "$d" ] || continue
        name=${d%/}; name=${name##*/}
        if [ -L {{ AGENTS_SKILLS }}/$name ] && [ -f {{ AGENTS_SKILLS }}/$name/SKILL.md ]; then
            printf "{{ GREEN }}OK  {{ NC }} $name\n"
        else
            printf "{{ RED }}MISS{{ NC }} $name  (run: just skills-link)\n"; rc=1
        fi
    done
    for l in {{ AGENTS_SKILLS }}/*; do
        [ -L "$l" ] || continue
        [ -e "$l" ] && continue
        printf "{{ RED }}STALE{{ NC }} $l  (run: just skills-link)\n"; rc=1
    done
    exit $rc

# Repo vs Hermes copies, name clashes and `apm audit` of the installed skills
[group('skills')]
skills-status:
    {{ SKILLS_CLI }} status

# Install all global skills with apm (authored + pinned third-party); live edits are kept
[group('skills')]
skills-repo-to-live:
    {{ SKILLS_CLI }} deploy

# Copy Hermes' edited skills back into the repo: no argument for every edited one, or a skill name
[group('skills')]
[positional-arguments]
skills-live-to-repo which='':
    {{ SKILLS_CLI }} save "$1"
