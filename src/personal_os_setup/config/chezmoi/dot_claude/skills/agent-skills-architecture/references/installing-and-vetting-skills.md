# Installing and vetting community skills and plugins

Three unrelated channels. Pick by WHO should see the result: an `apm.yml` entry installs a copy for Claude Code,
Codex and Hermes; the Hermes hub installs straight into the own store (Hermes-only, tool-managed); a Claude plugin is
Claude-only. Never treat them as the same pipeline, and use one channel per pack per agent.

## Path 1 — APM (all agents)

Add `<owner>/<repo>/<path-to-skill>#<sha> # main` to `dot_apm/apm.yml`, then `just skills-repo-to-live`. Renovate
proposes SHA bumps. Check the name first: Hermes has no namespacing, so compare against authored, pinned, repo-local,
`<install>/skills/` and `optional-skills/` names.

## Path 2 — Claude Code plugin (Claude-only)

Claude reads `.claude.json`, credentials and plugins from `$HOME` — always run it with the persistent home as
HOME and by absolute path (the gateway PATH omits `~/.local/bin`):

```bash
export P=/addon_configs/<repo>_<slug>          # the addon's persistent home (== /opt/data)
HOME=$P $P/.local/bin/claude plugin marketplace add <owner>/<repo>
HOME=$P $P/.local/bin/claude plugin marketplace list   # registered name may differ from the repo name
HOME=$P $P/.local/bin/claude plugin install <name>@<marketplace> -y
HOME=$P $P/.local/bin/claude plugin list
```

- Installs land in `~/.claude/plugins/` and do NOT touch `~/.claude/skills`. Plugins to keep are declared in
  `dot_claude/settings.json`.
- **Never point Hermes at a Claude plugin's cached subtree**
  (`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/skills`) — the version segment changes on every
  plugin update and old versions are swept.
- Invoke claude WITHOUT `--bare` when plugins must load — bare mode skips plugins and skills.
- Never commit plugin-install state (marketplace registrations, `~/.claude/plugins/`, `known_marketplaces.json`) —
  machine-local, re-registered per machine.

### A vendor bundle that ships BOTH skills and MCP servers

Some vendors publish one bundle for several agents (e.g. `cloudflare/skills` is simultaneously a Claude plugin
marketplace and a plain `skills/<name>/SKILL.md` tree). Give each agent its NATIVE mechanism — two sources of
the same skill name confuse the model:

- **Claude Code** → the plugin (`plugin marketplace add` + `plugin install`). The vendor's plugin manifest can
  carry its MCP server too (`.claude-plugin/plugin.json` → `mcpServers`), so nothing else is needed that side.
- **Hermes** → the hub or the vendor's Hermes plugin. An `apm.yml` entry installs to every target, Claude included, so
  use it only when Claude does not have the plugin.
- **Hermes MCP servers** → `hermes mcp add <name> --url <url> --auth oauth`, the `trust: untrusted` write gate,
  and scoped tokens over account-wide OAuth.

## Path 3 — Hermes hub discovery (own-store install, Hermes-only)

### Where the community lives

- Hub state sits in `$HERMES_HOME/skills/.hub/` (`taps.json`, `index-cache/`, `lock.json`, `quarantine/`,
  `audit.log`). `{"taps": []}` means no custom tap is registered — the built-in sources still work, so an empty
  tap list is not "no community available".
- Installs land in the own store: Hermes-only, hub-owned, and a name that collides with an APM-installed skill
  gives two copies of one name. Pin it in `apm.yml` instead when all agents should see it.

### Querying the registry when the CLI is absent

Where no CLI is available, the registry gets queried over HTTP. skills.sh has no public API yet (a
browsable `/api/skills` endpoint is an open feature request, vercel-labs/skills#426) and its pages are a
client-side app, so fetching a search URL returns an empty shell. What works:

- `web_search` with `site:skills.sh <domain terms>` — result snippets carry the skill's own SKILL.md text, which is
  usually enough to judge it without opening the page.
- `web_extract https://www.skills.sh/<owner>/<repo>` — lists every skill in that repo with install counts.
- `web_extract` a single skill page for the full body plus its audit panel.

Run several domain searches in one batch (HA, containers, networking, media, the user's actual stack) rather than
paging a leaderboard.

## Vetting a candidate (applies to either path)

- Per skill page: installs, repo stars, first-seen date, and three independent security audits (Gen Agent Trust
  Hub / Socket / Snyk). `Pass` everywhere is the bar; a `Warn` on a skill that ships scripts is a real signal; any
  `Fail` means skip it.
- The all-time leaderboard is dominated by a few mega-suites (frontend design, vendor SDK packs, cloud vendors) and
  is not a shopping list for a homelab/infra library.
- Overlap first: bundled equivalent, an authored/`apm.yml` name, or a Claude plugin pack already covering it — drop
  those before ranking anything.

### Exclusion patterns

- **Machine-specific suites**: the body is "run `~/<repo>/skills/<x>/scripts/check.sh`" — it only works on the
  machine that authored it.
- **Maintainer-internal sets**: a repo whose skills are its OWN dev workflow (worktree helpers, issue analysis,
  PR checkers, eval harnesses) with ~1 install each — shipped for its contributors, not for users.
- **Mega-packs with a few gems**: 100+ entries that are mostly cloud/LLM filler; cherry-pick the handful that match
  and never recommend the suite as a whole.
- **Hype-only skills**: a title plus "generates production-ready code" and no procedure.

### Report shape

Ranked short list (5 max), one line each: `owner/repo/skill` — installs, audit verdict, and the concrete gap it
fills in THIS library. Then one "deliberately excluded" line naming the near-misses and why, so the user can see
what was considered and rejected. Give the exact install command, note where it lands, and if you could not run
it, say plainly that nothing was installed and the install path is unverified.

### Pitfalls

- **Pre-flight every identifier with `hermes skills inspect <id>` before it reaches the user.** The browsable
  listing and the install namespace disagree: `official/…` resolves for the optional catalog only, so a name that
  ships in the addon's active tree (seeded, never installed) answers "Could not find … in any source" while
  `browse --source official` lists the catalog around it. One inspect per candidate, and never hand over an
  `official/…` install for a bundled name — point at the re-seed instead.
- **Check the platform's own equivalent before recommending a third-party meta-skill.** An
  observation-logging meta-skill duplicates the Curator + `skill_manage` on the Hermes side, and a single-agent fork
  of a cross-platform framework is worth having only for its vendor-exclusive hooks. State the overlap (and which
  agent the thing actually reaches — plugins are Claude-only, hub installs are Hermes-only, `apm.yml`
  reaches all agents) rather than listing it as new capability.


## Plugin packs

Packs that ship their own per-harness plugins are NOT the APM flow. Install them per harness through
that harness's native channel, one canal per agent — never plugin *and* APM for the same agent.
Worked example, `obra/superpowers` (ships `.claude-plugin/`, `.codex-plugin/`, `.hermes-plugin/`,
`.cursor-plugin/`, … plus a SessionStart hook and a `pre_llm_call` bootstrap):

- Claude Code: `/plugin install superpowers@claude-plugins-official`
- Hermes: `hermes plugins install obra/superpowers` — registers every skill namespaced as
  `superpowers:<name>` (so no collision with shipped names) and injects the first-turn bootstrap
- Codex: its own plugin marketplace, `/plugins`
- An `apm.yml` entry for a pack whose plugin a harness has = the same skills twice, without the hooks. Don't.
