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
})();
