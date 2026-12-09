#!/usr/bin/env python3
"""Scaffold, lint, screenshot and turn into slides an offline interactive course.

    course.py new   <dir> --title "Title" [--short T] [--slug my-course] [--example] [--lang en]
    course.py translate <dir> --to fr
    course.py check <dir> [--strict]
    course.py shots <dir> [--out DIR] [--browser PATH] [--width 1300] [--still 0.5]
    course.py deck  <dir> <module-id> <deck-dir> [--team NAME] [--lang fr]
    course.py serve <dir> [--port 8000]

Python standard library only. `check`, `shots` and `deck` read the real content through
`inspect.mjs`, so they need Node; without Node `check` falls back to a weaker regex lint.
`deck` and `shots` reuse the sibling `html-output` skill (deck starter, browser discovery).
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
TEMPLATE = SKILL / "assets" / "course-template"
EXAMPLE = SKILL / "assets" / "example-content"
HTML_OUTPUT = SKILL.parent / "html-output" / "scripts"
LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
CONFIG_TEXT = ("title", "short", "eyebrow", "heroTitle", "intro", "background", "fastTrack", "mastered")


# ---------------------------------------------------------------- shared helpers
def inspect_course(root: Path) -> dict | None:
    """Return what the content files register (via inspect.mjs), or None without Node."""
    node = shutil.which("node")
    if not node:
        return None
    r = subprocess.run([node, str(HERE / "inspect.mjs"), str(root)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"inspect failed:\n{r.stderr.strip()}")
    return json.loads(r.stdout)


def text_of(fragment: str) -> str:
    """Strip tags and entities from an HTML fragment."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


# ---------------------------------------------------------------- new
def new(args: argparse.Namespace) -> int:
    """Copy the template (optionally overlaid with the example course) and set the title."""
    dest = Path(args.dir)
    if dest.exists():
        print(f"error: {dest} already exists", file=sys.stderr)
        return 1
    shutil.copytree(TEMPLATE, dest)
    if args.example:
        shutil.copytree(EXAMPLE, dest, dirs_exist_ok=True)
    slug = args.slug or re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-")
    short = args.short or args.title[:1].upper()
    index = dest / "index.html"
    text = index.read_text(encoding="utf-8")
    text = text.replace("<title>Course</title>", f"<title>{html.escape(args.title)}</title>")
    text = text.replace("heroTitle: 'Understand<br>the topic'", f"heroTitle: {html.escape(args.title)!r}")
    text = text.replace("title: 'Course title', short: 'C', storageKey: 'my-course-v1'",
                        f"title: {args.title!r}, short: {short!r}, storageKey: '{slug}-v1'")
    if not LANGUAGE_CODE.match(args.lang):
        print("error: --lang must be a language code such as en, fr or pt-BR", file=sys.stderr)
        return 1
    text = text.replace('<html lang="en">', f'<html lang="{args.lang}">', 1)
    text = text.replace("lang: 'en',", f"lang: '{args.lang}',", 1)
    index.write_text(text, encoding="utf-8")
    print(f"created {dest}; edit the config in index.html, replace the sample modules, then: course.py check {dest}")
    return 0


# ---------------------------------------------------------------- check
LAB_HINTS = ("SITE.interleave", "SITE.stepper", "SITE.animate", "SITE.lab")
VISUAL_HINTS = ("<svg", "<img", 'class="steps"', 'class="layers"', "<figure")


def _regex_check(root: Path, html_text: str, fails: list[str]) -> int:
    """Weak fallback when Node is missing: the quiz objects must sit one per line."""
    n_q = 0
    for f in sorted((root / "content").glob("m*.js")):
        if TRANSLATION_FILE.match(f.name):
            continue
        src = f.read_text(encoding="utf-8")
        if f"content/{f.name}" not in html_text:
            fails.append(f"{f.name} is not listed in index.html")
        for key in ("id:", "track:", "title:", "summary:", "objectives:", "quiz:", "flash:"):
            if key not in src:
                fails.append(f"{f.name}: missing `{key}`")
        for m in re.finditer(r"^\s*\{ q: .*\}\s*,?\s*$", src, re.M):
            n_q += 1
            blk = m.group(0)
            ans = re.search(r"answer:\s*\[([\d,\s]*)\]", blk)
            opts = re.search(r"options:\s*\[(.*?)\],\s*answer", blk, re.S)
            if not ans or not opts:
                fails.append(f"{f.name}: question without options/answer: {blk.strip()[:60]}")
                continue
            n_opt = len(re.findall(r"(?<!\\)'(?:[^'\\]|\\.)*'", opts.group(1)))
            idx = [int(x) for x in ans.group(1).split(",") if x.strip()]
            if not idx or max(idx) >= n_opt:
                fails.append(f"{f.name}: answer index out of range: {blk.strip()[:60]}")
            if "why:" not in blk:
                fails.append(f"{f.name}: question without `why`: {blk.strip()[:60]}")
    return n_q


