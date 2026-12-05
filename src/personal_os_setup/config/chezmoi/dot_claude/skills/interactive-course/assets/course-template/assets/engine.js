/* Learning-site engine: router, lessons, quizzes, exam, answer key, glossary, flashcards, search, progress.
   Content is registered by content/*.js through SITE.add (lesson module) and SITE.page (custom page).
   No build step, no network: works from file://. */
(function () {
  const SITE = (window.SITE = { items: [], glossary: [], config: { lang: 'en', title: 'Course', short: 'C', storageKey: 'course-v1', examSize: 20, eyebrow: 'Interactive course', heroTitle: '', intro: '', background: '', fastTrack: '', mastered: 'you can explain this topic with confidence' } });
  SITE.add = (m) => SITE.items.push(Object.assign({ kind: 'm', sections: [], quiz: [], flash: [] }, m));
  SITE.page = (p) => SITE.items.push(Object.assign({ kind: 'p' }, p));
  SITE.term = (term, def, mod) => SITE.glossary.push({ term, def, mod });
  /* Extra languages: each translation file next to a content file (content/m01-x.fr.js) calls
     SITE.translate('fr', { strings: { key: 'text' | null } }); the strings of all files merge per language. */
  SITE.i18n = {};
  SITE.translate = (code, data) => {
    const entry = (SITE.i18n[code] = SITE.i18n[code] || { strings: {}, _source: {} });
    Object.assign(entry.strings, data.strings || {});
    Object.assign(entry._source, data._source || {});
  };

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const strip = (h) => String(h).replace(/<[^>]*>/g, ' ').replace(/&[a-z]+;/g, ' ').replace(/\s+/g, ' ').trim();
  const L = 'ABCDEFGH';
  SITE.esc = esc;


  /* ---------- UI language (course content is translated separately, see SITE.translate) ---------- */
  const UI = {
    en: {
      eyebrow: 'Interactive course', chapters: 'Tracks', search: 'Search the course…', courseSuffix: '{title} course', path: 'Learning path', assess: 'Assessment & revision',
      exam: 'Final exam', answers: 'Answer key', cards: 'Flashcards', glossary: 'Glossary', tools: 'Tools',
      best: 'best {n}', progress: 'Progress', menu: 'Toggle menu', dark: 'Toggle dark mode', reset: 'Reset progress', language: 'Language',
      resetConfirm: 'Reset all progress and scores?', pageTitle: '{title} — interactive course',
      start: 'Start the path', jump: 'Jump to the exam', how: 'How to use this course',
      howStats: '{n} modules · about <b>{min} minutes</b> of reading plus quizzes.', background: 'Assumed background:',
      step1: '<b>Read in order</b> — each track builds on the previous one.',
      step2: 'Take each module’s quiz <b>before</b> peeking at the answer key; retry until 100%.',
      step3: 'Use the <b>labs</b> to break things yourself; finish with the <b>final exam</b>.',
      fast: 'Short on time? <i>Fast track:</i> {x}', lessonsRead: 'Lessons read', quizzes100: 'Quizzes at 100%',
      min: '{n} min', questions: '{n} questions', toolsHead: 'Labs, tools and revision',
      module: 'Module {n}', minRead: '{n} min read', quizQuestions: '{n} quiz questions', completed: 'completed',
      objectives: 'After this module you can…', markRead: 'Mark lesson as completed', unmark: '✓ Completed — click to unmark',
      checkHead: 'Check your understanding',
      checkLead: 'Answer, then press “Check answer” for instant feedback with the explanation and the source file. Everything is also listed in the <a href="#/answers">answer key</a>.',
      takeExam: 'Take the final exam →',
      assessment: 'Assessment',
      examLead: '{n} questions drawn at random, spread evenly over the modules, from all {pool} quiz questions; options shuffled. No feedback until you submit. Best score so far: <b>{best}</b>. Attempts: {tries}.',
      submit: 'Submit exam', unanswered: 'Unanswered', yourResult: 'Your result',
      excellent: 'Excellent — {mastered}.', solid: 'Solid. Re-read the modules for the questions you missed.',
      keepGoing: 'Keep going — revisit the lessons flagged in red and retry.', again: 'New attempt',
      revision: 'Revision', answersLead: 'Every quiz question with its correct answer and the reasoning. Use it to revise, or to check yourself after trying a module quiz.',
      reference: 'Reference', terms: '{n} terms used across the course.', filter: 'Filter terms…', term: 'Term', meaning: 'Meaning', moduleCol: 'Module',
      cardsLead: 'Click the card (or press Space) to flip. ← → to move.', allModules: 'All modules', shuffle: 'Shuffle',
      cardAria: 'Flashcard: press Enter or Space to flip', prev: '← Prev', next: 'Next →',
      searchEyebrow: 'Search', results: '{n} result(s)', chipQuiz: 'quiz', chipCard: 'card',
      qMulti: 'select all that apply', check: 'Check answer', show: 'Show answer', pick: 'Pick an answer first.',
      revealed: 'Answer revealed', correct: 'Correct', notQuite: 'Not quite', answer: 'Answer: {x}.', source: 'Source:',
      result: 'Result', perfect: 'Perfect — this module is mastered.', review: 'Review the explanations above, then retry to reach full marks.', retry: 'Retry quiz',
      copy: 'copy', copied: 'copied'
    },
    fr: {
      eyebrow: 'Cours interactif', chapters: 'Thèmes', search: 'Rechercher dans le cours…', courseSuffix: 'Cours {title}', path: 'Parcours', assess: 'Évaluation et révision',
      exam: 'Examen final', answers: 'Corrigé', cards: 'Cartes mémoire', glossary: 'Glossaire', tools: 'Outils',
      best: 'meilleur {n}', progress: 'Progression', menu: 'Afficher le menu', dark: 'Basculer le mode sombre', reset: 'Réinitialiser la progression', language: 'Langue',
      resetConfirm: 'Réinitialiser toute la progression et les scores ?', pageTitle: '{title} — cours interactif',
      start: 'Commencer le parcours', jump: 'Aller à l’examen', how: 'Comment utiliser ce cours',
      howStats: '{n} modules · environ <b>{min} minutes</b> de lecture et de quiz.', background: 'Prérequis :',
      step1: '<b>Lisez dans l’ordre</b> — chaque parcours s’appuie sur le précédent.',
      step2: 'Faites le quiz de chaque module <b>avant</b> de regarder le corrigé ; recommencez jusqu’à 100 %.',
      step3: 'Utilisez les <b>labs</b> pour tout casser vous-même ; terminez par l’<b>examen final</b>.',
      fast: 'Peu de temps ? <i>Parcours rapide :</i> {x}', lessonsRead: 'Leçons lues', quizzes100: 'Quiz à 100 %',
      min: '{n} min', questions: '{n} questions', toolsHead: 'Labs, outils et révision',
      module: 'Module {n}', minRead: '{n} min de lecture', quizQuestions: '{n} questions de quiz', completed: 'terminé',
      objectives: 'Après ce module, vous saurez…', markRead: 'Marquer la leçon comme terminée', unmark: '✓ Terminé — cliquer pour annuler',
      checkHead: 'Vérifiez votre compréhension',
      checkLead: 'Répondez, puis cliquez sur « Vérifier » pour un retour immédiat avec l’explication et la source. Tout est aussi listé dans le <a href="#/answers">corrigé</a>.',
      takeExam: 'Passer l’examen final →',
      assessment: 'Évaluation',
      examLead: '{n} questions tirées au hasard, réparties entre les modules, parmi les {pool} questions de quiz ; options mélangées. Aucun retour avant de valider. Meilleur score : <b>{best}</b>. Tentatives : {tries}.',
      submit: 'Valider l’examen', unanswered: 'Sans réponse', yourResult: 'Votre résultat',
      excellent: 'Excellent — {mastered}.', solid: 'Solide. Relisez les modules des questions manquées.',
      keepGoing: 'Continuez — revoyez les leçons signalées en rouge et réessayez.', again: 'Nouvelle tentative',
      revision: 'Révision', answersLead: 'Chaque question de quiz avec sa bonne réponse et le raisonnement. Pour réviser ou vous vérifier après un quiz de module.',
      reference: 'Référence', terms: '{n} termes utilisés dans le cours.', filter: 'Filtrer les termes…', term: 'Terme', meaning: 'Sens', moduleCol: 'Module',
      cardsLead: 'Cliquez sur la carte (ou Espace) pour la retourner. ← → pour naviguer.', allModules: 'Tous les modules', shuffle: 'Mélanger',
      cardAria: 'Carte mémoire : Entrée ou Espace pour retourner', prev: '← Préc.', next: 'Suiv. →',
      searchEyebrow: 'Recherche', results: '{n} résultat(s)', chipQuiz: 'quiz', chipCard: 'carte',
      qMulti: 'plusieurs réponses possibles', check: 'Vérifier', show: 'Voir la réponse', pick: 'Choisissez d’abord une réponse.',
      revealed: 'Réponse affichée', correct: 'Correct', notQuite: 'Pas tout à fait', answer: 'Réponse : {x}.', source: 'Source :',
      result: 'Résultat', perfect: 'Parfait — ce module est maîtrisé.', review: 'Relisez les explications ci-dessus, puis recommencez pour un sans-faute.', retry: 'Refaire le quiz',
      copy: 'copier', copied: 'copié'
    }
  };
  SITE.ui = UI; // add or override: SITE.ui.es = { ... } (missing keys fall back to English)
  SITE.lang = 'en';
  const t = (key, vars) => String((UI[SITE.lang] && UI[SITE.lang][key]) ?? UI.en[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k]) ?? '');
  SITE.t = t;
  const FLAGS = { en: '🇬🇧', fr: '🇫🇷', es: '🇪🇸', de: '🇩🇪', it: '🇮🇹', pt: '🇵🇹', nl: '🇳🇱', ar: '🇸🇦', zh: '🇨🇳', ja: '🇯🇵', ko: '🇰🇷' };
  let BASE = null; // pristine copy of the source-language content, taken at start
  const langs = () => [BASE.lang, ...Object.keys(SITE.i18n).filter((c) => c !== BASE.lang)];
  // Rebuild config, modules, pages and glossary in `code` from the pristine source plus SITE.i18n[code].strings.
  // Keys: config.<name> · track:<track> · <id>.title|short|summary|obj.<i> · <id>.s.<sid>.title|html|search ·
  // <id>.q.<i>.q|why · <id>.q.<i>.o.<j> · <id>.f.<i>.0|1 · page:<id>.title|short|summary · term:<term>|term:<term>.def
  function localize(code) {
    const S = code === BASE.lang ? {} : (SITE.i18n[code] && SITE.i18n[code].strings) || {};
    const g = (k, v) => S[k] ?? v;
    SITE.lang = code;
    document.documentElement.lang = code;
    Object.keys(SITE.config).forEach((k) => delete SITE.config[k]);
    Object.assign(SITE.config, BASE.config);
    ['title', 'short', 'heroTitle', 'intro', 'background', 'fastTrack', 'mastered'].forEach((k) => { if (BASE.config[k]) SITE.config[k] = g('config.' + k, BASE.config[k]); });
    SITE.config.eyebrow = BASE.config.eyebrow === UI.en.eyebrow ? t('eyebrow') : g('config.eyebrow', BASE.config.eyebrow);
    SITE.items.length = 0;
    BASE.items.forEach((m) => {
      if (m.kind === 'p') { SITE.items.push({ ...m, title: g(`page:${m.id}.title`, m.title), short: g(`page:${m.id}.short`, m.short), summary: g(`page:${m.id}.summary`, m.summary) }); return; }
      const id = m.id;
      SITE.items.push({
        ...m, track: g('track:' + m.track, m.track), title: g(id + '.title', m.title), short: g(id + '.short', m.short), summary: g(id + '.summary', m.summary),
        objectives: (m.objectives || []).map((o, i) => g(`${id}.obj.${i}`, o)),
        sections: m.sections.map((x) => ({ ...x, title: g(`${id}.s.${x.id}.title`, x.title), html: typeof x.html === 'string' ? g(`${id}.s.${x.id}.html`, x.html) : x.html, search: x.search ? g(`${id}.s.${x.id}.search`, x.search) : x.search })),
        quiz: m.quiz.map((q, i) => ({ ...q, q: g(`${id}.q.${i}.q`, q.q), options: q.options.map((o, j) => g(`${id}.q.${i}.o.${j}`, o)), answer: q.answer.slice(), why: g(`${id}.q.${i}.why`, q.why) })),
        flash: m.flash.map((f, i) => [g(`${id}.f.${i}.0`, f[0]), g(`${id}.f.${i}.1`, f[1])])
      });
    });
    SITE.glossary.length = 0;
    BASE.glossary.forEach((x) => SITE.glossary.push({ ...x, term: g('term:' + x.term, x.term), def: g(`term:${x.term}.def`, x.def) }));
    balance();
    document.title = t('pageTitle', { title: SITE.config.title });
  }
  const groupName = (n) => (n === 'Tools' ? t('tools') : n);

  /* ---------- progress ---------- */
  const KEY = () => SITE.config.storageKey;
  let P = { read: {}, quiz: {}, exam: { best: 0, attempts: 0 }, theme: null, lang: null };
  const load = () => { try { P = Object.assign(P, JSON.parse(localStorage.getItem(KEY()) || '{}')); } catch (e) {} }; // called from start(): the key is only known once index.html has set SITE.config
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
    div.innerHTML = `<div class="qh"><span class="qn">Q${idx + 1}.</span>${q.q}${isMulti(q) ? ` <span class="chip blue">${t('qMulti')}</span>` : ''}${opts.modTag ? ` <span class="chip">${esc(opts.modTag)}</span>` : ''}</div>
      ${order.map((oi, pos) => `<label class="opt" data-oi="${oi}"><input type="${isMulti(q) ? 'checkbox' : 'radio'}" name="q${opts.uid}_${idx}"><span class="ans-letter">${L[pos]}</span><span>${q.options[oi]}</span></label>`).join('')}
      <div class="acts" aria-live="polite">${opts.exam ? '' : `<button class="btn chk">${t('check')}</button><button class="btn alt rev">${t('show')}</button>`}<span class="verdict"></span></div>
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
    if (!reveal && div._sel.size === 0) { $('.verdict', div).textContent = t('pick'); return null; }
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
    v.textContent = reveal ? t('revealed') : ok ? t('correct') : t('notQuite');
    const letters = div._order.map((oi, pos) => (cs.has(oi) ? L[pos] : null)).filter(Boolean).join(', ');
    const w = $('.why', div);
    w.innerHTML = `<b>${t('answer', { x: letters })}</b> ${q.why || ''}${q.ref ? `<div class="ref">${t('source')} <code>${esc(q.ref)}</code></div>` : ''}`;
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
      sum.innerHTML = `<div class="eyebrow">${t('result')}</div><div class="score">${right} / ${divs.length}</div><p>${right === divs.length ? t('perfect') : t('review')}</p><button class="btn alt retry">${t('retry')}</button>`;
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
    const C = SITE.config, fast = C.fastTrack ? `<li>${t('fast', { x: C.fastTrack })}</li>` : '';
    let h = `<div class="hero"><div class="eyebrow">${esc(C.eyebrow)}</div><h1>${C.heroTitle || esc(C.title)}</h1><p>${C.intro}</p>
      <p style="margin-top:18px"><a class="btn" href="#/m/${ms[0].id}">${t('start')}</a> &nbsp; <a class="btn alt" href="#/exam">${t('jump')}</a></p></div>
      <div class="card" style="margin-bottom:22px"><div class="eyebrow">${t('how')}</div><p style="margin:4px 0">${t('howStats', { n: ms.length, min: ms.reduce((a, m) => a + (m.minutes || 8), 0) })}${C.background ? ` <b>${t('background')}</b> ${C.background}` : ''}</p><ol style="margin:6px 0 0"><li>${t('step1')}</li><li>${t('step2')}</li><li>${t('step3')}</li>${fast}</ol></div>
      <div class="grid g3" style="margin-bottom:26px">
        <div class="card"><div class="eyebrow">${t('progress')}</div><div class="score">${o.pct}%</div><div class="pbar" style="width:100%"><i style="width:${o.pct}%"></i></div></div>
        <div class="card"><div class="eyebrow">${t('lessonsRead')}</div><div class="score">${o.read}<small style="font-size:18px;color:var(--muted)"> / ${o.total}</small></div></div>
        <div class="card"><div class="eyebrow">${t('quizzes100')}</div><div class="score">${o.quizzed}<small style="font-size:18px;color:var(--muted)"> / ${ms.filter((m) => m.quiz.length).length}</small></div></div></div>`;
    let n = 0;
    groups.forEach((g) => {
      h += `<h2>${esc(g)}</h2><div class="grid g2">`;
      ms.filter((m) => m.track === g).forEach((m) => {
        n++;
        h += `<a class="card pathcard ${isDone(m) ? 'done' : ''}" href="#/m/${m.id}"><span class="n">${isDone(m) ? '✓' : n}</span><div><h3>${esc(m.title)}</h3><p>${esc(m.summary || '')}</p><div class="meta" style="margin:8px 0 0"><span class="chip">${t('min', { n: m.minutes || 8 })}</span><span class="chip">${t('questions', { n: m.quiz.length })}</span>${P.quiz[m.id] ? `<span class="chip green">${t('best', { n: P.quiz[m.id].best + '/' + P.quiz[m.id].total })}</span>` : ''}</div></div></a>`;
      });
      h += '</div>';
    });
    const extras = SITE.items.filter((i) => i.kind === 'p' && i.group === 'Tools');
    h += `<h2>${t('toolsHead')}</h2><div class="grid g2">` + extras.map((p) => `<a class="card pathcard" href="#/p/${p.id}"><span class="n">${p.icon || '◆'}</span><div><h3>${esc(p.title)}</h3><p>${esc(p.summary || '')}</p></div></a>`).join('') + '</div>';
    view().innerHTML = h;
  }

  function lessonView(m) {
    const idx = lessons().indexOf(m), prev = lessons()[idx - 1], next = lessons()[idx + 1];
    let h = `<div class="eyebrow">${esc(m.track)} · ${t('module', { n: idx + 1 })}</div><h1>${esc(m.title)}</h1><p class="lead">${m.summary || ''}</p>
      <div class="meta"><span class="chip blue">${t('minRead', { n: m.minutes || 8 })}</span><span class="chip">${t('quizQuestions', { n: m.quiz.length })}</span>${isDone(m) ? `<span class="chip green">${t('completed')}</span>` : ''}</div>`;
    if (m.objectives && m.objectives.length) h += `<div class="objectives"><h3>${t('objectives')}</h3><ul>${m.objectives.map((o) => `<li>${o}</li>`).join('')}</ul></div>`;
    m.sections.forEach((s) => (h += `<section id="s-${s.id}"><h2>${s.title}</h2>${typeof s.html === 'function' ? '<div class="dyn"></div>' : s.html}</section>`));
    h += `<div style="margin-top:30px"><button class="btn ${isDone(m) ? 'alt' : ''}" id="markread">${isDone(m) ? t('unmark') : t('markRead')}</button></div>`;
    if (m.quiz.length) h += `<h2 id="quiz">${t('checkHead')}</h2><p class="lead" style="font-size:16px">${t('checkLead')}</p><div id="qhost"></div>`;
    h += `<div class="pager"><div>${prev ? `<a class="btn alt" href="#/m/${prev.id}">← ${esc(prev.title)}</a>` : ''}</div><div>${next ? `<a class="btn" href="#/m/${next.id}">${esc(next.title)} →</a>` : `<a class="btn" href="#/exam">${t('takeExam')}</a>`}</div></div>`;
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
    view().innerHTML = `<div class="eyebrow">${t('assessment')}</div><h1>${t('exam')}</h1><p class="lead">${t('examLead', { n: N, pool: pool.length, best: P.exam.best || 0, tries: P.exam.attempts || 0 })}</p><div id="exh"></div>`;
    const start = () => {
      const picks = evenDraw();
      const host = $('#exh'); host.innerHTML = '';
      const divs = picks.map((p, i) => { const d = renderQuestion(p.q, i, { exam: true, shuffleOpts: true, uid: ++uid, modTag: p.mod }); host.appendChild(d); return d; });
      const sub = document.createElement('button'); sub.className = 'btn'; sub.textContent = t('submit'); host.appendChild(sub);
      sub.onclick = () => {
        let right = 0;
        divs.forEach((d, i) => {
          if (d._sel.size === 0) { grade(d, picks[i].q, {}, true); $('.verdict', d).textContent = t('unanswered'); }
          else if (grade(d, picks[i].q, {}, false) === true) right++;
        });
        P.exam.attempts = (P.exam.attempts || 0) + 1; P.exam.best = Math.max(P.exam.best || 0, right); P.exam.lastTotal = N; save();
        sub.remove();
        const r = document.createElement('div'); r.className = 'card'; const pct = Math.round((right / N) * 100);
        r.innerHTML = `<div class="eyebrow">${t('yourResult')}</div><div class="score">${right} / ${N} <small style="font-size:20px;color:var(--muted)">(${pct}%)</small></div><p>${pct >= 90 ? t('excellent', { mastered: SITE.config.mastered }) : pct >= 70 ? t('solid') : t('keepGoing')}</p><button class="btn" id="again">${t('again')}</button>`;
        host.prepend(r); window.scrollTo({ top: 0, behavior: 'smooth' });
        $('#again').onclick = () => examView();
      };
    };
    start();
  }

  function answersView() {
    let h = `<div class="eyebrow">${t('revision')}</div><h1>${t('answers')}</h1><p class="lead">${t('answersLead')}</p>`;
    lessons().forEach((m) => {
      if (!m.quiz.length) return;
      h += `<h2>${esc(m.title)}</h2>`;
      m.quiz.forEach((q, i) => {
        h += `<details><summary>Q${i + 1}. ${q.q}</summary><div style="margin-top:8px">${q.options.map((o, k) => `<div class="opt ${q.answer.includes(k) ? 'ok' : ''}" style="cursor:default"><span class="ans-letter">${L[k]}</span><span>${o}</span></div>`).join('')}<div class="why show"><b>${t('answer', { x: q.answer.map((k) => L[k]).join(', ') })}</b> ${q.why || ''}${q.ref ? `<div class="ref">${t('source')} <code>${esc(q.ref)}</code></div>` : ''}</div></div></details>`;
      });
    });
    view().innerHTML = h;
  }

  function glossaryView() {
    view().innerHTML = `<div class="eyebrow">${t('reference')}</div><h1>${t('glossary')}</h1><p class="lead">${t('terms', { n: SITE.glossary.length })}</p><input id="gf" type="text" placeholder="${esc(t('filter'))}" style="width:100%;margin-bottom:12px"><table><thead><tr><th style="width:24%">${t('term')}</th><th>${t('meaning')}</th><th style="width:15%">${t('moduleCol')}</th></tr></thead><tbody id="gb"></tbody></table>`;
    const draw = (f = '') => {
      const rows = SITE.glossary.slice().sort((a, b) => a.term.localeCompare(b.term)).filter((g) => (g.term + ' ' + strip(g.def)).toLowerCase().includes(f.toLowerCase()));
      $('#gb').innerHTML = rows.map((g) => { const m = lessons().find((x) => x.id === g.mod); return `<tr><td><b>${g.term}</b></td><td>${g.def}</td><td>${m ? `<a href="#/m/${m.id}">${esc(m.title.split(' ').slice(0, 3).join(' '))}…</a>` : ''}</td></tr>`; }).join('');
    };
    draw(); $('#gf').oninput = (e) => draw(e.target.value);
  }

  function cardsView() {
    const ms = lessons().filter((m) => m.flash.length);
    view().innerHTML = `<div class="eyebrow">${t('revision')}</div><h1>${t('cards')}</h1><p class="lead">${t('cardsLead')}</p><select id="fd"><option value="all">${t('allModules')}</option>${ms.map((m) => `<option value="${m.id}">${esc(m.title)}</option>`).join('')}</select> <button class="btn alt" id="fs">${t('shuffle')}</button><div class="flash" id="fc" role="button" tabindex="0" aria-label="${esc(t('cardAria'))}"><div class="in"><div class="f"></div><div class="b"></div></div></div><div class="meta" style="justify-content:space-between"><button class="btn alt" id="fp">${t('prev')}</button><span id="fn" class="chip"></span><button class="btn" id="fx">${t('next')}</button></div>`;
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
      const parts = [{ t: it.title, a: '' }].concat((it.sections || []).map((s) => ({ t: s.title + ' ' + (typeof s.html === 'string' ? strip(s.html) : strip(s.search || '')), a: '' })), (it.quiz || []).map((x) => ({ t: strip(x.q) + ' ' + strip(x.options.join(' ')) + ' ' + strip(x.why || ''), a: t('chipQuiz') })), (it.flash || []).map((f) => ({ t: strip(f[0]) + ' ' + strip(f[1]), a: t('chipCard') })));
      parts.forEach((p) => { const i = p.t.toLowerCase().indexOf(q); if (q && i >= 0) hits.push({ it, href, snip: p.t.slice(Math.max(0, i - 60), i + 140), q: p.a }); });
    });
    SITE.glossary.forEach((g) => { if (q && (g.term + ' ' + strip(g.def)).toLowerCase().includes(q)) hits.push({ it: { title: t('glossary') }, href: '#/glossary', snip: g.term + ' — ' + strip(g.def).slice(0, 160) }); });
    view().innerHTML = `<div class="eyebrow">${t('searchEyebrow')}</div><h1>“${esc(q)}”</h1><p class="lead">${t('results', { n: hits.length })}</p>` + hits.slice(0, 40).map((h) => `<a class="card" style="display:block;margin:10px 0;text-decoration:none;color:inherit" href="${h.href}"><b>${esc(h.it.title)}</b> ${h.q ? `<span class="chip">${h.q}</span>` : ''}<div class="ref" style="font-size:14px">…${esc(h.snip)}…</div></a>`).join('');
  }

  /* ---------- shell ---------- */
  function sideView() {
    const groups = []; SITE.items.forEach((i) => { const g = i.kind === 'm' ? i.track : (i.group || 'Tools'); if (!groups.includes(g)) groups.push(g); });
    const cur = location.hash;
    let h = `<div class="logo" onclick="location.hash='#/'"><b>${SITE.config.short}</b><span>${esc(t('courseSuffix', { title: SITE.config.title }))}</span></div><input id="search" type="text" placeholder="${esc(t('search'))}" aria-label="${esc(t('search'))}" value="">`;
    h += `<nav class="nav" aria-label="Course"><a href="#/" class="${cur === '' || cur === '#/' ? 'on' : ''}"><span class="dot">⌂</span>${t('path')}</a>`;
    groups.forEach((g) => {
      h += `<div class="grp">${esc(groupName(g))}</div>`;
      SITE.items.filter((i) => (i.kind === 'm' ? i.track : i.group || 'Tools') === g).forEach((i) => {
        const href = i.kind === 'm' ? `#/m/${i.id}` : `#/p/${i.id}`;
        const q = i.kind === 'm' && P.quiz[i.id];
        h += `<a href="${href}" class="${cur.startsWith(href) ? 'on' : ''} ${i.kind === 'm' && isDone(i) ? 'done' : ''}"><span class="dot">${i.kind === 'm' ? (isDone(i) ? '✓' : '') : i.icon || '◆'}</span>${esc(i.short || i.title)}${q ? `<span class="sc">${q.best}/${q.total}</span>` : ''}</a>`;
      });
    });
    h += `<div class="grp">${esc(t('assess'))}</div><a href="#/exam" class="${cur === '#/exam' ? 'on' : ''}"><span class="dot">★</span>${t('exam')}${P.exam.best ? `<span class="sc">${t('best', { n: P.exam.best })}</span>` : ''}</a><a href="#/answers" class="${cur === '#/answers' ? 'on' : ''}"><span class="dot">✔</span>${t('answers')}</a><a href="#/cards" class="${cur === '#/cards' ? 'on' : ''}"><span class="dot">▤</span>${t('cards')}</a><a href="#/glossary" class="${cur === '#/glossary' ? 'on' : ''}"><span class="dot">Aa</span>${t('glossary')}</a></nav>`;
    $('#side').innerHTML = h;
    const s = $('#search');
    s.onkeydown = (e) => { if (e.key === 'Enter' && s.value.trim()) location.hash = '#/search/' + encodeURIComponent(s.value.trim()); };
  }
  // Deck-style header strip and footer: tracks as chapters, a progress track, the current track and module counter.
  function topbar() {
    const o = overall(), ms = lessons(), parts = (location.hash || '#/').split('/');
    const mod = parts[1] === 'm' ? ms.find((x) => x.id === parts[2]) : null;
    const page = parts[1] === 'p' ? SITE.items.find((x) => x.kind === 'p' && x.id === parts[2]) : null;
    const tracks = [...new Set(ms.map((m) => m.track))];
    $('#chap').innerHTML = tracks.length > 1 ? tracks.map((g) => `<a href="#/m/${ms.find((m) => m.track === g).id}"${mod && mod.track === g ? ' aria-current="true"' : ''}>${esc(g)}</a>`).join('') : '';
    $('#tbar').style.width = o.pct + '%';
    $('#fprog').textContent = t('progress') + ' ' + o.pct + '%';
    const named = { exam: 'exam', answers: 'answers', cards: 'cards', glossary: 'glossary', search: 'searchEyebrow' };
    $('#fchap').textContent = mod ? mod.track : named[parts[1]] ? t(named[parts[1]]) : page ? page.title : t('path');
    $('#fpage').innerHTML = mod ? `${String(ms.indexOf(mod) + 1).padStart(2, '0')}<span>/ ${ms.length}</span>` : '';
  }

  function render() {
    const h = location.hash || '#/', parts = h.split('/');
    sideView(); topbar();
    const route = parts[1] || '';
    if (route === 'm') { const m = lessons().find((x) => x.id === parts[2]); m ? lessonView(m) : homeView(); }
    else if (route === 'p') { const p = SITE.items.find((x) => x.kind === 'p' && x.id === parts[2]); if (p) { view().innerHTML = `<div class="eyebrow">${esc(groupName(p.group || 'Tools'))}</div><h1>${esc(p.title)}</h1><p class="lead">${p.summary || ''}</p><div id="pp"></div>`; p.render($('#pp')); } else homeView(); }
    else if (route === 'exam') examView();
    else if (route === 'answers') answersView();
    else if (route === 'glossary') glossaryView();
    else if (route === 'cards') cardsView();
    else if (route === 'search') searchView(parts.slice(2).join('/'));
    else homeView();
    $$('pre', view()).forEach((pre) => { const b = document.createElement('button'); b.className = 'copy'; b.textContent = t('copy'); b.onclick = () => { navigator.clipboard && navigator.clipboard.writeText(pre.innerText.replace(/^copy\n?/, '')); b.textContent = t('copied'); setTimeout(() => (b.textContent = t('copy')), 1200); }; pre.appendChild(b); });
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
  function chrome() {
    const picker = langs().length > 1 ? `<select id="lang" class="lang-switch" title="${esc(t('language'))}" aria-label="${esc(t('language'))}">${langs().map((c) => `<option value="${c}" lang="${c}">${FLAGS[c] || c.toUpperCase()}</option>`).join('')}</select>` : '';
    $('#topbar').innerHTML = `<button class="iconbtn" id="menu" aria-label="${esc(t('menu'))}">☰</button><nav class="chapters" id="chap" aria-label="${esc(t('chapters'))}"></nav><span class="grow"></span>${picker}<button class="iconbtn" id="theme" title="${esc(t('dark'))}" aria-label="${esc(t('dark'))}">◐</button><button class="iconbtn" id="reset" title="${esc(t('reset'))}" aria-label="${esc(t('reset'))}">⟲</button>`;
    $('#foot').innerHTML = '<i class="track"><b id="tbar"></b></i><span id="fprog"></span><span class="chapter" id="fchap"></span><span class="page" id="fpage"></span>';
    $('#menu').onclick = () => $('#side').classList.toggle('open');
    $('#theme').onclick = () => { const d = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = d; P.theme = d; save(); };
    $('#reset').onclick = () => { if (confirm(t('resetConfirm'))) { P = { read: {}, quiz: {}, exam: { best: 0, attempts: 0 }, theme: P.theme, lang: P.lang }; save(); render(); } };
    if ($('#lang')) { $('#lang').value = SITE.lang; $('#lang').onchange = (e) => { P.lang = e.target.value; save(); localize(P.lang); chrome(); render(); }; }
  }
  SITE.start = function () {
    load();
    // Snapshot the source-language content once; localize() rebuilds the live copy from it.
    BASE = { lang: SITE.config.lang || 'en', config: Object.assign({}, SITE.config), items: SITE.items.slice(), glossary: SITE.glossary.slice() };
    localize(P.lang && langs().includes(P.lang) ? P.lang : BASE.lang);
    document.documentElement.dataset.theme = P.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    document.body.innerHTML = `<div id="app"><aside id="side" aria-label="Navigation"></aside><div id="main"><div id="topbar"></div><div id="content"></div><footer id="foot"></footer></div></div>`;
    chrome();
    window.addEventListener('hashchange', render);
    window.addEventListener('keydown', (e) => { if (window._cardKeys) window._cardKeys(e); });
    render();
  };
  window.addEventListener('DOMContentLoaded', () => setTimeout(() => SITE.start(), 0));
})();
