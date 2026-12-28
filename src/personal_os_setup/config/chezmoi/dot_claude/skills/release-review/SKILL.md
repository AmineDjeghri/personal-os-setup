---
name: release-review
description: Use for "what do my updates bring?" or the weekly update briefing. Reads release notes of followed apps (Noctalia, Hyprland, zed…) against our dotfiles and suggests config changes.
metadata:
  hermes:
    origin: repo:personal-os-setup
---

# Release review

Reads what the apps we follow shipped and turns it into config suggestions for this repo: what breaks or renames
something our config uses, what is worth adopting, and questions where only the user can decide. Counterpart of
`pre-install-audit`: that one asks "is this version safe?", this one "what does it change for our config?".
On a machine the range is **installed version → latest**; on Hermes, watchtower remembers what was already
handled.

```bash
S=~/.claude/skills/release-review/scripts/release_review.py   # needs PyYAML: python3 $S, or uv run --script $S
```

## What is followed

`src/personal_os_setup/config/release-watch.yaml` in the personal-os-setup checkout (found from the working
directory, `$RELEASE_WATCH` or `--watchlist`; it can be a raw URL):
- **star_lists**: the main list. Starring a repo into "Follow for releases" follows it. The last good copy is
  cached in the state folder and used, with a `WARNING`, when GitHub's list API fails.
- **packages**, keyed by `owner/repo`: only what cannot be worked out (`config`, `reference`, `package`,
  `prereleases`, `tags`) and the app's **`prompt`**: what we want and do not want from it.
  `config` may be an absolute or `~/` path (a file only one box has, e.g. Hermes' config): read as is, skipped when missing.
- **defaults.prompt** for every app; **not_on_github**: apps read by hand from their `notes` page.

Worked out automatically: repo → installed package (pacman/brew URL, then the repo name, `-bin`, `-git`; an app
with no package but a deployed config, e.g. a chezmoi external, counts as present), and the config = every file of
`dot_config/<app>/` in the chezmoi source.

## Commands

| Command | Gives |
|---|---|
| `status` | installed followed apps with releases newer than the installed version (`--recent 14`: also apps upgraded in the last 14 days, from the pacman log) |
| `notes <app>` | release notes to read, oldest first (installed → latest, or `--from V` / `--first TAG` / `--to V`) + diffs of the `reference` files |
| `context <app>` | the default and app prompts + every config file with its real `~/...` path (20 KB per file, 80 KB per app) |
| `inventory` | each followed app → package and version installed here |
| `discover` | config folders in the repo whose app is not followed: star its repo, or add it to the YAML |

`--all` reviews every followed app (installed or not); `--no-installed` (Hermes) skips package managers and implies
`--all`; `--days N` with `--all` = releases of the last N days. `--json` on status/inventory. Exit 3 = did not run.

## Procedure: "what do my updates bring?" (a machine)

1. Run `pre-install-audit` `updates` (safety) and `python3 $S status --recent 14` (features). Done when both
   printed. `ERROR` rows: that upstream did not answer, say so; `read <url>` rows: open the page by hand.
2. For each app with releases: `notes <app>` then `context <app>`. Read the notes against every config file shown.
3. Report one table (app, audit verdict, releases), then per app:
   - **Breaking for us**: a key, command or option our config uses was renamed, removed or changed. Quote our
     line and give the exact fix, and whether it must land before or with the upgrade.
   - **Suggested**: a new option or fix that fits what the config already does and the app's `prompt`. Exact change.
   - **Questions**: where the prompt does not decide (taste). One short question each, with the option it unlocks.
   - **Skipped**: one line.
4. Edit only after the user picks, in the chezmoi source of this repo (rule from `chezmoi-scripts`), never the live
   `~/.config`; never run `chezmoi apply` or an upgrade. Add each answer to that app's `prompt` in
   `release-watch.yaml` (one sentence), so the next review does not ask again. The user commits.

## Procedure: weekly update briefing (Hermes)

Use the box's personal-os-setup checkout as the watchlist (`git pull --ff-only` on main, then
`--watchlist <checkout>/src/personal_os_setup/config/release-watch.yaml`): a raw URL cannot list the config folders,
so `context` would show no config. The Monday watchtower run writes new items to its ledger: `release_watch` items (`owner/repo@tag`, one per
release, from `status --no-installed --days 31 --json`) and `package_updates` items (a new catalog version, from
`pre-install-audit` `latest`). `watchtower.py --ledger-items <marker file>` lists those after the marker. Empty
`items`: send nothing (warnings alone are not news). Otherwise:
- per app with new releases: `notes <app> --no-installed --first <its oldest new tag> --to <its newest new tag>`
  and `context <app> --no-installed`, then the same four groups as above;
- per package version: a full `pre-install-audit` of it (`audit.py <manager> <package>`, nothing installed to diff
  from); a saved verdict is reused;
- the `warnings` of `--ledger-items` (sources that could not read a row) at the end of the message;
- one Telegram message grouped by app; star-list apps without config get two or three lines on what changed.
Send the review only and create no card during the run. When the user accepts a change, add a card to their project
board, after confirming with them which board and section to use.
Write the marker (`until` of `--ledger-items`) as the very last step: a run that fails before it reads the same
items next week.

## Pitfalls

- Notes describe upstream; a distro package can lag or patch it. Releases newer than what the package manager
  offers are a preview: say so instead of suggesting them as available.
- A `reference` diff shows documented defaults, not our values: a changed default matters only when we do not
  set that key ourselves.
- Order is publish time, not version number (a repo that changed tag scheme stays right). Monorepos and per-distro
  tags need `tags:` (AIOStreams `^v`, linux-surface `^arch-`).
- Only GitHub releases are fetched; GitLab and self-hosted apps go under `not_on_github`.
- Prompts are public (this repo is): taste only, nothing private.
- Check that an external config file holds no real secrets before listing it: `context` prints it into the prompt and the Telegram briefing.
- Unauthenticated GitHub is 60 requests/hour, one per followed repo per run: use `gh auth login` or `GH_TOKEN`.

## Verification

`python3 $S inventory` maps at least one installed app; `python3 $S context hyprland --no-installed` lists
`~/.config/hypr/hyprland.lua`; `python3 $S status --watchlist /nonexistent` exits 3.
Tests: `tests/skills/test_release_review.py`.
