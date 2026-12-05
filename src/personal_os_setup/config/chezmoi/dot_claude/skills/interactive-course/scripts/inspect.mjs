// Load a course's content files against a stub SITE and print what they register as JSON.
// Usage: node inspect.mjs <course-dir>   (used by course.py check / shots / deck; needs only Node)
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(process.argv[2] || '.');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const errors = [];
const SITE = { items: [], glossary: [], config: {}, seqCalls: [], i18n: {}, ui: {} };
// Translation files are siblings of the content files (m01-x.fr.js); their strings merge per language.
SITE.translate = (code, data) => {
  const entry = (SITE.i18n[code] = SITE.i18n[code] || { strings: {}, _source: {} });
  Object.assign(entry.strings, data.strings || {});
  Object.assign(entry._source, data._source || {});
};
SITE.add = (m) => SITE.items.push(Object.assign({ kind: 'm', sections: [], quiz: [], flash: [] }, m, { _file: SITE.__file }));
SITE.page = (p) => SITE.items.push(Object.assign({ kind: 'p' }, p, { _file: SITE.__file }));
SITE.term = (term, def, mod) => SITE.glossary.push({ term, def, mod, file: SITE.__file });
SITE.seq = (actors, steps) => { SITE.seqCalls.push({ actors, steps }); return ''; };
SITE.flow = (nodes) => { SITE.seqCalls.push({ flow: nodes }); return ''; };
SITE.stepper = SITE.interleave = SITE.animate = () => {};
SITE.rng = () => () => 0.5;
SITE.esc = (s) => String(s);

const ctx = vm.createContext({ SITE, console, window: { addEventListener() {} }, document: { addEventListener() {} }, localStorage: {}, setTimeout, location: {}, matchMedia: () => ({}) });
ctx.window.SITE = SITE;

// Run inline config scripts and content files in index.html order; engine.js and labs.js are stubbed above.
const tags = [...html.matchAll(/<script(?:\s+src="([^"]+)")?\s*>([\s\S]*?)<\/script>/g)];
for (const [, src, inline] of tags) {
  let code, name;
  if (src) {
    if (/(^|\/)(engine|labs)\.js$/.test(src)) continue;
    const f = path.join(root, src);
    if (!fs.existsSync(f)) { errors.push(`missing script ${src}`); continue; }
    code = fs.readFileSync(f, 'utf8'); name = src;
  } else { code = inline; name = 'index.html (inline)'; }
  SITE.__file = src || '';
  try { vm.runInContext(code, ctx, { filename: name }); } catch (e) { errors.push(`${name}: ${e.message}`); }
}

const fakeEl = () => { const el = { set innerHTML(v) {}, get innerHTML() { return ''; }, appendChild() {}, querySelector: () => fakeEl(), querySelectorAll: () => [] }; return el; };
const modules = SITE.items.filter((i) => i.kind === 'm').map((m) => {
  SITE.seqCalls.length = 0;
  let afterOk = true;
  if (typeof m.after === 'function') { try { m.after(fakeEl()); } catch (e) { afterOk = false; errors.push(`${m.id}: after() threw: ${e.message}`); } }
  const diagrams = SITE.seqCalls.slice();
  return {
    id: m.id, file: m._file, track: m.track, title: m.title, short: m.short, summary: m.summary, minutes: m.minutes, objectives: m.objectives || [],
    sections: m.sections.map((s) => ({ id: s.id, title: s.title, html: typeof s.html === 'string' ? s.html : null, dynamic: typeof s.html === 'function', src: typeof s.html === 'function' ? String(s.html) : '', search: s.search || '' })),
    quiz: m.quiz, flash: m.flash, hasAfter: typeof m.after === 'function', afterOk, diagrams,
    afterSrc: typeof m.after === 'function' ? String(m.after) : ''
  };
});
const pages = SITE.items.filter((i) => i.kind === 'p').map((p) => ({ id: p.id, file: p._file, title: p.title, short: p.short, summary: p.summary, group: p.group, src: String(p.render || '') }));
process.stdout.write(JSON.stringify({ config: SITE.config, modules, pages, terms: SITE.glossary, i18n: SITE.i18n, errors }));
