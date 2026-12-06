# Reconciling the two trees (do this BEFORE any cleanup)

`just skills-status` is the authoritative duplicate list (live own-store copies that duplicate a git-managed name);
`just skills-status` reports per skill `OK` / `DIFFERS` / `MISSING`; `skills-personal-repo-to-live` runs the same scan as its gate (only `DIFFERS` aborts).

- **`MISSING` means "the deploy has not landed", never "redundant".** The own-store copy of a shared name can be the
  only copy the index has — the CLI dedupes by name, so deleting it first makes the skill vanish from the index.
  Order: deploy → confirm `skills-status` prints no `MISSING`/`DIFFERS` → only then delete the own-store duplicate.
- **Deleting a deployed name locally is a no-op** — the next `just skills-personal-repo-to-live` restores it. Tracks 1/2 are
  deleted by repo PR; say that instead of deleting.
- `just skills-personal-repo-to-live` ABORTS on any `DIFFERS` (by design: it never silently reverts an in-place edit).
  `FORCE=1 just skills-personal-repo-to-live` is the escape hatch and is safe ONLY once the newer live content has been ported
  into the source tree — otherwise it overwrites that content for good.
- **`DIFFERS` never says which side is newer — check per FILE** with `stat -c '%s %y'` on both copies (the drifted set
  is usually mixed). Live strictly newer → port live→source (sanitized). Source strictly newer → port nothing, the
  deploy is the fix. A blanket "reconcile live→git" DELETES the newer source content; a blanket deploy reverts the
  newer live content.
- **In a fresh worktree every source file carries the checkout time**, so the report says "repo is NEWER" for all of them and the mtime test above is useless. Decide by content instead: for each `DIFFERS` file, compare the live bytes against `git show <rev>:<path>` for each revision from `git log -- <path>`. A live file equal to some older revision is stale (the deploy is the fix); one equal to no revision is a live-only edit that must be ported first.
- **When the gate ABORTS, attribute the drift and SHOW the delta before acting on it.** `hermes curator ledger` names
  the pass that patched the live copy and when — a curator/background-review patch minutes after your own deploy is
  the signature, and it means that live content is knowledge, not noise. Then render the delta per drifted skill with
  `agent-skills-architecture/scripts/review-drift.py <source-root> <live-root> <skill-dir>…` (writes `drift-<skill>.diff`, classifies the change,
  scrubs the added lines), hand the user the diff files plus what the added lines actually SAY, state which side is
  strictly newer, and recommend — do not force-deploy or port on their behalf. This user reads the delta before
  agreeing to keep it, and a forced deploy discards the passed lesson for good.
- **Classify additions vs a rewrite before copying either way.** Live-only lines with zero source-only lines = pure
  addition, so live→source is lossless. Source-only lines present = the live side rewrote something: read those lines
  before discarding either side — they are often a rule the live version CORRECTED, and restoring a superseded claim
  from the source is worse than the drift you set out to fix.
- **An autonomous rewrite is a PROPOSAL, not a fact — verify its claims against the implementation before publishing
  them into git.** Such a pass writes plausible, well-phrased assertions; run the decisive check (read the guard or
  function it names, or drive the code in a scratch script) and port only what holds, restating it with the scope the
  code actually has. A claim can be directionally right and still wrong in scope — a refusal list that omits
  `external_dirs` and an actor gate both send the next session to the wrong place. Report anything you could not
  verify as unverified instead of merging it on tone.
- **A `DIFFERS` whose only detail is `Only in <live path>: __pycache__` is benign** (a skill script was run from the live tree and left bytecode; the report then even says "live is NEWER"). Ignore it; it never means unported content. Read the per-file lines before reacting.
- **Deploying a branch before it is merged: use a clean detached worktree, never an existing one.** `git worktree add --detach <scratch>/pos-deploy origin/<branch>` then run `just skills-personal-repo-to-live` from there (the just recipe copies from its own checkout). A branch can be checked out in one worktree only, and another session's worktree for it may hold uncommitted edits that a deploy would ship. Remove the worktree afterwards; after the merge, redeploy from `main` so the live copy matches git.
- Port a live-only paragraph into the worktree source BEFORE `FORCE=1`, keep the diff as a patch file, and land it in the repo by its own branch + PR — otherwise the next deploy removes it. `just skills-personal-live-to-repo <skill>` does the copy (the name is a positional argument; a make-style `NAME=<skill>` is read as the literal name); read `git diff` for deletions and grep the added lines for hostnames/tokens first (the repo is public). After the port, `FORCE=1` is justified only for `DIFFERS` you have each explained (own pending edit, `__pycache__`).
- A fresh worktree has no docs environment, so the `properdocs` commit hook fails with "No such file": run `uv sync --frozen --group docs --no-install-project` in it. Never route around the hook with a disabled hooks path; if one commit slipped through that way, run `pre-commit run --from-ref origin/main --to-ref HEAD` over the range and say so in the PR body.
- Re-run `skills-status` after the deploy — a clean report is the proof, not the deploy's own output.