def check(args: argparse.Namespace) -> int:
    """Lint the course. FAIL = structural problem; WARN = teaching-quality rule (FAIL with --strict)."""
    root = Path(args.dir)
    index = root / "index.html"
    if not index.is_file():
        print(f"error: {index} missing", file=sys.stderr)
        return 1
    html_text = index.read_text(encoding="utf-8")
    fails: list[str] = []
    warns: list[str] = []
    for rel in re.findall(r'<script src="([^"]+)"', html_text):
        if not (root / rel).is_file():
            fails.append(f"index.html references missing file {rel}")
    node = shutil.which("node")
    for js in sorted(root.rglob("*.js")):
        if node:
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
            if r.returncode:
                fails.append(f"{js.relative_to(root)}: syntax error\n{r.stderr.strip()}")
    listed = set(re.findall(r'src="(content/[^"]+)"', html_text))
    for f in sorted((root / "content").glob("*.js")):
        if f"content/{f.name}" not in listed:
            fails.append(f"{f.name} is not listed in index.html (it never loads)")

    data = None if fails else inspect_course(root)
    if data is None:
        n_q = _regex_check(root, html_text, fails)
        warns.append("Node not found (or syntax errors above): only the basic lint ran, quality rules skipped")
        n_mod = len([f for f in (root / "content").glob("m*.js") if not TRANSLATION_FILE.match(f.name)])
    else:
        fails += data["errors"]
        mods = data["modules"]
        n_mod, n_q = len(mods), sum(len(m["quiz"]) for m in mods)
        ids = [m["id"] for m in mods] + [p["id"] for p in data["pages"]]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            fails.append(f"duplicate id {dup!r}")
        if not mods:
            fails.append("no module registered with SITE.add")
        for key in ("title", "storageKey"):
            if not data["config"].get(key):
                fails.append(f"SITE.config.{key} is empty")
        if data["config"].get("storageKey") in ("my-course-v1", "course-v1"):
            warns.append("SITE.config.storageKey is still a template default: two courses would share progress")
        mod_ids = {m["id"] for m in mods}
        terms_by_mod: dict[str, int] = {}
        for t in data["terms"]:
            if t["mod"] not in mod_ids:
                fails.append(f"glossary term {t['term']!r} points to unknown module {t['mod']!r}")
            terms_by_mod[t["mod"]] = terms_by_mod.get(t["mod"], 0) + 1
        for m in mods:
            mid = m["id"]
            for key in ("track", "title", "summary"):
                if not m.get(key):
                    fails.append(f"{mid}: missing {key}")
            if not m["sections"]:
                fails.append(f"{mid}: no sections")
            seen_q: set[str] = set()
            for i, q in enumerate(m["quiz"], 1):
                tag = f"{mid} Q{i}"
                opts, ans = q.get("options") or [], q.get("answer") or []
                if len(opts) < 2:
                    fails.append(f"{tag}: needs at least 2 options")
                if not ans or any((not isinstance(a, int)) or a < 0 or a >= len(opts) for a in ans):
                    fails.append(f"{tag}: answer index out of range")
                if not q.get("why"):
                    fails.append(f"{tag}: missing `why`")
                if len(set(map(str, opts))) != len(opts):
                    fails.append(f"{tag}: duplicate options")
                if q["q"] in seen_q:
                    fails.append(f"{tag}: duplicate question text")
                seen_q.add(q["q"])
                if not q.get("ref"):
                    warns.append(f"{tag}: no `ref` (every answer should be traceable to a source)")
            n = len(m["quiz"])
            capstone = "capstone" in (m["track"] + m["title"]).lower()
            if not capstone and not 6 <= n <= 10:
                warns.append(f"{mid}: {n} quiz questions (aim for 6-10)")
            if n >= 6 and not any(len(q.get("answer") or []) > 1 for q in m["quiz"]):
                warns.append(f"{mid}: no multi-select question")
            if not 3 <= len(m["objectives"]) <= 5:
                warns.append(f"{mid}: {len(m['objectives'])} objectives (aim for 3-5)")
            if len(m.get("summary") or "") > 240:
                warns.append(f"{mid}: summary is longer than 240 characters")
            has_lab = any(s["dynamic"] and any(h in s["src"] for h in LAB_HINTS) for s in m["sections"])
            has_visual = bool(m["diagrams"]) or any(
                s["html"] and any(h in s["html"] for h in VISUAL_HINTS) for s in m["sections"]) or has_lab
            if not has_visual and not capstone:
                warns.append(f"{mid}: no lab, diagram or steps list (a module of only prose and tables teaches less)")
            if not m["flash"]:
                warns.append(f"{mid}: no flashcards")
            if not terms_by_mod.get(mid):
                warns.append(f"{mid}: defines no glossary term (SITE.term)")
        if sum(len(m["quiz"]) for m in mods) < 8 and mods:
            warns.append("fewer than 8 quiz questions in total: the final exam will be trivial")
    if data is not None:
        _check_languages(root, data, fails, warns)
    for p in fails:
        print("FAIL", p)
    for p in warns:
        print("WARN", p)
    print(f"{n_mod} module(s), {n_q} quiz question(s), {len(fails)} failure(s), {len(warns)} warning(s)")
    return 1 if fails or (args.strict and warns) else 0


