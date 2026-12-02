/* Generic lab builders. A lab is a small JS state machine that mirrors the REAL algorithm of the topic,
   so the learner can break it and cannot reach a state the real system could not reach.
   - SITE.stepper:    walk a fixed scenario state by state (Prev / Next), see the state and the explanation.
   - SITE.interleave: actors written as generators; the learner chooses who runs the next step.
   Both mount into `root` (an element) and use only classes from style.css. */
(function () {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  /* spec: { intro, steps: [{ title, note, state: {...} }] } */
  SITE.stepper = function (root, spec) {
    let i = 0;
    root.innerHTML = `<div class="lab">${spec.intro ? `<p class="ref" style="margin:0 0 10px">${spec.intro}</p>` : ''}
      <div class="grid g2"><div><b data-t></b><p data-n style="margin:6px 0 0"></p></div><div><b>State</b><div class="state" data-s style="margin-top:8px"></div></div></div>
      <div style="display:flex;gap:10px;align-items:center;margin-top:12px"><button class="btn alt" data-p>← Prev</button><button class="btn" data-x>Next →</button><span class="chip" data-c></span></div></div>`;
    const q = (a) => root.querySelector(`[${a}]`);
    const draw = () => {
      const st = spec.steps[i];
      q('data-t').textContent = st.title; q('data-n').innerHTML = st.note || '';
      q('data-s').textContent = JSON.stringify(st.state, null, 2); q('data-c').textContent = `${i + 1} / ${spec.steps.length}`;
      q('data-p').disabled = i === 0; q('data-x').disabled = i === spec.steps.length - 1;
    };
    q('data-p').onclick = () => { i--; draw(); }; q('data-x').onclick = () => { i++; draw(); }; draw();
  };

  /* spec: { intro, scenarios: [{ name, desc, init: () => store, actors: [{ name, tag, run: function* (store, say) {...} }],
             view: (store) => object-to-show, check: (store, allDone) => [{ ok, text }] }] }
     `say(cls, html)` writes a log line (cls: a | b | x | g). `yield 'label'` ends one step and names where the actor waits. */
  SITE.interleave = function (root, spec) {
    root.innerHTML = `<div class="lab"><div style="display:flex;gap:14px;flex-wrap:wrap;align-items:end"><label>Scenario<br><select data-sc></select></label><button class="btn" data-go>Start / reset</button></div>
      <p class="ref" data-d style="margin:10px 0 0"></p>
      <div class="grid g2" style="margin-top:12px"><div><b>Actors</b> <span class="ref">(“step” = one operation of one actor)</span><div data-l style="margin-top:8px"></div><button class="btn alt" data-r style="margin-top:6px">Run randomly to the end</button></div>
      <div><b>Shared state</b><div class="state" data-st style="margin-top:8px"></div></div></div>
      <div style="margin-top:12px" data-k></div><b>Log</b><div class="log" data-log></div></div>`;
    const q = (a) => root.querySelector(`[${a}]`), sel = q('data-sc');
    spec.scenarios.forEach((s, n) => sel.add(new Option(s.name, n)));
    let store, hs, lines, sc;
    const say = (c, t) => { lines.push(`<div class="${c}">${t}</div>`); q('data-log').innerHTML = lines.join(''); q('data-log').scrollTop = 1e9; };
    const reset = () => {
      sc = spec.scenarios[sel.value]; store = sc.init(); lines = [];
      hs = sc.actors.map((a) => ({ a, gen: a.run(store, say), done: false, at: null }));
      q('data-d').textContent = sc.desc; q('data-log').innerHTML = ''; draw();
    };
    const step = (h) => { if (h.done) return; const r = h.gen.next(); if (r.done) h.done = true; else h.at = r.value; draw(); };
    const draw = () => {
      q('data-l').innerHTML = hs.map((h, n) => `<div class="card" style="padding:8px 12px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;gap:8px"><div><b>${esc(h.a.name)}</b> ${h.a.tag ? `<span class="chip">${esc(h.a.tag)}</span>` : ''}<div class="ref">${h.done ? 'finished' : 'waiting at: ' + esc(h.at || 'start')}</div></div><button class="btn alt" data-i="${n}" ${h.done ? 'disabled' : ''}>step</button></div>`).join('');
      root.querySelectorAll('[data-i]').forEach((b) => (b.onclick = () => step(hs[+b.dataset.i])));
      q('data-st').textContent = JSON.stringify(sc.view ? sc.view(store) : store, null, 2);
      const all = hs.every((h) => h.done);
      q('data-k').innerHTML = (sc.check ? sc.check(store, all) : []).map((c) => `<span class="pill ${c.ok ? 'on' : 'warn'}">${esc(c.text)}</span>`).join('');
    };
    q('data-go').onclick = reset; sel.onchange = reset;
    q('data-r').onclick = () => { let g = 0; while (hs.some((h) => !h.done) && g++ < 500) { const live = hs.filter((h) => !h.done); step(live[Math.floor(Math.random() * live.length)]); } };
    reset();
  };

  /* Seeded random numbers (mulberry32): `const rnd = SITE.rng(7); rnd()` -> [0, 1). Use it inside animations so a frame
     is the same every time it is drawn (scrubbing back must not reshuffle particles). */
  SITE.rng = function (seed) {
    let a = seed >>> 0;
    return function () { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  };

  /* Time-based animation with play / pause / restart, a timeline scrubber, a speed menu and optional parameter sliders.
     spec: { intro, label (aria text), height: 300, width: 640 (svg only), duration: 8 (seconds per loop), loop: true,
             controls: [{ key, label, min, max, step, value, unit }],
             draw(ctx, f)  -> canvas mode, draws one frame;   OR   svg(f) -> string of SVG markup for one frame,
             caption(f)    -> optional HTML shown under the stage }
     f = { t (seconds), p (0..1 progress), w, h, params, c (theme colours: blue red green amber ink muted paper card line) }.
     A frame must be a PURE function of f.t and f.params (no state kept between frames, use SITE.rng for randomness):
     that is what makes the scrubber, the screenshots and `?still=0.5` work. */
  SITE.animate = function (root, spec) {
    const W = spec.width || 640, H = spec.height || 300, dur = spec.duration || 8, loop = spec.loop !== false;
    const ctl = spec.controls || [], params = {};
    ctl.forEach((c) => (params[c.key] = c.value));
    root.innerHTML = `<div class="lab anim">${spec.intro ? `<p class="ref" style="margin:0 0 10px">${spec.intro}</p>` : ''}
      <div class="stage" data-stage></div>
      <div class="anim-bar"><button class="btn" data-pp>Pause</button><button class="btn alt" data-rs aria-label="Restart">↺</button>
        <input type="range" data-sc min="0" max="1000" value="0" aria-label="Timeline">
        <label>Speed <select data-sp><option value="0.25">0.25×</option><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select></label></div>
      <div class="anim-ctl" data-ctl></div><div class="ref" data-cap style="margin-top:8px"></div></div>`;
    const q = (a) => root.querySelector(`[${a}]`), stage = q('data-stage');
    const color = () => { const cs = getComputedStyle(document.documentElement), o = {}; ['blue', 'red', 'green', 'amber', 'ink', 'muted', 'paper', 'card', 'line'].forEach((k) => (o[k] = cs.getPropertyValue('--' + k).trim())); return o; };
    let cv, cx, svg;
    if (spec.draw) { cv = document.createElement('canvas'); cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', spec.label || 'Animation'); cv.style.height = H + 'px'; stage.appendChild(cv); cx = cv.getContext('2d'); }
    else { stage.innerHTML = `<svg class="diagram" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(spec.label || 'Animation')}"></svg>`; svg = stage.firstChild; }
    ctl.forEach((c) => {
      const l = document.createElement('label');
      l.innerHTML = `${esc(c.label)}: <b data-o></b>${c.unit ? ' ' + esc(c.unit) : ''}<input type="range" min="${c.min}" max="${c.max}" step="${c.step || 1}" value="${c.value}">`;
      const inp = l.querySelector('input'), o = l.querySelector('[data-o]');
      inp.oninput = () => { params[c.key] = +inp.value; o.textContent = inp.value; dirty = true; };
      o.textContent = c.value; q('data-ctl').appendChild(l);
    });
    const still = new URLSearchParams(location.search).get('still');
    const reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    let p = still !== null ? Math.min(Math.max(+still || 0, 0), 1) : 0, playing = still === null && !reduced, speed = 1, last = 0, dirty = true, seen = false, idle = 0;
    const pp = q('data-pp'), sc = q('data-sc');
    const label = () => { pp.textContent = playing ? 'Pause' : (p >= 1 && !loop ? 'Replay' : 'Play'); };
    const frame = () => {
      const f = { t: p * dur, p, w: W, h: H, params, c: color() };
      if (cv) {
        const dpr = window.devicePixelRatio || 1, w = Math.max(stage.clientWidth, 200); f.w = w;
        if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(H * dpr); }
        cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, w, H); spec.draw(cx, f);
      } else svg.innerHTML = spec.svg(f);
      if (spec.caption) q('data-cap').innerHTML = spec.caption(f);
      sc.value = Math.round(p * 1000); dirty = false;
    };
    const tick = (ts) => {
      if (root.isConnected) seen = true; else if (seen || ++idle > 120) return;
      const dt = last ? Math.min((ts - last) / 1000, 0.1) : 0; last = ts;
      if (playing) {
        p += dt * speed / dur; dirty = true;
        if (p >= 1) { if (loop) p -= 1; else { p = 1; playing = false; label(); } }
      }
      if (dirty && seen) frame();
      requestAnimationFrame(tick);
    };
    pp.onclick = () => { if (!playing && p >= 1) p = 0; playing = !playing; dirty = true; label(); };
    q('data-rs').onclick = () => { p = 0; playing = true; dirty = true; label(); };
    q('data-sp').onchange = (e) => (speed = +e.target.value);
    sc.oninput = () => { p = sc.value / 1000; playing = false; dirty = true; label(); };
    label(); requestAnimationFrame(tick);
  };
})();
