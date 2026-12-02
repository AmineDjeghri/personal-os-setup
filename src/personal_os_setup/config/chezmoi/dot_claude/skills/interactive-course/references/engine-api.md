# Engine API (`assets/engine.js`, `assets/labs.js`)

Load order in `index.html`: `engine.js`, a `<script>` setting `SITE.config`, `labs.js`, then `content/*.js` in path order.
Routes: `#/` home, `#/m/<id>` lesson, `#/p/<id>` tool page, `#/exam`, `#/answers`, `#/cards`, `#/glossary`, `#/search/<q>`.

## SITE.config
`title`, `short` (logo letter), `storageKey` (unique per course!), `examSize`, `eyebrow`, `heroTitle` (HTML),
`intro` (HTML), `background` (assumed knowledge), `fastTrack` (HTML), `mastered` (sentence completing "Excellent - …").

## SITE.add(module)
```js
SITE.add({
  id: 'x', track: '2 · Primer', title: '…', short: 'sidebar label', minutes: 10, summary: '…',
  objectives: ['…'],
  sections: [
    { id: 's1', title: '…', html: `<p>…</p>` },                       // static HTML
    { id: 's2', title: '…', html: function (root) { root.innerHTML = '…'; SITE.interleave(…); } } // dynamic
  ],
  quiz: [{ q: '…', options: ['…','…','…','…'], answer: [1], why: '…', ref: 'path/or/section' }], // answer: several indices = multi-select
  flash: [['front', 'back']],
  after: function (root) { /* fill diagram placeholders once the page is in the DOM */ }
});
SITE.term('Term', 'definition', 'moduleId');
SITE.page({ id, group: 'Tools', icon: '⚗', title, short, summary, render: (root) => {…} }); // labs gallery, cheat sheet
```
`html` strings and quiz text are HTML. Dynamic sections get a fresh `div`; mount labs inside it. Give a dynamic
section a `search: '…'` text so the course search (and the `deck` command) can describe the lab.
The final exam draws evenly from every module; search covers sections, quiz options, flashcards and the glossary.

## Helpers
- `SITE.seq(actors, steps, {colW, gap})` → SVG string. Step: `{f, t, l, k}`; `f`/`t` actor indexes, `l` label;
  `k:'ret'` dashed reply, `k:'note'` amber note spanning `f..t`; `t` omitted or equal to `f` = self-call.
- `SITE.flow(nodes, {per, arrows, boxW, boxH})` → SVG string. Node: `{t, s, c}` (title, subtitle, color blue/red/green/amber);
  boxes wrap every `per` (default 4); consecutive boxes are joined unless `arrows: [[from, to, 'label']]` is given.
- `SITE.stepper(root, {intro, steps:[{title, note, state}]})`.
- `SITE.interleave(root, {scenarios:[{name, desc, init, actors:[{name, tag, run: function*(store, say){ … yield 'label' … }}], view, check}]})`.
  `say(cls, html)`: `a` blue, `b` amber, `x` red/bold, `g` green/bold.
- `SITE.animate(root, spec)` time-based animation: play/pause, restart, timeline scrubber, speed menu, optional sliders.
  `spec`: `intro`, `label` (aria text), `height` (300), `width` (640, SVG only), `duration` (8 s per loop), `loop` (true),
  `controls: [{key, label, min, max, step, value, unit}]`, and **one** renderer: `draw(ctx, f)` for a canvas, or
  `svg(f)` returning SVG markup. Optional `caption(f)` returns HTML shown under the stage.
  `f = {t, p, w, h, params, c}`: seconds, 0..1 progress, size, slider values, theme colours (`c.blue`, `c.red`…).
  A frame must be a **pure function of `f.t` and `f.params`**, no state between frames: that is what makes the
  scrubber, `course.py shots` and `?still=0.5` reproducible. Do not use `Math.random()`; use `SITE.rng(seed)`.
  Starts paused under `prefers-reduced-motion`; stops itself when the learner leaves the page.
- `SITE.rng(seed)` seeded generator returning numbers in [0, 1): create the particles once, outside `draw`.
- `SITE.esc(s)` HTML-escape.

## CSS building blocks
`.card .grid .g2 .g3 .cols2 .callout(.red .green .amber) .chip(.blue .red .green .amber) .tag(.new .rm .ch .pt)
.steps .layers>.layer>.row>.box(.new .old .key) .pill(.on .off .warn) .state .log .lab figure.fig .neg .pos`,
plus `<pre><code>` (copy button added automatically; `.cm .kw .hl` spans for comments, keywords, highlight).
Theme variables: `--blue --red --green --amber --ink --muted --paper --card --line` (+ `-soft`), dark mode automatic.

## Gotchas
- Same `storageKey` across two courses shares progress. Change it.
- `file://` works everywhere except `navigator.clipboard` in some browsers; use `course.py serve` if copy fails.
- A module file not listed in `index.html` silently never loads; `course.py check` reports it.

## Tooling around the engine
`scripts/inspect.mjs <dir>` (Node) loads `index.html`'s config and content files against a stub `SITE` and prints
the registered modules, pages, terms and the diagrams `after()` would draw as JSON; `course.py check`, `shots` and
`deck` are built on it. Content files must therefore not need the DOM at load time (touch the DOM only inside
`html: function`, `render` and `after`).