# ---------------------------------------------------------------- languages
SITE_FILE = "_site"  # owner of the strings that belong to no content file: config and track names
TRANSLATION_FILE = re.compile(r"^(?P<stem>.+)\.(?P<code>[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)\.js$")


def stem_of(file: str | None) -> str:
    """content/m01-x.js -> m01-x (the name a sibling translation file is built from)."""
    return Path(file).stem if file else SITE_FILE


def collect(data: dict) -> list[tuple[str, str, str]]:
    """Every translatable string as (key, text, owner stem), under the keys engine.js `localize()` reads."""
    out: list[tuple[str, str, str]] = []

    def put(key: str, value, owner: str) -> None:
        if isinstance(value, str) and value.strip():
            out.append((key, value, owner))

    for name in CONFIG_TEXT:
        put(f"config.{name}", data["config"].get(name), SITE_FILE)
    owner_of = {m["id"]: stem_of(m.get("file")) for m in data["modules"]}
    for m in data["modules"]:
        i, own = m["id"], owner_of[m["id"]]
        put(f"track:{m['track']}", m["track"], SITE_FILE)
        for field in ("title", "short", "summary"):
            put(f"{i}.{field}", m.get(field), own)
        for n, text in enumerate(m["objectives"]):
            put(f"{i}.obj.{n}", text, own)
        for sec in m["sections"]:
            put(f"{i}.s.{sec['id']}.title", sec["title"], own)
            put(f"{i}.s.{sec['id']}.html", sec["html"], own)
            put(f"{i}.s.{sec['id']}.search", sec["search"], own)
        for n, q in enumerate(m["quiz"]):
            put(f"{i}.q.{n}.q", q["q"], own)
            for k, option in enumerate(q["options"]):
                put(f"{i}.q.{n}.o.{k}", option, own)
            put(f"{i}.q.{n}.why", q.get("why"), own)
        for n, (front, back) in enumerate(m["flash"]):
            put(f"{i}.f.{n}.0", front, own)
            put(f"{i}.f.{n}.1", back, own)
    for pg in data["pages"]:
        for field in ("title", "short", "summary"):
            put(f"page:{pg['id']}.{field}", pg.get(field), stem_of(pg.get("file")))
    for term in data["terms"]:
        own = stem_of(term.get("file")) if term.get("file") else owner_of.get(term["mod"], SITE_FILE)
        put(f"term:{term['term']}", term["term"], own)
        put(f"term:{term['term']}.def", term["def"], own)
    return out


