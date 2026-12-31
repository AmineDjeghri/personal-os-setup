# Reconciling repo and live copies (do this BEFORE any cleanup or `FORCE=1`)

`just skills-status` reports each authored skill against its Hermes copy.

- **`NOT DEPLOYED` means "deploy it", never "redundant".** Order: deploy → clean `skills-status` → only then delete any
  duplicate.
- **Deleting a deployed name locally is a no-op** — the next deploy restores it. Remove it by repo PR.
- **`REPO NEWER` / `LIVE NEWER` comes from mtimes.** In a fresh worktree every source file carries the checkout time, so
  decide by content: a live file equal to some `git show <rev>:<path>` (revisions from `git log -- <path>`) is stale;
  one equal to no revision is a live-only edit to port first.
- **A drift is usually mixed: check per FILE.** A blanket live→repo save deletes newer source content; a blanket forced
  deploy reverts newer live content.
- **Attribute and SHOW the delta before acting.** `hermes curator ledger` names the pass that patched a live copy. Render
  it with `agent-skills-architecture/scripts/review-drift.py <source-root> $HERMES_HOME/skills <skill-dir>…` (writes
  `drift-<skill>.diff` for `SKILL.md`, classifies, scrubs added lines; `diff -ru -x __pycache__` for other files). Hand
  the user the diffs and what the added lines say, recommend, and let them decide.
- **Source-only lines mean the live side rewrote something**: read them before discarding either side.
- **An autonomous rewrite is a PROPOSAL** — check its claims against the implementation before publishing them; report
  what you could not verify.
- **Port before `FORCE=1`.** `just skills-live-to-repo <skill>` (positional name), then read `git diff` for deletions and
  grep added lines for hostnames/tokens (public repo). Land it by branch + PR.
- **Unmerged branch: deploy from a clean detached worktree** (`git worktree add --detach <scratch> origin/<branch>`),
  never one another session is editing. Redeploy from `main` after the merge.
- A fresh worktree has no docs environment, so the `properdocs` commit hook fails with "No such file": run
  `uv sync --frozen --group docs --no-install-project` in it. Never route around the hook.
- Re-run `skills-status` after the deploy — a clean report is the proof, not the deploy's own output.
