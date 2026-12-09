---
name: interactive-course
description: Use to learn or teach a topic by building an offline interactive course site - lessons, diagrams, labs, quizzes with answer key, flashcards, glossary, final exam. Trigger on "teach me X", "make a course/training/onboarding on X", "explain X deeply with quizzes", or "turn this repo/doc into a learning path".
metadata:
  hermes:
    origin: repo:personal-os-setup
    tags: [course, teaching, learning, quiz, labs, diagrams, onboarding, html]
    related_skills: [html-output]
---

# Interactive course: learn or teach anything as an offline site

Output: one folder, opens from `file://`, no build, no network, no dependencies. A sidebar learning path,
lessons with objectives, diagrams, **labs** (small simulators), per-module quizzes with instant feedback,
an answer key, flashcards, glossary, search, progress (localStorage), a random final exam, dark mode, print CSS.
Content is plain JS files, one per module, so adding a module = adding a file.

## When to use
- Learn: the user wants to understand a codebase, protocol, system or concept deeply and be able to check it.
- Teach: the user must onboard others on something; the course is the artifact.
- Not for: a single diagram (`html-output` diagram mode), a talk to present (`html-output` deck mode), a big
  table (`html-output` report mode).

## Workflow
1. **Scope (ask only what is missing):** topic, audience and assumed background, source material (repo,
   docs, URLs; otherwise write from knowledge and say so), target length, and **the language** (one only:
   write the whole course in it; more languages come later, step 10). Default: 6-12 modules, 8-14 min each.
2. **Study the source first**, read-only, and keep a list of file/section references: every quiz question gets a `ref`.
   Never invent behaviour; if the source does not say it, mark it "not verified" in the lesson.
3. **Plan the path** as tracks (foundations → mechanism → the hard part → compare/apply → capstone). Show the
   user the module list with one line each and get a go before writing 100+ KB of content. See
   [course design](references/course-design.md).
4. **Scaffold:** `python3 scripts/course.py new <dir> --title "…" --lang <code>` (destination must not exist; add `--example` to
   start from the finished 3-module worked example, handy to copy patterns from). Edit the `SITE.config` block in
   `index.html`, replace the sample modules, list each module in `index.html`.
5. **Write modules** following [course design](references/course-design.md); engine, helpers and the
   module shape: [engine API](references/engine-api.md). Labs: only where the idea is a *process that
   interleaves or fails* (races, retries, state machines, lifecycles); use `SITE.stepper` / `SITE.interleave`
   from `assets/labs.js` or write a bespoke one mirroring the real algorithm. Topics about motion or change over time
   (chemistry, physics, biology, signals, finance curves): `SITE.animate` with a canvas or SVG frame function and sliders.
6. **Diagrams:** see below.
7. **Verify:**
   - `python3 scripts/course.py check <dir>` loads the real content through Node. FAIL = structural (syntax, answer
     index, missing `why`, unlisted module, bad glossary link). WARN = teaching quality (no `ref`, not 6-10
     questions, no multi-select, no lab/diagram, no glossary term, no flashcards). Fix warnings; `--strict` fails on them.
   - `python3 scripts/course.py shots <dir>` saves a full-page PNG of every module and view (browser found like
     `html-output`). On macOS, prefer Helium, then Brave; Edge requires an explicit `--browser` or
     `CHROME_BIN` choice. The home-page probe and screenshot must succeed before the remaining views
     run. A failed launch, timeout or missing screenshot stops the batch with a nonzero exit; do not
     rerun it in a loop or switch browsers automatically. This prevents repeated startup dialogs.
     Animations are frozen at `--still 0.5` of their loop, so look at 0.1/0.9 too for motion. LOOK at each one, and click through each lab once (`course.py serve <dir>`). Say plainly if
     nothing could be rendered.
8. **Optional slides:** `python3 scripts/course.py deck <dir> <module-id> <deck-dir>` builds an `html-output` deck from a
   module (objectives, cards, tables, message flows, quiz recap, key terms; answers in the notes). Review every
   slide: it is a first draft, split what the player flags as crowded.
9. Hand over the path to `index.html` and how to run it. Do not publish, commit or deploy unless asked.
10. **More languages, only when asked:** `python3 scripts/course.py translate <dir> --to fr` writes one sibling file per
    content file (`content/m01-x.fr.js`, plus `content/_site.fr.js` for the course title, intro and track names) and lists
    each in `index.html`. Every string starts as `null`, with `_source` beside it. Fill the `null`s, keeping tags,
    entities, code and `ref` paths; options keep their order (answers are positions). Re-run it after editing the
    source: finished translations stay, new keys appear, changed source text is reported. A flag picker appears in the
    top bar once a second language exists. Interactive labs and the diagrams drawn by `after()` stay in the source
    language: say so. `check` warns on missing, untranslated and stale strings.
    `course.py deck <dir> <module> <deck-dir> --lang fr` builds the slides in that language (labels and translated text).

## Diagrams: use `html-output`
Pick by what the diagram is, and read that skill's page first (`html-output/references/diagram.md`, `design-rules.md`):

| Need | Use |
|---|---|
| Message exchange between actors over time | built-in `SITE.seq(actors, steps)` (inline SVG, themed, no logos needed) |
| Simple pipeline / boxes and arrows (≤ ~8 boxes) | built-in `SITE.flow(nodes, {per, arrows})` |
| Architecture / topology / pipeline / deployment with product logos | `html-output` **diagram** mode → PNG in `assets/diagrams/`, embed with `<figure class="fig"><img src="assets/diagrams/x.png" alt="…"><figcaption>…</figcaption></figure>`; keep the HTML source next to the PNG |
| Layered boxes, before/after, comparisons | CSS classes in `style.css` (`.layers .layer .box`, `.cols2 .card.before/.after`, `.steps`) |
| Slides for presenting the course live | `html-output` **deck** mode (separate artifact, reuse the same content) |
| Motion over time or with a parameter (reactions, waves, orbits, growth) | `SITE.animate(root, {draw or svg, controls})`: play/pause/scrub/speed built in, see engine API |
| Something custom (timeline, state machine) | hand-written inline `<svg class="diagram">` using theme variables (`var(--blue)` …) so dark mode works |

Never draw a product logo; fetch via `html-output`'s `diagram.py icons` or use a neutral line icon.

## Rules
- Neutral and reusable: no employer, client or product names unless the user's topic is that product.
- Every quiz answer is justified (`why`) and traceable (`ref`); wrong options must be plausible misconceptions.
- Strip secrets, hostnames, personal names from content and from `ref` paths.
- Content strings are HTML inside JS template literals: escape backticks and `${`; use `’` for apostrophes in quotes.
- Do not edit the engine for one course; configure via `SITE.config` or add helpers in a course-local JS file.