def source_strings(data: dict) -> dict[str, str]:
    return {key: text for key, text, _ in collect(data)}


def localize_data(data: dict, code: str) -> dict:
    """Apply a language's strings to the inspected modules and terms (mirrors engine.js `localize()`)."""
    strings = (data["i18n"].get(code) or {}).get("strings", {})

    def g(key: str, value):
        return strings.get(key) or value

    out = json.loads(json.dumps(data))
    for m in out["modules"]:
        i = m["id"]
        m["track"] = g(f"track:{m['track']}", m["track"])
        for field in ("title", "short", "summary"):
            m[field] = g(f"{i}.{field}", m.get(field))
        m["objectives"] = [g(f"{i}.obj.{n}", o) for n, o in enumerate(m["objectives"])]
        for sec in m["sections"]:
            sec["title"] = g(f"{i}.s.{sec['id']}.title", sec["title"])
            if sec["html"] is not None:
                sec["html"] = g(f"{i}.s.{sec['id']}.html", sec["html"])
            sec["search"] = g(f"{i}.s.{sec['id']}.search", sec["search"])
        for n, q in enumerate(m["quiz"]):
            q["q"] = g(f"{i}.q.{n}.q", q["q"])
            q["options"] = [g(f"{i}.q.{n}.o.{k}", o) for k, o in enumerate(q["options"])]
            q["why"] = g(f"{i}.q.{n}.why", q.get("why"))
    for term in out["terms"]:
        key = f"term:{term['term']}"
        term["def"] = g(key + ".def", term["def"])
        term["term"] = g(key, term["term"])
    return out


def _check_languages(root: Path, data: dict, fails: list[str], warns: list[str]) -> None:
    """Translation files: registered, complete, filled in and not outdated."""
    content = root / "content"
    codes = set(data["i18n"])
    for f in sorted(content.glob("*.js")) if content.is_dir() else []:
        found = TRANSLATION_FILE.match(f.name)
        if found and found["code"] not in codes:
            fails.append(f"{f.name} does not call SITE.translate({found['code']!r}, ...)")
    if not codes:
        return
    source = source_strings(data)
    for code in sorted(codes):
        entry = data["i18n"][code]
        strings, was = entry.get("strings", {}), entry.get("_source", {})
        missing = sorted(set(source) - set(strings))
        if missing:
            warns.append(f"{code}: {len(missing)} keys missing, run course.py translate {root} --to {code} ({', '.join(missing[:3])})")
        empty = [k for k in source if k in strings and strings[k] is None]
        if empty:
            warns.append(f"{code}: {len(empty)} of {len(source)} strings untranslated (they show the source language)")
        stale = [k for k in source if strings.get(k) is not None and was.get(k) not in (None, source[k])]
        if stale:
            warns.append(f"{code}: source changed since translation for {len(stale)} strings ({', '.join(stale[:3])}); re-translate and run translate")
        unknown = sorted(set(strings) - set(source))
        if unknown:
            warns.append(f"{code}: {len(unknown)} keys match nothing in the course ({', '.join(unknown[:3])})")


