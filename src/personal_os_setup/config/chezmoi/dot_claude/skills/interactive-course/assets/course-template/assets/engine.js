/* Learning-site engine: router, lessons, quizzes, exam, answer key, glossary, flashcards, search, progress.
   Content is registered by content/*.js through SITE.add (lesson module) and SITE.page (custom page).
   No build step, no network: works from file://. */
(function () {
  const SITE = (window.SITE = { items: [], glossary: [], config: { title: 'Course', short: 'C', storageKey: 'course-v1', examSize: 20, eyebrow: 'Interactive course', heroTitle: '', intro: '', background: '', fastTrack: '', mastered: 'you can explain this topic with confidence' } });
  SITE.add = (m) => SITE.items.push(Object.assign({ kind: 'm', sections: [], quiz: [], flash: [] }, m));
  SITE.page = (p) => SITE.items.push(Object.assign({ kind: 'p' }, p));
  SITE.term = (term, def, mod) => SITE.glossary.push({ term, def, mod });

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const strip = (h) => String(h).replace(/<[^>]*>/g, ' ').replace(/&[a-z]+;/g, ' ').replace(/\s+/g, ' ').trim();
  const L = 'ABCDEFGH';
  SITE.esc = esc;

  /* ---------- progress ---------- */
  const KEY = () => SITE.config.storageKey;
  let P = { read: {}, quiz: {}, exam: { best: 0, attempts: 0 }, theme: null };
  try { P = Object.assign(P, JSON.parse(localStorage.getItem(KEY()) || '{}')); } catch (e) {}
  const save = () => { try { localStorage.setItem(KEY(), JSON.stringify(P)); } catch (e) {} };
  const lessons = () => SITE.items.filter((i) => i.kind === 'm');
  const isDone = (m) => !!P.read[m.id];
  function overall() {
    const ms = lessons();
    const read = ms.filter(isDone).length;
    const quizzed = ms.filter((m) => P.quiz[m.id] && P.quiz[m.id].best === P.quiz[m.id].total && m.quiz.length).length;
    const pct = ms.length ? Math.round(((read + quizzed) / (ms.length * 2)) * 100) : 0;
    return { read, quizzed, total: ms.length, pct };
  }

  /* ---------- diagram helper: sequence diagram as SVG ---------- */
  let uid = 0;
  SITE.seq = function (actors, steps, o = {}) {
    const colW = o.colW || 170, n = actors.length, W = colW * n, top = 70, gap = o.gap || 44;
    const H = top + steps.length * gap + 30, id = 'mk' + ++uid;
    const x = (i) => colW * (i + 0.5);
    let s = `<svg class="diagram" viewBox="0 0 ${W} ${H}" role="img"><defs><marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="var(--blue)"/></marker><marker id="${id}r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="var(--muted)"/></marker></defs>`;
    actors.forEach((a, i) => {
      s += `<line x1="${x(i)}" y1="46" x2="${x(i)}" y2="${H - 8}" stroke="var(--line)" stroke-dasharray="4 4"/>`;
      s += `<rect x="${x(i) - colW / 2 + 8}" y="8" width="${colW - 16}" height="36" rx="9" fill="var(--blue-soft)" stroke="var(--blue)"/><text x="${x(i)}" y="31" text-anchor="middle" font-size="13" font-weight="700">${esc(a)}</text>`;
    });
    steps.forEach((st, k) => {
      const y = top + k * gap;
      if (st.k === 'note') {
        const a = Math.min(st.f, st.t ?? st.f), b = Math.max(st.f, st.t ?? st.f);
        const x1 = x(a) - 62, w = x(b) - x(a) + 124;
        s += `<rect x="${x1}" y="${y - 15}" width="${w}" height="30" rx="7" fill="var(--amber-soft)" stroke="var(--amber)"/><text x="${x1 + w / 2}" y="${y + 5}" text-anchor="middle" font-size="12.5">${esc(st.l)}</text>`;
      } else if (st.t === undefined || st.t === st.f) {
        const xi = x(st.f);
        s += `<path d="M${xi} ${y - 8} h38 v16 h-38" fill="none" stroke="var(--blue)" stroke-width="1.6" marker-end="url(#${id})"/><text x="${xi + 46}" y="${y + 4}" font-size="12.5">${esc(st.l)}</text>`;
      } else {
        const ret = st.k === 'ret', x1 = x(st.f), x2 = x(st.t), dir = x2 > x1 ? -1 : 1;
        s += `<line x1="${x1}" y1="${y}" x2="${x2 + dir * 2}" y2="${y}" stroke="${ret ? 'var(--muted)' : 'var(--blue)'}" stroke-width="1.8" ${ret ? 'stroke-dasharray="6 4"' : ''} marker-end="url(#${id}${ret ? 'r' : ''})"/>`;
        s += `<text x="${(x1 + x2) / 2}" y="${y - 7}" text-anchor="middle" font-size="12.5">${esc(st.l)}</text>`;
      }
    });
    return s + '</svg>';
  };

  /* ---------- diagram helper: boxes and arrows as SVG ----------
     SITE.flow([{ t: 'Title', s: 'subtitle', c: 'blue|red|green|amber' }, ...], { per: 4, arrows: [[from, to, 'label'], ...] })
     Boxes flow left to right, wrapping every `per`; consecutive boxes are joined by an arrow unless `arrows` is given. */
  SITE.flow = function (nodes, o = {}) {
    const per = o.per || 4, bw = o.boxW || 190, bh = o.boxH || 64, gx = o.gapX || 70, gy = o.gapY || 56, pad = 14;
    const rows = Math.ceil(nodes.length / per), cols = Math.min(per, nodes.length);
    const W = pad * 2 + cols * bw + (cols - 1) * gx, H = pad * 2 + rows * bh + (rows - 1) * gy, id = 'fl' + ++uid;
    const pos = nodes.map((_, i) => ({ x: pad + (i % per) * (bw + gx), y: pad + Math.floor(i / per) * (bh + gy) }));
    const col = { blue: ['var(--blue-soft)', 'var(--blue)'], red: ['var(--red-soft)', 'var(--red)'], green: ['var(--green-soft)', 'var(--green)'], amber: ['var(--amber-soft)', 'var(--amber)'] };
    let s = `<svg class="diagram" viewBox="0 0 ${W} ${H}" role="img"><defs><marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="var(--muted)"/></marker></defs>`;
    const edges = o.arrows || nodes.slice(1).map((_, i) => [i, i + 1]);
    edges.forEach(([a, b, l]) => {
      const A = pos[a], B = pos[b], same = A.y === B.y;
      const x1 = same ? A.x + bw : A.x + bw / 2, y1 = same ? A.y + bh / 2 : A.y + bh, x2 = same ? B.x : B.x + bw / 2, y2 = same ? B.y + bh / 2 : B.y;
      const wrap = !same && Math.abs(A.x - B.x) > bw; // row wrap: go down, across, down
      s += wrap ? `<path d="M${x1} ${y1} v${gy / 2} H${x2} V${y2}" fill="none" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#${id})"/>` : `<line x1="${x1}" y1="${y1}" x2="${x2 - (same ? 2 : 0)}" y2="${y2 - (same ? 0 : 2)}" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#${id})"/>`;
      if (l) s += `<text x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 6}" text-anchor="middle" font-size="12" class="mut">${esc(l)}</text>`;
    });
    nodes.forEach((n, i) => {
      const [f, st] = col[n.c] || col.blue, p = pos[i];
      s += `<rect x="${p.x}" y="${p.y}" width="${bw}" height="${bh}" rx="10" fill="${f}" stroke="${st}"/><text x="${p.x + bw / 2}" y="${p.y + (n.s ? 27 : 38)}" text-anchor="middle" font-size="14" font-weight="700">${esc(n.t)}</text>${n.s ? `<text x="${p.x + bw / 2}" y="${p.y + 47}" text-anchor="middle" font-size="12" class="mut">${esc(n.s)}</text>` : ''}`;
    });
    return s + '</svg>';
  };

  /* ---------- quiz ---------- */
  function shuffle(a, rnd = Math.random) { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
  const correctSet = (q) => new Set(q.answer);
  const isMulti = (q) => q.answer.length > 1;

  function renderQuestion(q, idx, opts) {
    const order = opts.shuffleOpts ? shuffle(q.options.map((_, i) => i)) : q.options.map((_, i) => i);
    const div = document.createElement('div');
    div.className = 'q';
    div.dataset.idx = idx;
    div._order = order;
    div._sel = new Set();
    div.innerHTML = `<div class="qh"><span class="qn">Q${idx + 1}.</span>${q.q}${isMulti(q) ? ' <span class="chip blue">select all that apply</span>' : ''}${opts.modTag ? ` <span class="chip">${esc(opts.modTag)}</span>` : ''}</div>
      ${order.map((oi, pos) => `<label class="opt" data-oi="${oi}"><input type="${isMulti(q) ? 'checkbox' : 'radio'}" name="q${opts.uid}_${idx}"><span class="ans-letter">${L[pos]}</span><span>${q.options[oi]}</span></label>`).join('')}
      <div class="acts" aria-live="polite">${opts.exam ? '' : '<button class="btn chk">Check answer</button><button class="btn alt rev">Show answer</button>'}<span class="verdict"></span></div>
      <div class="why"></div>`;
    div.addEventListener('change', (e) => {
      if (div._locked) return;
      const lab = e.target.closest('.opt'); if (!lab) return;
      const oi = +lab.dataset.oi;
      if (isMulti(q)) { e.target.checked ? div._sel.add(oi) : div._sel.delete(oi); lab.classList.toggle('sel', e.target.checked); }
      else { div._sel = new Set([oi]); $$('.opt', div).forEach((o) => o.classList.toggle('sel', +o.dataset.oi === oi)); }
    });
    if (!opts.exam) {
      $('.chk', div).onclick = () => grade(div, q, opts, false);
      $('.rev', div).onclick = () => grade(div, q, opts, true);
    }
    return div;
  }

  function grade(div, q, opts, reveal) {
    if (div._locked) return null;
    const cs = correctSet(q);
    if (!reveal && div._sel.size === 0) { $('.verdict', div).textContent = 'Pick an answer first.'; return null; }
    div._locked = true;
    const ok = !reveal && div._sel.size === cs.size && [...div._sel].every((i) => cs.has(i));
    div._ok = ok; div._revealed = reveal;
    $$('.opt', div).forEach((o) => {
      const oi = +o.dataset.oi; o.querySelector('input').disabled = true;
      o.classList.remove('sel');
      if (cs.has(oi)) o.classList.add(div._sel.has(oi) ? 'ok' : 'missed');
      else if (div._sel.has(oi)) o.classList.add('bad');
    });
    const v = $('.verdict', div);
    v.className = 'verdict ' + (reveal ? '' : ok ? 'ok' : 'bad');
    v.textContent = reveal ? 'Answer revealed' : ok ? 'Correct' : 'Not quite';
    const letters = div._order.map((oi, pos) => (cs.has(oi) ? L[pos] : null)).filter(Boolean).join(', ');
    const w = $('.why', div);
    w.innerHTML = `<b>Answer: ${letters}.</b> ${q.why || ''}${q.ref ? `<div class="ref">Source: <code>${esc(q.ref)}</code></div>` : ''}`;
    w.classList.add('show');
    if (opts.onGrade) opts.onGrade();
    return ok;
  }

  function mountQuiz(host, questions, o) {
    o.uid = ++uid;
    const box = document.createElement('div');
    const divs = questions.map((q, i) => renderQuestion(q, i, o));
    divs.forEach((d) => box.appendChild(d));
    const sum = document.createElement('div'); sum.className = 'card'; sum.style.display = 'none'; box.appendChild(sum);
    const update = () => {
      const done = divs.filter((d) => d._locked).length;
      if (done < divs.length) return;
      const right = divs.filter((d) => d._ok).length;
      sum.style.display = 'block';
      sum.innerHTML = `<div class="eyebrow">Result</div><div class="score">${right} / ${divs.length}</div><p>${right === divs.length ? 'Perfect — this module is mastered.' : 'Review the explanations above, then retry to reach full marks.'}</p><button class="btn alt retry">Retry quiz</button>`;
      $('.retry', sum).onclick = () => { host.innerHTML = ''; mountQuiz(host, questions, o); };
      if (o.onDone) o.onDone(right, divs.length);
    };
    o.onGrade = update;
    host.appendChild(box);
    return divs;
  }

  /* ---------- views ---------- */
  const view = () => $('#content');

  function homeView() {
    const o = overall(), ms = lessons();
    const groups = [...new Set(ms.map((m) => m.track))];
    const C = SITE.config, fast = C.fastTrack ? `<li>Short on time? <i>Fast track:</i> ${C.fastTrack}</li>` : '';
    let h = `<div class="hero"><div class="eyebrow">${esc(C.eyebrow)}</div><h1>${C.heroTitle || esc(C.title)}</h1><p>${C.intro}</p>
      <p style="margin-top:18px"><a class="btn" href="#/m/${ms[0].id}">Start the path</a> &nbsp; <a class="btn alt" href="#/exam">Jump to the exam</a></p></div>
      <div class="card" style="margin-bottom:22px"><div class="eyebrow">How to use this course</div><p style="margin:4px 0">${ms.length} modules · about <b>${ms.reduce((a, m) => a + (m.minutes || 8), 0)} minutes</b> of reading plus quizzes.${C.background ? ` <b>Assumed background:</b> ${C.background}` : ''}</p><ol style="margin:6px 0 0"><li><b>Read in order</b> — each track builds on the previous one.</li><li>Take each module’s quiz <b>before</b> peeking at the answer key; retry until 100%.</li><li>Use the <b>labs</b> to break things yourself; finish with the <b>final exam</b>.</li>${fast}</ol></div>
      <div class="grid g3" style="margin-bottom:26px">
        <div class="card"><div class="eyebrow">Progress</div><div class="score">${o.pct}%</div><div class="pbar" style="width:100%"><i style="width:${o.pct}%"></i></div></div>
        <div class="card"><div class="eyebrow">Lessons read</div><div class="score">${o.read}<small style="font-size:18px;color:var(--muted)"> / ${o.total}</small></div></div>
        <div class="card"><div class="eyebrow">Quizzes at 100%</div><div class="score">${o.quizzed}<small style="font-size:18px;color:var(--muted)"> / ${ms.filter((m) => m.quiz.length).length}</small></div></div></div>`;
    let n = 0;
    groups.forEach((g) => {
      h += `<h2>${esc(g)}</h2><div class="grid g2">`;
      ms.filter((m) => m.track === g).forEach((m) => {
        n++;
        h += `<a class="card pathcard ${isDone(m) ? 'done' : ''}" href="#/m/${m.id}"><span class="n">${isDone(m) ? '✓' : n}</span><div><h3>${esc(m.title)}</h3><p>${esc(m.summary || '')}</p><div class="meta" style="margin:8px 0 0"><span class="chip">${m.minutes || 8} min</span><span class="chip">${m.quiz.length} questions</span>${P.quiz[m.id] ? `<span class="chip green">best ${P.quiz[m.id].best}/${P.quiz[m.id].total}</span>` : ''}</div></div></a>`;
      });
      h += '</div>';
    });
    const extras = SITE.items.filter((i) => i.kind === 'p' && i.group === 'Tools');
    h += `<h2>Labs, tools and revision</h2><div class="grid g2">` + extras.map((p) => `<a class="card pathcard" href="#/p/${p.id}"><span class="n">${p.icon || '◆'}</span><div><h3>${esc(p.title)}</h3><p>${esc(p.summary || '')}</p></div></a>`).join('') + '</div>';
    view().innerHTML = h;
  }

  function lessonView(m) {
    const idx = lessons().indexOf(m), prev = lessons()[idx - 1], next = lessons()[idx + 1];
    let h = `<div class="eyebrow">${esc(m.track)} · Module ${idx + 1}</div><h1>${esc(m.title)}</h1><p class="lead">${m.summary || ''}</p>
      <div class="meta"><span class="chip blue">${m.minutes || 8} min read</span><span class="chip">${m.quiz.length} quiz questions</span>${isDone(m) ? '<span class="chip green">completed</span>' : ''}</div>`;
    if (m.objectives && m.objectives.length) h += `<div class="objectives"><h3>After this module you can…</h3><ul>${m.objectives.map((o) => `<li>${o}</li>`).join('')}</ul></div>`;
    m.sections.forEach((s) => (h += `<section id="s-${s.id}"><h2>${s.title}</h2>${typeof s.html === 'function' ? '<div class="dyn"></div>' : s.html}</section>`));
    h += `<div style="margin-top:30px"><button class="btn ${isDone(m) ? 'alt' : ''}" id="markread">${isDone(m) ? '✓ Completed — click to unmark' : 'Mark lesson as completed'}</button></div>`;
    if (m.quiz.length) h += `<h2 id="quiz">Check your understanding</h2><p class="lead" style="font-size:16px">Answer, then press “Check answer” for instant feedback with the explanation and the source file. Everything is also listed in the <a href="#/answers">answer key</a>.</p><div id="qhost"></div>`;
    h += `<div class="pager"><div>${prev ? `<a class="btn alt" href="#/m/${prev.id}">← ${esc(prev.title)}</a>` : ''}</div><div>${next ? `<a class="btn" href="#/m/${next.id}">${esc(next.title)} →</a>` : '<a class="btn" href="#/exam">Take the final exam →</a>'}</div></div>`;
    view().innerHTML = h;
    $$('.dyn').forEach((d, i) => { const fs = m.sections.filter((s) => typeof s.html === 'function'); fs[i].html(d); });
    $('#markread').onclick = () => { P.read[m.id] = !P.read[m.id]; save(); render(); };
    if (m.quiz.length) mountQuiz($('#qhost'), m.quiz, { onDone: (r, t) => { const b = P.quiz[m.id]; P.quiz[m.id] = { best: Math.max(b ? b.best : 0, r), total: t }; save(); sideView(); topbar(); } });
    if (m.after) m.after(view());
  }

  function examView() {
    const pool = lessons().flatMap((m) => m.quiz.map((q) => ({ q, mod: m.title })));
    const N = Math.min(SITE.config.examSize, pool.length);
    // Draw evenly: one question per module in turn, so a module with many questions is not over-represented.
    const evenDraw = () => {
      const by = lessons().map((m) => shuffle(pool.filter((p) => p.mod === m.title)));
      const out = [];
      while (out.length < N && by.some((b) => b.length)) by.forEach((b) => { if (b.length && out.length < N) out.push(b.shift()); });
      return shuffle(out);
    };
    view().innerHTML = `<div class="eyebrow">Assessment</div><h1>Final exam</h1><p class="lead">${N} questions drawn at random, spread evenly over the modules, from all ${pool.length} quiz questions; options shuffled. No feedback until you submit. Best score so far: <b>${P.exam.best || 0}</b>. Attempts: ${P.exam.attempts || 0}.</p><div id="exh"></div>`;
    const start = () => {
      const picks = evenDraw();
      const host = $('#exh'); host.innerHTML = '';
      const divs = picks.map((p, i) => { const d = renderQuestion(p.q, i, { exam: true, shuffleOpts: true, uid: ++uid, modTag: p.mod }); host.appendChild(d); return d; });
      const sub = document.createElement('button'); sub.className = 'btn'; sub.textContent = 'Submit exam'; host.appendChild(sub);
      sub.onclick = () => {
        let right = 0;
        divs.forEach((d, i) => {
          if (d._sel.size === 0) { grade(d, picks[i].q, {}, true); $('.verdict', d).textContent = 'Unanswered'; }
          else if (grade(d, picks[i].q, {}, false) === true) right++;
        });
        P.exam.attempts = (P.exam.attempts || 0) + 1; P.exam.best = Math.max(P.exam.best || 0, right); P.exam.lastTotal = N; save();
        sub.remove();
        const r = document.createElement('div'); r.className = 'card'; const pct = Math.round((right / N) * 100);
        r.innerHTML = `<div class="eyebrow">Your result</div><div class="score">${right} / ${N} <small style="font-size:20px;color:var(--muted)">(${pct}%)</small></div><p>${pct >= 90 ? 'Excellent — ' + SITE.config.mastered + '.' : pct >= 70 ? 'Solid. Re-read the modules for the questions you missed.' : 'Keep going — revisit the lessons flagged in red and retry.'}</p><button class="btn" id="again">New attempt</button>`;
        host.prepend(r); window.scrollTo({ top: 0, behavior: 'smooth' });
        $('#again').onclick = () => examView();
      };
    };
    start();
  }

  function answersView() {
    let h = `<div class="eyebrow">Revision</div><h1>Answer key</h1><p class="lead">Every quiz question with its correct answer and the reasoning. Use it to revise, or to check yourself after trying a module quiz.</p>`;
    lessons().forEach((m) => {
      if (!m.quiz.length) return;
      h += `<h2>${esc(m.title)}</h2>`;
      m.quiz.forEach((q, i) => {
        h += `<details><summary>Q${i + 1}. ${q.q}</summary><div style="margin-top:8px">${q.options.map((o, k) => `<div class="opt ${q.answer.includes(k) ? 'ok' : ''}" style="cursor:default"><span class="ans-letter">${L[k]}</span><span>${o}</span></div>`).join('')}<div class="why show"><b>Answer: ${q.answer.map((k) => L[k]).join(', ')}.</b> ${q.why || ''}${q.ref ? `<div class="ref">Source: <code>${esc(q.ref)}</code></div>` : ''}</div></div></details>`;
      });
    });
    view().innerHTML = h;
  }

  function glossaryView() {
    view().innerHTML = `<div class="eyebrow">Reference</div><h1>Glossary</h1><p class="lead">${SITE.glossary.length} terms used across the course.</p><input id="gf" type="text" placeholder="Filter terms…" style="width:100%;margin-bottom:12px"><table><thead><tr><th style="width:24%">Term</th><th>Meaning</th><th style="width:15%">Module</th></tr></thead><tbody id="gb"></tbody></table>`;
    const draw = (f = '') => {
      const rows = SITE.glossary.slice().sort((a, b) => a.term.localeCompare(b.term)).filter((g) => (g.term + ' ' + strip(g.def)).toLowerCase().includes(f.toLowerCase()));
      $('#gb').innerHTML = rows.map((g) => { const m = lessons().find((x) => x.id === g.mod); return `<tr><td><b>${g.term}</b></td><td>${g.def}</td><td>${m ? `<a href="#/m/${m.id}">${esc(m.title.split(' ').slice(0, 3).join(' '))}…</a>` : ''}</td></tr>`; }).join('');
    };
    draw(); $('#gf').oninput = (e) => draw(e.target.value);
  }

  function cardsView() {
    const ms = lessons().filter((m) => m.flash.length);
    view().innerHTML = `<div class="eyebrow">Revision</div><h1>Flashcards</h1><p class="lead">Click the card (or press Space) to flip. ← → to move.</p><select id="fd"><option value="all">All modules</option>${ms.map((m) => `<option value="${m.id}">${esc(m.title)}</option>`).join('')}</select> <button class="btn alt" id="fs">Shuffle</button><div class="flash" id="fc" role="button" tabindex="0" aria-label="Flashcard: press Enter or Space to flip"><div class="in"><div class="f"></div><div class="b"></div></div></div><div class="meta" style="justify-content:space-between"><button class="btn alt" id="fp">← Prev</button><span id="fn" class="chip"></span><button class="btn" id="fx">Next →</button></div>`;
    let deck = [], i = 0;
    const load = () => { const v = $('#fd').value; deck = ms.filter((m) => v === 'all' || m.id === v).flatMap((m) => m.flash); i = 0; show(); };
    const show = () => { const c = $('#fc'); c.classList.remove('flip'); if (!deck.length) return; $('.f', c).innerHTML = deck[i][0]; $('.b', c).innerHTML = deck[i][1]; $('#fn').textContent = `${i + 1} / ${deck.length}`; };
    $('#fd').onchange = load; $('#fs').onclick = () => { deck = shuffle(deck); i = 0; show(); };
    $('#fx').onclick = () => { i = (i + 1) % deck.length; show(); }; $('#fp').onclick = () => { i = (i - 1 + deck.length) % deck.length; show(); };
    $('#fc').onclick = () => $('#fc').classList.toggle('flip');
    window._cardKeys = (e) => { if (!$('#fc')) return; if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); $('#fc').classList.toggle('flip'); } if (e.key === 'ArrowRight') $('#fx').click(); if (e.key === 'ArrowLeft') $('#fp').click(); };
    load();
  }

  function searchView(q) {
    q = decodeURIComponent(q || '').trim().toLowerCase();
    const hits = [];
    SITE.items.forEach((it) => {
      const href = it.kind === 'm' ? `#/m/${it.id}` : `#/p/${it.id}`;
      const parts = [{ t: it.title, a: '' }].concat((it.sections || []).map((s) => ({ t: s.title + ' ' + (typeof s.html === 'string' ? strip(s.html) : strip(s.search || '')), a: '' })), (it.quiz || []).map((x) => ({ t: strip(x.q) + ' ' + strip(x.options.join(' ')) + ' ' + strip(x.why || ''), a: 'quiz' })), (it.flash || []).map((f) => ({ t: strip(f[0]) + ' ' + strip(f[1]), a: 'card' })));
      parts.forEach((p) => { const i = p.t.toLowerCase().indexOf(q); if (q && i >= 0) hits.push({ it, href, snip: p.t.slice(Math.max(0, i - 60), i + 140), q: p.a }); });
    });
    SITE.glossary.forEach((g) => { if (q && (g.term + ' ' + strip(g.def)).toLowerCase().includes(q)) hits.push({ it: { title: 'Glossary' }, href: '#/glossary', snip: g.term + ' — ' + strip(g.def).slice(0, 160) }); });
    view().innerHTML = `<div class="eyebrow">Search</div><h1>“${esc(q)}”</h1><p class="lead">${hits.length} result(s)</p>` + hits.slice(0, 40).map((h) => `<a class="card" style="display:block;margin:10px 0;text-decoration:none;color:inherit" href="${h.href}"><b>${esc(h.it.title)}</b> ${h.q ? `<span class="chip">${h.q}</span>` : ''}<div class="ref" style="font-size:14px">…${esc(h.snip)}…</div></a>`).join('');
  }

  /* ---------- shell ---------- */
  function sideView() {
    const groups = []; SITE.items.forEach((i) => { const g = i.kind === 'm' ? i.track : (i.group || 'Tools'); if (!groups.includes(g)) groups.push(g); });
    const cur = location.hash;
    let h = `<div class="logo" onclick="location.hash='#/'"><b>${SITE.config.short}</b><span>${esc(SITE.config.title)} course</span></div><input id="search" type="text" placeholder="Search the course…" aria-label="Search the course" value="">`;
    h += `<nav class="nav" aria-label="Course"><a href="#/" class="${cur === '' || cur === '#/' ? 'on' : ''}"><span class="dot">⌂</span>Learning path</a>`;
    groups.forEach((g) => {
      h += `<div class="grp">${esc(g)}</div>`;
      SITE.items.filter((i) => (i.kind === 'm' ? i.track : i.group || 'Tools') === g).forEach((i) => {
        const href = i.kind === 'm' ? `#/m/${i.id}` : `#/p/${i.id}`;
        const q = i.kind === 'm' && P.quiz[i.id];
        h += `<a href="${href}" class="${cur.startsWith(href) ? 'on' : ''} ${i.kind === 'm' && isDone(i) ? 'done' : ''}"><span class="dot">${i.kind === 'm' ? (isDone(i) ? '✓' : '') : i.icon || '◆'}</span>${esc(i.short || i.title)}${q ? `<span class="sc">${q.best}/${q.total}</span>` : ''}</a>`;
      });
    });
    h += `<div class="grp">Assessment &amp; revision</div><a href="#/exam" class="${cur === '#/exam' ? 'on' : ''}"><span class="dot">★</span>Final exam${P.exam.best ? `<span class="sc">best ${P.exam.best}</span>` : ''}</a><a href="#/answers" class="${cur === '#/answers' ? 'on' : ''}"><span class="dot">✔</span>Answer key</a><a href="#/cards" class="${cur === '#/cards' ? 'on' : ''}"><span class="dot">▤</span>Flashcards</a><a href="#/glossary" class="${cur === '#/glossary' ? 'on' : ''}"><span class="dot">Aa</span>Glossary</a></nav>`;
    $('#side').innerHTML = h;
    const s = $('#search');
    s.onkeydown = (e) => { if (e.key === 'Enter' && s.value.trim()) location.hash = '#/search/' + encodeURIComponent(s.value.trim()); };
  }
  function topbar() { const o = overall(); $('#tpct').textContent = o.pct + '%'; $('#tbar').style.width = o.pct + '%'; }

  function render() {
    const h = location.hash || '#/', parts = h.split('/');
    sideView(); topbar();
    const route = parts[1] || '';
    if (route === 'm') { const m = lessons().find((x) => x.id === parts[2]); m ? lessonView(m) : homeView(); }
    else if (route === 'p') { const p = SITE.items.find((x) => x.kind === 'p' && x.id === parts[2]); if (p) { view().innerHTML = `<div class="eyebrow">${esc(p.group || 'Tools')}</div><h1>${esc(p.title)}</h1><p class="lead">${p.summary || ''}</p><div id="pp"></div>`; p.render($('#pp')); } else homeView(); }
    else if (route === 'exam') examView();
    else if (route === 'answers') answersView();
    else if (route === 'glossary') glossaryView();
    else if (route === 'cards') cardsView();
    else if (route === 'search') searchView(parts.slice(2).join('/'));
    else homeView();
    $$('pre', view()).forEach((pre) => { const b = document.createElement('button'); b.className = 'copy'; b.textContent = 'copy'; b.onclick = () => { navigator.clipboard && navigator.clipboard.writeText(pre.innerText.replace(/^copy\n?/, '')); b.textContent = 'copied'; setTimeout(() => (b.textContent = 'copy'), 1200); }; pre.appendChild(b); });
    $('#side').classList.remove('open');
    window.scrollTo(0, 0);
    // Used by `course.py shots` to size full-page screenshots.
    setTimeout(() => { const c = $('#content'); if (c) document.documentElement.dataset.h = Math.ceil(c.getBoundingClientRect().bottom + window.scrollY + 90); }, 150);
  }

  // Authoring tends to put the right answer in the same slot. Rotate single-answer questions so the
  // correct option lands evenly on A/B/C/D (deterministic: stable across reloads and in the answer key).
  function balance() {
    let k = 0;
    lessons().forEach((m) => m.quiz.forEach((q) => {
      if (q.answer.length !== 1 || q.options.length < 2) return;
      const n = q.options.length, correct = q.options[q.answer[0]], rest = q.options.filter((_, i) => i !== q.answer[0]), pos = k++ % n;
      rest.splice(pos, 0, correct); q.options = rest; q.answer = [pos];
    }));
  }
  SITE.start = function () {
    balance();
    document.title = SITE.config.title + ' — interactive course';
    document.documentElement.dataset.theme = P.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    document.body.innerHTML = `<div id="app"><aside id="side" aria-label="Navigation"></aside><div id="main"><div id="topbar"><button class="iconbtn" id="menu" aria-label="Toggle menu">☰</button><span class="grow"></span><span style="font-size:13px;color:var(--muted)">Progress <b id="tpct"></b></span><div class="pbar"><i id="tbar"></i></div><button class="iconbtn" id="theme" title="Toggle dark mode" aria-label="Toggle dark mode">◐</button><button class="iconbtn" id="reset" title="Reset progress" aria-label="Reset progress">⟲</button></div><div id="content"></div></div></div>`;
    $('#menu').onclick = () => $('#side').classList.toggle('open');
    $('#theme').onclick = () => { const d = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = d; P.theme = d; save(); };
    $('#reset').onclick = () => { if (confirm('Reset all progress and scores?')) { P = { read: {}, quiz: {}, exam: { best: 0, attempts: 0 }, theme: P.theme }; save(); render(); } };
    window.addEventListener('hashchange', render);
    window.addEventListener('keydown', (e) => { if (window._cardKeys) window._cardKeys(e); });
    render();
  };
  window.addEventListener('DOMContentLoaded', () => setTimeout(() => SITE.start(), 0));
})();
