# Course design: how to make it teach

The structure below is what made the reference course (17 modules, ~360 KB of content, derived from a real
codebase) work. Reuse the structure, not the topic.

## Path shape
| Track | Purpose | Typical modules |
|---|---|---|
| 1 Foundations | vocabulary, the "why", the map of the territory | what/why, repo or system map, protocol/basics |
| 2 Primer | the 4-8 general ideas everything later rests on, each with a lab | concurrency, caching, auth... whatever the topic needs |
| 3 Subject A (old / simple) | how it works today, then where it hurts | flow, state, problems |
| 4 Subject B (new / advanced) | the improved design, one mechanism per module | overview, each component |
| 5 Compare / apply | side-by-side, migration, operations | compare, migrate, ops/troubleshoot |
| 6 Capstone | scenario questions only, no recall | symptom → mechanism → action |

For a single-subject topic drop tracks 3-4 into "mechanism" modules. Fast track: list 5-7 modules that carry
the argument and put it in `SITE.config.fastTrack`.

## Module anatomy (all required by `course.py check`)
1. `summary` - one sentence promise. `objectives` - 3-5 verbs the learner can *do* afterwards ("Explain…", "Trace…", "Choose…").
2. Sections in this order of preference: **why/problem** → **the idea** (cards or table) → **a worked trace**
   (sequence diagram or numbered `.steps`) → **a lab** where the idea is dynamic → **pitfalls** (`callout red`).
3. A `callout` per misconception that surprised you while reading the source.
4. `quiz`: 6-10 questions. Mix: 1-2 recall, most "what happens if…", at least one multi-select, one "why not the obvious
   alternative". Four options, plausible distractors, `why` states the rule, `ref` the source. `balance()` in the
   engine evens out the position of correct answers; do not try to.
5. `flash`: 3-6 `[front, back]` pairs. `SITE.term(term, def, moduleId)`: every new word, once.

## Writing rules
- One new idea per section; define a term where first used, then add it to the glossary.
- Prefer a concrete trace with real names over an abstraction. Put the abstraction after.
- Tables for "A vs B" and symptom→cause→action; cards for 4-6 parallel concepts; prose only for reasoning.
- State what is unverified or version-dependent instead of smoothing it over.
- Capstone and exam questions must be scenarios the source can settle, never trivia.

## Labs: when and how
A lab earns its place when the idea is about **ordering, failure or state transitions** and reading it is not
enough. Mirror the real algorithm in a few dozen lines so the learner cannot reach states the real system cannot.
- `SITE.stepper`: fixed scenario, Prev/Next over states. Use for lifecycles and pipelines.
- `SITE.interleave`: actors as generators; the learner picks who steps next. Provide a **naive** scenario that
  visibly breaks and a **safe** one that cannot; add `check` pills ("exactly once"). This pair is the most effective
  teaching device in the reference course.
- `SITE.animate`: continuous motion over time (particles, waves, orbits, reactions, signals, growth). Use it where
  the idea is about **how something changes with time or with a parameter**, and give the learner one or two
  sliders to change that parameter. Pure-function frames only (see engine API); keep it to what the real model says,
  and label simplifications ("not to scale", "schematic") in the caption. Pair it with a question that asks the
  learner to predict the result of a slider move.
- Always add a "Things to try" callout with a concrete click sequence that triggers the interesting case.

## Mapping source → course (learn mode)
Read docs first, then code; per module note the 3-6 files that prove each claim; write lessons from the
behaviour, quizzes from the edge cases (error paths, retries, limits, "known limitations" sections are gold).

## Worked example
`course.py new <dir> --title "…" --example` scaffolds a finished 3-module course (discovery and objects, long-running
work, capstone) that passes `check` with no warnings. Copy its patterns: a lab pair (naive vs safe) in module 1, a
stepper plus a `SITE.flow` and a wide table in module 2, symptom table and scenario-only questions in the capstone.