def translate(args: argparse.Namespace) -> int:
    """Create or refresh content/<name>.<code>.js next to each content file; new keys are null, finished ones stay."""
    root = Path(args.dir).resolve()
    code = args.to
    if not LANGUAGE_CODE.match(code):
        print("error: --to must be a language code such as fr, es or pt-BR", file=sys.stderr)
        return 1
    data = inspect_course(root)
    if data is None:
        raise SystemExit("translate needs Node (to read the content)")
    if data["errors"]:
        raise SystemExit("fix content errors first (course.py check)")
    if code == (data["config"].get("lang") or "en"):
        raise SystemExit(f"{code} is the language the course is written in")
    items = collect(data)
    source = {key: text for key, text, _ in items}
    old = data["i18n"].get(code, {})
    old_strings, old_source = old.get("strings") or {}, old.get("_source") or {}
    changed = [k for k in source if old_strings.get(k) is not None and old_source.get(k) not in (None, source[k])]
    owners: dict[str, list[str]] = {}
    for key, _, owner in items:
        owners.setdefault(owner, []).append(key)
    index = root / "index.html"
    page = index.read_text(encoding="utf-8")
    written = 0
    for owner, keys in owners.items():
        strings = {k: old_strings.get(k) for k in keys}
        target = root / "content" / f"{owner}.{code}.js"
        body = json.dumps({"strings": strings, "_source": {k: source[k] for k in keys}}, ensure_ascii=False, indent=1)
        target.write_text(
            f"// Translation ({code}) of {owner}. Fill each null in \"strings\" (HTML allowed, keep tags and entities);\n"
            f"// \"_source\" shows the text to translate. A null falls back to the source language.\n"
            f"// Keep code, identifiers and refs as they are. Answers are positions: never reorder options.\n"
            f"SITE.translate({json.dumps(code)}, {body});\n", encoding="utf-8")
        tag = f'<script src="content/{owner}.{code}.js"></script>'
        if tag not in page:
            own_tag = re.search(rf'<script src="content/{re.escape(owner)}\.js"></script>', page)
            scripts = list(re.finditer(r'<script src="content/[^"]+"></script>', page))
            if not scripts:
                raise SystemExit("index.html lists no content script to place the language files after")
            end = own_tag.end() if own_tag else scripts[-1].end()
            page = page[:end] + "\n  " + tag + page[end:]
        written += 1
    index.write_text(page, encoding="utf-8")
    todo = sum(1 for k in source if old_strings.get(k) is None)
    print(f"wrote {written} file(s) content/*.{code}.js: {len(source)} strings, {todo} to translate, {len(changed)} changed at the source")
    if changed:
        print("changed at the source, review:", ", ".join(changed[:10]))
    return 0


