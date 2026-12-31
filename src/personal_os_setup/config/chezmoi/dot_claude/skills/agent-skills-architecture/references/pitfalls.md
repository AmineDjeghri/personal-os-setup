# Pitfalls

- Approval gates: `AGENTS.md`/`CLAUDE.md` and `config.yaml` writes come back BLOCKED on timeout → STOP, report, and
  let the user say "prompt me again" to re-fire the exact patch; never retry it and never route the same edit
  through terminal or another file. Name any blocked call instead of quietly substituting.
- Commit/push approvals and commit identity: `coding-workflow` § 2 and § 5.
- Keep shell calls single-purpose — no `$(…)`, `for`, `;`/`&&` chains or `python3 -c …` bundles: one gated link takes the
  whole sequence down, so split a verification bundle into separate calls UP FRONT. Run multi-source research as direct
  `web_extract`/`terminal` calls, not a batch through `execute_code`.
- Destructive cleanup (`rm -rf`, `git clean -f`, a `tar` into a protected path) raises its OWN approval prompt, and a
  timed-out prompt is not consent either → stop, report, re-fire only when the user says so. Keep the backup and the
  delete in ONE command with the backup first, so a timeout leaves nothing half-applied, and state the exact
  file/dir list before each step — deletions are approved per step, not per plan.
- **Two copies in roots one agent reads break loading** (`Ambiguous skill name '<n>': 2 skills match across your local
  skills dir and external_dirs`) and the listing hides it — verify with `find -L <roots that agent reads> -path
  "*<name>/SKILL.md"` (exactly one hit; plain `find` misses a skill reached through a `.agents/skills` symlink, so an
  empty result is not "the skill vanished").
- **Copied scripts and templates must pass the target repo's hooks before the commit** — a verbatim copy routinely
  fails lint/format/YAML hooks (`references/repo-hook-gate.md`), and the staged copy is a SNAPSHOT, and live moves while you port: an edit after staging is not in the port,
  so re-copy if the live file moved on and re-run `just skills-status` immediately before committing.
- **Check BOTH path bases before calling a supporting-file reference broken.** `references/…`/`scripts/…` written
  with a slash are skill-relative; a bare `scripts/<name>.py` in prose is usually the REPO root's own directory —
  test `<skill-dir>/<rel>` and `<repo-root>/<rel>` before calling one broken.
- Deploy global skills with `just skills-repo-to-live`; install plugin packs with `claude plugin`.
- Do not adopt a second skill manager with its own library or sync beside APM and the repo.
- **A lesson for a deployed skill is SOURCE work.** A live-only edit blocks the next install once the repo changes that
  file too, and `FORCE=1` overwrites it. Write it in the source tree, name any live drift with its file, and if every
  relevant skill is protected, report "Nothing to save" PLUS the exact edits the repo still needs — never a new
  overlapping curator skill.
- **A file only the live copy has is not automatically content to port back.** Check whether the source-side removal
  was deliberate (install snapshot, context dump) before saving live to repo.
