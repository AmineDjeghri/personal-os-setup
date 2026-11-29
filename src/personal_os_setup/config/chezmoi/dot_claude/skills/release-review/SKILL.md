---
name: release-review
description: Use to find what new releases of installed apps (Noctalia, Hyprland, zed, mpv…) add that our dotfiles config could adopt, or to run the weekly release digest.
metadata:
  hermes:
    origin: repo:personal-os-setup
---

# Release review

Reads upstream release notes **since the config in this repo last caught up** and turns them into config
suggestions: new options worth adopting, and renamed or deprecated keys the config still uses. Counterpart of
`pre-install-audit`: that one asks "is this update safe to install?", this one asks "what did the update give me?".
Read-only, except `mark` (edits the watchlist) and `ack` (writes the scheduled job's state file).

```bash
S=~/.claude/skills/release-review/scripts/release_review.py   # needs PyYAML: python3 $S, or uv run --script $S
```

## What is watched

`src/personal_os_setup/config/release-watch.yaml` in the personal-os-setup checkout: one entry per upstream with its
GitHub `repo`, installed `package` name(s), the `config` paths under the chezmoi source it feeds, an optional
`reference` file (upstream's documented config, diffed between versions), and `reviewed` (last release the config
was checked against). `star_lists` are full GitHub list URLs: every repo on them is followed as a digest only,
unless an entry with the same repo adds its config. The file's header documents every key.

The watchlist is found from `--watchlist`, else `$RELEASE_WATCH`, else by walking up from the working directory to the
checkout. It can be a raw URL (read-only: `mark` and `discover` need a local checkout).

## Commands

| Command                       | Use                                                                                              |
|-------------------------------|--------------------------------------------------------------------------------------------------|
| `status`                      | table: reviewed / installed (pacman, apt, brew, cask, winget, npm) / latest / releases to review |
| `notes <name>`                | releases to read, oldest first: config file paths, `reference` diff, each release's notes        |
| `mark <name> [TAG]`           | set `reviewed` (default: newest release ≤ installed, else latest); keeps comments in the file   |
| `discover`                    | config folders in the repo no entry watches, with the installed package if any                   |
| `status --state F --save L`   | scheduled job: only what is not told yet (silent when nothing); `L` = JSON ledger of those tags  |
| `ack --state F --from L`      | record exactly the ledger as told (never a recount: a release published since stays pending)     |

Options: `--no-installed` (a host without the packages, e.g. the Hermes box), `--no-stars`, `--to TAG` (notes),
`--state F` (notes: start after what was told), `--max-chars N` (notes, default 40000), `--json` (status).
Exit 0 = ran (output or silence), 3 = could not run.

## Procedure: review on a machine (laptop, any OS)

1. `python3 $S status` inside the checkout. Done when the table prints. `ERROR` rows: that upstream did not answer;
   say so, never read it as "up to date". `read <url>` rows have no GitHub releases: open the page by hand.
2. For each row to review: `python3 $S notes <name>`. Range is `reviewed` → installed version (releases not
   installed yet are not suggested). No `reviewed` yet: only the newest release is shown.
3. Open every config file listed and compare with the notes and the reference diff. Report in three groups:
   - **Breaking for us**: a key or command our config uses was renamed, removed or changed meaning. Quote our line.
   - **Worth adopting**: a new option or feature that fits what the config already does. Give the exact change.
   - **Skipped**: everything else, in one line. Do not list every fix.
4. Changes go in the chezmoi source in this repo (the `chezmoi-scripts` rule), never in the live `~/.config`. Make
   them only after the user picks which ones; never run `chezmoi apply` or a package upgrade yourself.
5. When the user is done with a package: `python3 $S mark <name>` so the next review starts there. The user
   commits the config change and the new `reviewed` together.

## Procedure: scheduled digest (Hermes cron on the box)

A collector runs `status --no-installed --state <state.json> --save <pending.json>` and keeps the table as
`pending.txt`; empty means nothing new, stop there. Otherwise, for each row with releases:
`notes <name> --no-installed --state <state.json>` (starts after what was already told, so a package nobody has
`mark`ed yet is not resent every week), read the config files (local or raw URLs next to the watchlist), and
send one digest:
- per package: the releases, then **Breaking for us** / **Worth adopting** as above, each with the config line;
- star-list rows (no config): two or three lines on what changed, nothing to adopt;
- `ERROR` / `WARNING` lines as-is at the end, so a broken source is seen.

Then add one `@claude` card per package with something to adopt to the vault board, and run
`ack --state <state.json> --from <pending.json>` last, once the digest is written. Never edit personal-os-setup or run `mark` from
the box: adopting a change is laptop work, and `reviewed` moves with the config commit.

## Pitfalls

- Release notes describe the upstream default build: a distro package can lag or patch it. Suggest only what the
  installed version has (the `(N not installed yet)` releases are information).
- `reference` diffs show documented defaults, not our values: a changed default only matters when our config does
  not set that key.
- Release order is publish time, not version number: a repo that changed tag scheme (hermes-agent `v2026.9.24` →
  `v0.23.5`) stays in order. Monorepos tagging several products need `tags:` (a regex) on the entry.
- Only GitHub releases are fetched. GitLab and self-hosted projects get `notes:` and are read by hand.
- Star lists need a GitHub token even when public (GraphQL). Without one, or when GitHub answers 5xx, the list is
  skipped with a `WARNING` and the watchlist entries still run.
- Unauthenticated REST is 60 requests/hour: one per watched repo per run. Log in with `gh` or set `GH_TOKEN`.

## Verification

`python3 $S status --no-stars` prints a table with an installed version for at least one pacman/brew package;
`python3 $S notes noctalia` shows an `example.toml` diff; `python3 $S status --watchlist /nonexistent` exits 3.
Tests: `tests/skills/test_release_review.py`.