# ---------------------------------------------------------------- shots
def _find_browser(explicit: str | None) -> str:
    """Reuse html-output's browser discovery (its macOS preference order); fall back to a short list."""
    mod_path = HTML_OUTPUT / "browser.py"
    if mod_path.is_file():
        spec = importlib.util.spec_from_file_location("html_output_browser", mod_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.find_browser(explicit)
    for name in filter(None, [explicit, os.environ.get("CHROME_BIN"), "chromium", "google-chrome", "chrome", "brave-browser"]):
        found = shutil.which(name) or (name if Path(name).is_file() else None)
        if found:
            return found
    raise SystemExit("No Chromium-based browser found: pass --browser or set CHROME_BIN")


def shots(args: argparse.Namespace) -> int:
    """Save a full-page PNG of every module, tool page and revision view."""
    root = Path(args.dir).resolve()
    data = inspect_course(root)
    if data is None:
        raise SystemExit("shots needs Node (to list the modules)")
    browser = _find_browser(args.browser)
    out = Path(args.out) if args.out else root.parent / f"{root.name}-shots"
    out.mkdir(parents=True, exist_ok=True)
    routes = [("home", "#/")]
    routes += [(f"m-{m['id']}", f"#/m/{m['id']}") for m in data["modules"]]
    routes += [(f"p-{p['id']}", f"#/p/{p['id']}") for p in data["pages"]]
    routes += [("exam", "#/exam"), ("answers", "#/answers"), ("cards", "#/cards"), ("glossary", "#/glossary")]
    base = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=4000", "--disable-extensions"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        base.append("--no-sandbox")
    url0 = (root / "index.html").as_uri() + f"?still={args.still}"  # freezes SITE.animate at that point of its loop
    with tempfile.TemporaryDirectory() as profile:
        base.append(f"--user-data-dir={profile}")
        for name, hash_ in routes:
            url = url0 + hash_
            png = out / f"{name}.png"
            temporary_png = Path(profile) / f"{name}.png"
            try:
                probe = subprocess.run(base + [f"--window-size={args.width},1000", "--dump-dom", url], capture_output=True, text=True, timeout=30)
                if probe.returncode or "<html" not in probe.stdout.lower():
                    print(f"FAIL {name}: browser DOM probe failed (exit {probe.returncode}). {probe.stderr.strip()[:600]}", file=sys.stderr)
                    print("Stopping screenshot batch; select a working browser with --browser or CHROME_BIN. No automatic retry.", file=sys.stderr)
                    return 1
                m = re.search(r'data-h="(\d+)"', probe.stdout)
                height = min(int(m.group(1)) if m else 3000, 16000)
                result = subprocess.run(base + [f"--window-size={args.width},{max(height, 600)}", f"--screenshot={temporary_png}", url], capture_output=True, text=True, timeout=30)
                if result.returncode or not temporary_png.is_file() or temporary_png.stat().st_size == 0:
                    print(f"FAIL {name}: screenshot missing or browser failed (exit {result.returncode}). {result.stderr.strip()[:600]}", file=sys.stderr)
                    print("Stopping screenshot batch; no automatic retry.", file=sys.stderr)
                    return 1
                shutil.copyfile(temporary_png, png)
            except (OSError, subprocess.TimeoutExpired) as error:
                print(f"FAIL {name}: {error}. Stopping screenshot batch; no automatic retry.", file=sys.stderr)
                return 1
            print(f"ok   {png} ({height}px)")
    print(f"look at every PNG: clipped diagrams, wrapped titles and empty labs are not caught by `check`")
    return 0


# ---------------------------------------------------------------- deck
def _cards(h: str) -> list[tuple[str, str]]:
    out = []
    for body in re.findall(r'<div class="card"[^>]*>(.*?)</div>', h, re.S):
        head = re.search(r"<h3[^>]*>(.*?)</h3>", body, re.S)
        paras = " ".join(text_of(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S))
        if head:
            out.append((text_of(head.group(1)), paras))
    return out


def _table(h: str) -> tuple[list[str], list[list[str]]] | None:
    m = re.search(r"<table[^>]*>(.*?)</table>", h, re.S)
    if not m:
        return None
    heads = [text_of(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", m.group(1), re.S)]
    rows = [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S)]
    rows = [r for r in rows if r]
    return (heads, rows) if heads and rows else None


LABELS = {
    "en": {
        "notes": "Presenter notes", "module_note": "Course module", "module_note_tail": "Read the module for the full explanation and the labs.",
        "min": "min", "after": "After this you can…", "lab": "Interactive lab", "lab_blurb": "An interactive lab: run it in the course page.",
        "lab_open": "Open module {id} in the course to try it.", "cont": "cont.", "keep": "Keep in mind", "flow": "Flow",
        "messages": "Message flow", "check": "Check yourself", "answers": "Answers", "terms": "Key terms", "module": "Module",
    },
    "fr": {
        "notes": "Notes du présentateur", "module_note": "Module du cours", "module_note_tail": "Lisez le module pour l’explication complète et les labs.",
        "min": "min", "after": "Après cela, vous saurez…", "lab": "Lab interactif", "lab_blurb": "Un lab interactif : à lancer dans la page du cours.",
        "lab_open": "Ouvrez le module {id} dans le cours pour l’essayer.", "cont": "suite", "keep": "À retenir", "flow": "Flux",
        "messages": "Échange de messages", "check": "Vérifiez-vous", "answers": "Réponses", "terms": "Termes clés", "module": "Module",
    },
}  # other languages fall back to English; add a dict here to cover one


def _slide(n: int, eyebrow: str, title: str, subtitle: str, content: str, notes: str, cover: bool = False, notes_title: str = "Presenter notes") -> str:
    e = html.escape
    cls = "slide cover active" if cover else "slide"
    sub = f'<p class="subtitle">{e(subtitle)}</p>' if subtitle else ""
    return (f'<section class="{cls}" id="slide-{n}">\n  <main>\n    <p class="eyebrow">{e(eyebrow)}</p>\n    <h1>{e(title)}</h1>\n    {sub}\n'
            f'    <div class="content">{content}</div>\n  </main>\n  <aside class="notes"><h3>{e(notes_title)}</h3>{notes}</aside>\n</section>\n')


def build_slides(m: dict, terms: list[dict], index: int, lang: str = "en") -> str:
    """Turn one inspected module into deck slide sections (objectives, sections, flows, quiz, terms)."""
    e = html.escape
    L = LABELS.get(lang.split("-")[0], LABELS["en"])
    slides: list[tuple] = []
    note = f"<p>{e(L['module_note'])}: <code>#/m/{e(m['id'])}</code>. {e(L['module_note_tail'])}</p>"
    slides.append((m["title"], "", f'<p class="lead">{e(m["summary"] or "")}</p><p class="cover-meta">{e(m["track"])} · {m.get("minutes", 8)} {e(L["min"])}</p>', note, True))
    obj = "".join(f"<li>{e(text_of(o))}</li>" for o in m["objectives"])
    if obj:
        slides.append((L["after"], "", f'<ol class="steps">{obj}</ol>', note, False))
    for s in m["sections"]:
        h = s["html"]
        if h is None:
            blurb = text_of(s.get("search") or "") or L["lab_blurb"]
            slides.append((s["title"], L["lab"], f'<p class="takeaway">{e(blurb)} {e(L["lab_open"].format(id=m["id"]))}</p>', note, False))
            continue
        cards, table = _cards(h), _table(h)
        callout = re.search(r'<div class="callout[^"]*"[^>]*>(.*?)(?:<pre|</div>)', h, re.S)
        tail = f'<p class="takeaway">{e(text_of(callout.group(1)))}</p>' if callout else ""
        if cards:
            for k in range(0, len(cards), 4):
                art = "".join(f"<article><div><h2>{e(a)}</h2><p>{e(b)}</p></div></article>" for a, b in cards[k:k + 4])
                slides.append((s["title"] + (f" ({L['cont']})" if k else ""), "", f'<div class="definitions">{art}</div>', note, False))
        elif table:
            heads, rows = table
            per = 2 if len(heads) >= 4 else 4 if len(heads) == 3 else 5  # wide tables overflow a 16:9 slide quickly
            for k in range(0, len(rows), per):
                body = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows[k:k + per])
                th = "".join(f"<th>{e(x)}</th>" for x in heads)
                slides.append((s["title"] + (f" ({L['cont']})" if k else ""), "", f'<table class="comparison-table"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>', note, False))
        if (cards or table) and tail:  # a callout next to cards or a table would not fit: give it its own slide
            slides.append((L["keep"], s["title"], tail, note, False))
        if not (cards or table):
            steps = [text_of(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", h, re.S)]
            paras = [text_of(x) for x in re.findall(r"<p[^>]*>(.*?)</p>", h, re.S)][:2]
            body = "".join(f'<p class="prose">{e(p)}</p>' for p in paras)
            if steps:
                body += '<ol class="steps">' + "".join(f"<li>{e(x)}</li>" for x in steps[:6]) + "</ol>"
            slides.append((s["title"], "", (body or "<p class=\"prose\"></p>") + tail, note, False))
    for d in m["diagrams"]:
        if "flow" in d:
            nodes = "".join(f"<article class=\"node\"><strong>{e(n['t'])}</strong><span>{e(n.get('s', ''))}</span></article>" for n in d["flow"][:6])
            slides.append((L["flow"], "", f'<div class="diagram flow" role="group" aria-label="Flow">{nodes}</div>', note, False))
        else:
            acts = d["actors"]
            lines = []
            for st in d["steps"]:
                if st.get("k") == "note":
                    lines.append(f"<li><i>{e(st['l'])}</i></li>")
                elif st.get("t") in (None, st["f"]):
                    lines.append(f"<li><b>{e(acts[st['f']])}</b>: {e(st['l'])}</li>")
                else:
                    lines.append(f"<li><b>{e(acts[st['f']])}</b> → <b>{e(acts[st['t']])}</b>: {e(st['l'])}</li>")
            for k in range(0, len(lines), 6):
                slides.append((L["messages"] + (f" ({L['cont']})" if k else ""), " → ".join(acts), '<ol class="steps">' + "".join(lines[k:k + 6]) + "</ol>", note, False))
    if m["quiz"]:
        qs = "".join(f"<li>{e(text_of(q['q']))}</li>" for q in m["quiz"][:4])
        ans = "".join(f"<li>{e(text_of(q['q']))} → <b>{e(', '.join(text_of(q['options'][a]) for a in q['answer']))}</b>. {e(text_of(q.get('why', '')))}</li>" for q in m["quiz"][:4])
        slides.append((L["check"], "", f'<ol class="steps">{qs}</ol>', f"<p>{e(L['answers'])}:</p><ol>{ans}</ol>", False))
    mine = [t for t in terms if t["mod"] == m["id"]][:4]
    if mine:
        art = "".join(f"<article><div><h2>{e(t['term'])}</h2><p>{e(text_of(t['def']))}</p></div></article>" for t in mine)
        slides.append((L["terms"], "", f'<div class="definitions">{art}</div>', note, False))
    return "".join(_slide(i + 1, f"{L['module']} {index} / {i + 1:02d}", t, sub, c, n, cover, L["notes"]) for i, (t, sub, c, n, cover) in enumerate(slides))


def deck(args: argparse.Namespace) -> int:
    """Create an html-output deck from one course module (objectives, sections, flows, quiz, terms)."""
    root = Path(args.dir).resolve()
    data = inspect_course(root)
    if data is None:
        raise SystemExit("deck needs Node (to read the modules)")
    source_lang = data["config"].get("lang") or "en"
    lang = args.lang or source_lang
    if lang != source_lang:
        if lang not in data["i18n"]:
            raise SystemExit(f"no {lang} translation: run course.py translate {root} --to {lang} and fill it in first")
        data = localize_data(data, lang)
    mods = data["modules"]
    mod = next((m for m in mods if m["id"] == args.module), None)
    if mod is None:
        raise SystemExit(f"unknown module {args.module!r}; known: {', '.join(m['id'] for m in mods)}")
    deck_py = HTML_OUTPUT / "deck.py"
    if not deck_py.is_file():
        raise SystemExit(f"html-output skill not found next to this one ({deck_py}); deploy the skills first")
    out = Path(args.deck_dir)
    r = subprocess.run([sys.executable, "-I", str(deck_py), "new", str(out), "--title", mod["title"], "--team", args.team,
                        "--lang", lang], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr.strip() or r.stdout.strip())
    index = out / "index.html"
    page = index.read_text(encoding="utf-8")
    first, last = page.index('<section class="slide'), page.rindex("</section>") + len("</section>")
    slides = build_slides(mod, data["terms"], mods.index(mod) + 1, lang)
    index.write_text(page[:first] + slides + page[last:], encoding="utf-8")
    css = out / "deck.css"
    css.write_text((css.read_text(encoding="utf-8") if css.is_file() else "") + "\n.prose{font-size:25px;line-height:1.5;max-width:1300px;margin:0 0 18px}\n", encoding="utf-8")
    chk = subprocess.run([sys.executable, "-I", str(deck_py), "check", str(out)], capture_output=True, text=True)
    print(chk.stdout.strip() or chk.stderr.strip())
    print(f"deck written to {out}: review every slide (split crowded ones), then render with html-output's deck checks")
    return chk.returncode


# ---------------------------------------------------------------- serve / main
def serve(args: argparse.Namespace) -> int:
    """Serve the course over http://localhost for browsers that restrict file:// features."""
    root = Path(args.dir).resolve()
    print(f"http://localhost:{args.port}/  (Ctrl+C to stop)")
    return subprocess.call([sys.executable, "-I", "-m", "http.server", str(args.port), "--directory", str(root), "--bind", "127.0.0.1"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("dir")
    p.add_argument("--title", required=True)
    p.add_argument("--short")
    p.add_argument("--slug")
    p.add_argument("--example", action="store_true", help="overlay the 3-module worked example course")
    p.add_argument("--lang", default="en", help="language the content is written in (default en)")
    p.set_defaults(fn=new)
    p = sub.add_parser("translate", help="add or refresh a language: writes content/<name>.<code>.js next to each content file")
    p.add_argument("dir")
    p.add_argument("--to", required=True, help="target language code, e.g. fr")
    p.set_defaults(fn=translate)
    p = sub.add_parser("check")
    p.add_argument("dir")
    p.add_argument("--strict", action="store_true", help="warnings fail too")
    p.set_defaults(fn=check)
    p = sub.add_parser("shots")
    p.add_argument("dir")
    p.add_argument("--out")
    p.add_argument("--browser")
    p.add_argument("--width", type=int, default=1300)
    p.add_argument("--still", type=float, default=0.5, help="freeze animations at this fraction (0-1) of their loop")
    p.set_defaults(fn=shots)
    p = sub.add_parser("deck")
    p.add_argument("dir")
    p.add_argument("module")
    p.add_argument("deck_dir")
    p.add_argument("--team", default="Course")
    p.add_argument("--lang", help="deck language: the course language by default, or a translated one (see translate)")
    p.set_defaults(fn=deck)
    p = sub.add_parser("serve")
    p.add_argument("dir")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=serve)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
