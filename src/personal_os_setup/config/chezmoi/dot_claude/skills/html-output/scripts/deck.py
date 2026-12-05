#!/usr/bin/env python3
"""Create, refresh and check offline HTML presentations with the standard library."""

import argparse
from collections import Counter
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import unquote, urlsplit


TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "deck-template"
RUNTIME = ("theme.css", "player.js")
CONTROLS = {
    "deck", "viewport", "overview", "toolbar", "counter", "previous", "next",
    "progress", "notes-button", "overview-button", "fullscreen", "print", "help",
    "help-button", "close-help", "announcement", "layout-status",
}
# Elements whose text is code, markup or player chrome and is never translated.
SKIP_TAGS = {"script", "style", "pre", "code", "svg", "head", "title", "textarea", "select", "option", "noscript"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figure", "footer", "form",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "section", "table",
    "tbody", "td", "tfoot", "th", "thead", "tr", "ul", "aside", "dd", "dt", "figcaption",
}
LANGUAGE_FILE = "i18n/{code}.js"
LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")


class DeckParser(HTMLParser):
    """Collect portable resource references and the player contract."""

    def __init__(self):
        super().__init__()
        self.ids = []
        self.references = []
        self.slides = 0
        self.config = {}
        self.errors = []
        self.markers = []
        self.slide_contracts = []
        self.current_slide = None
        self.section_depth = 0
        self.slide_depth = 0
        self.i18n_keys = []
        self.groups = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        classes = (attrs.get("class") or "").split()
        if tag == "section":
            self.section_depth += 1
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if attrs.get("data-i18n"):
            self.i18n_keys.append(attrs["data-i18n"])
        if attrs.get("data-group") and "slide" in classes:
            self.groups.append(attrs["data-group"])
        if "slide" in classes:
            self.slides += 1
            if self.current_slide is not None:
                self.errors.append("Slides must not be nested")
            self.current_slide = {"h1": 0, "content": 0, "notes": 0, "chrome": 0}
            self.slide_contracts.append(self.current_slide)
            self.slide_depth = self.section_depth
            if tag != "section":
                self.errors.append("Each slide must be a section element")
        if self.current_slide is not None:
            if tag == "h1":
                self.current_slide["h1"] += 1
            if "content" in classes:
                self.current_slide["content"] += 1
            if "notes" in classes:
                self.current_slide["notes"] += 1
            if tag == "footer" or {"brand", "topright"} & set(classes):
                self.current_slide["chrome"] += 1
        if attrs.get("id") == "deck":
            self.config = attrs
        if tag in {"img", "script", "source"} and attrs.get("src"):
            self.references.append(attrs["src"])
        if tag == "link" and attrs.get("href"):
            self.references.append(attrs["href"])
        if tag == "img" and "alt" not in attrs:
            self.errors.append("An image is missing its alt attribute")
        if attrs.get("marker-end"):
            self.markers.append(attrs["marker-end"])

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag == "section":
            if self.section_depth == self.slide_depth:
                self.current_slide = None
            self.section_depth -= 1


class Annotator(HTMLParser):
    """Find the text elements of slides that can carry a data-i18n key."""

    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.html = html
        self.lines = [0]
        for line in html.splitlines(keepends=True):
            self.lines.append(self.lines[-1] + len(line))
        self.stack = []
        self.found = []  # dicts: tag, start, open_end, end, key, slide
        self.slide = None
        self.slide_depth = 0
        self.skip_depth = 0
        self.slides = []  # (id, group)

    def here(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        start = self.here()
        raw = self.get_starttag_text()
        if self.stack:
            if tag in BLOCK_TAGS:
                self.stack[-1]["block"] = True
        if tag == "section" and "slide" in (attrs.get("class") or "").split() and self.slide is None:
            self.slide = attrs.get("id") or f"s{len(self.slides) + 1}"
            self.slide_depth = len(self.stack)
            self.slides.append((self.slide, attrs.get("data-group", "")))
        if tag in VOID_TAGS or raw.endswith("/>"):
            return
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        self.stack.append({
            "tag": tag, "start": start, "open_end": start + len(raw), "key": attrs.get("data-i18n"),
            "text": False, "block": False, "slide": self.slide, "skip": self.skip_depth > 0,
            "class": (attrs.get("class") or "").split(),
        })

    handle_startendtag = lambda self, tag, attributes: None  # noqa: E731 - self-closing tags hold no text

    def handle_data(self, data):
        if self.stack and data.strip():
            self.stack[-1]["text"] = True

    def handle_endtag(self, tag):
        if not any(entry["tag"] == tag for entry in self.stack):
            return
        while self.stack:
            entry = self.stack.pop()
            if entry["tag"] in SKIP_TAGS:
                self.skip_depth -= 1
            end = self.here()
            if entry["slide"] and not entry["skip"] and entry["text"] and not entry["block"] \
                    and entry["tag"] != "section" and "page" not in entry["class"]:
                # The outermost text element wins, so keyed elements never nest.
                self.found = [item for item in self.found if item["start"] < entry["start"]]
                self.found.append({**entry, "end": end})
            if entry["tag"] == "section" and entry["slide"] and len(self.stack) == self.slide_depth:
                self.slide = None
            if entry["tag"] == tag:
                break


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def annotate(html):
    """Add missing data-i18n keys. Return the new HTML and {key: source text}."""
    parser = Annotator(html)
    parser.feed(html)
    parser.close()
    used = {}
    for item in parser.found:
        match = re.fullmatch(r"(.+)\.(\d+)", item["key"] or "")
        if match:
            used[match[1]] = max(used.get(match[1], 0), int(match[2]))
    texts = {}
    inserts = []
    for item in parser.found:
        key = item["key"]
        if not key:
            used[item["slide"]] = used.get(item["slide"], 0) + 1
            key = f"{item['slide']}.{used[item['slide']]}"
            inserts.append((item["start"] + 1 + len(item["tag"]), f' data-i18n="{key}"'))
        texts[key] = normalize(html[item["open_end"]:item["end"]])
    for position, text in sorted(inserts, reverse=True):
        html = html[:position] + text + html[position:]
    return html, texts, parser.slides


def read_language(path):
    """Read a language file written by `translate` back into a dict."""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"=\s*(\{.*\});?\s*$", text, flags=re.S)
    if not match:
        raise ValueError(f"Unreadable language file: {path}")
    return json.loads(match[1])


def write_language(path, code, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(
        f"// Translation for {code}. Fill each null in \"strings\"; \"_source\" shows the text to translate.\n"
        f"window.DECK_I18N = window.DECK_I18N || {{}};\nwindow.DECK_I18N[{json.dumps(code)}] = {body};\n",
        encoding="utf-8",
    )


def local_resource(root, reference):
    parts = urlsplit(reference)
    if parts.scheme or parts.netloc or not parts.path:
        raise ValueError(f"Resource must be a relative local file: {reference}")
    path = (root / unquote(parts.path)).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Resource escapes the deck directory: {reference}")
    if not path.is_file():
        raise ValueError(f"Missing local resource: {reference}")
    return path


def check(root, require_current_runtime=False):
    html = root / "index.html"
    if not html.is_file():
        raise ValueError(f"Missing presentation: {html}")
    parser = DeckParser()
    parser.feed(html.read_text(encoding="utf-8"))
    errors = parser.errors
    if not parser.slides:
        errors.append("No slides found")
    for index, contract in enumerate(parser.slide_contracts, 1):
        for name in ("h1", "content", "notes"):
            if contract[name] != 1:
                errors.append(f"Slide {index} needs exactly one {name} element")
        if contract["chrome"]:
            errors.append(f"Slide {index} repeats branding or a footer generated by the player")
    for value, count in Counter(parser.ids).items():
        if count > 1:
            errors.append(f"Duplicate id: {value}")
    for missing in sorted(CONTROLS - set(parser.ids)):
        errors.append(f"Missing player control: {missing}")
    references = parser.references + ([parser.config["data-logo"]] if parser.config.get("data-logo") else [])
    for reference in references:
        try:
            resource = local_resource(root, reference)
            if resource.suffix == ".css":
                css = resource.read_text(encoding="utf-8")
                if re.search(r"@import\b", css):
                    errors.append(f"CSS imports hide dependencies: {resource.name}")
                for url in re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css):
                    if not url.startswith(("data:", "#")):
                        local_resource(resource.parent, url)
        except ValueError as error:
            errors.append(str(error))
    for marker in parser.markers:
        match = re.fullmatch(r"url\(#([^)]*)\)", marker)
        if not match or match[1] not in parser.ids:
            errors.append(f"Missing SVG arrow marker: {marker}")
    for key in ("data-team", "data-footer", "data-min-scale"):
        if not parser.config.get(key):
            errors.append(f"Missing deck setting: {key}")
    try:
        if not 0.85 <= float(parser.config.get("data-min-scale", "0")) <= 1:
            errors.append("data-min-scale must be between 0.85 and 1")
    except ValueError:
        errors.append("data-min-scale must be a number")
    warnings = []
    texts = None
    language_files = sorted((root / "i18n").glob("*.js")) if (root / "i18n").is_dir() else []
    if language_files:
        _, texts, _ = annotate(html.read_text(encoding="utf-8"))
        for key, count in Counter(parser.i18n_keys).items():
            if count > 1:
                errors.append(f"Duplicate data-i18n key: {key}")
        for missing in sorted(set(texts) - set(parser.i18n_keys)):
            errors.append(f"Text without data-i18n key ({missing}): run deck.py translate")
    for file in language_files:
        code = file.stem
        if f"i18n/{file.name}" not in parser.references:
            errors.append(f"i18n/{file.name} is not loaded by index.html")
        try:
            data = read_language(file)
        except (OSError, ValueError) as error:
            errors.append(f"{file.name}: {error}")
            continue
        strings = data.get("strings", {})
        wanted = set(texts) | {"_footer", "_team", "_title"}
        absent = sorted(wanted - set(strings))
        if absent:
            errors.append(f"{file.name}: keys missing, run deck.py translate --to {code}: {', '.join(absent[:5])}")
        empty = sorted(key for key, value in strings.items() if value is None)
        if empty:
            warnings.append(f"{file.name}: {len(empty)} untranslated")
        stale = sorted(key for key, value in data.get("_source", {}).items() if key in texts and texts[key] != value)
        if stale:
            warnings.append(f"{file.name}: source changed since translation for {len(stale)} keys ({', '.join(stale[:5])}); re-run translate")
    if language_files and not parser.config.get("data-lang"):
        errors.append("Missing deck setting: data-lang (the language the slides are written in)")
    if require_current_runtime:
        for name in RUNTIME:
            target = root / name
            if not target.is_file() or target.read_bytes() != (TEMPLATE / name).read_bytes():
                errors.append(f"Shared {name} differs. Run deck.py sync to refresh it.")
    result = {
        "slides": parser.slides, "localResources": len(set(references)),
        "languages": [parser.config.get("data-lang", "")] + [file.stem for file in language_files],
        "errors": errors, "warnings": warnings,
    }
    print(json.dumps(result, indent=2))
    return not errors


def create(args):
    destination = args.destination.resolve()
    # Refuse to overwrite an existing deck, including untracked files.
    if destination.exists():
        raise ValueError(f"Destination already exists: {destination}")
    custom_logo = None
    if args.logo:
        custom_logo = args.logo.resolve()
        if custom_logo.suffix.lower() not in {".png", ".svg", ".webp", ".jpg", ".jpeg"} or not custom_logo.is_file():
            raise ValueError("--logo must name an existing PNG, SVG, WebP or JPEG")
    shutil.copytree(TEMPLATE, destination)
    (destination / "assets").mkdir(exist_ok=True)
    html = (destination / "index.html").read_text(encoding="utf-8")
    html = re.sub(r"<title>.*?</title>", lambda _: f"<title>{escape(args.title)}</title>", html)
    html = re.sub(r"<h1>.*?</h1>", lambda _: f"<h1>{escape(args.title)}</h1>", html, count=1, flags=re.S)
    html = re.sub(r'name="description" content="[^"]*"', lambda _: f'name="description" content="{escape(args.title, quote=True)}"', html)
    if not LANGUAGE_CODE.match(args.lang):
        raise ValueError("--lang must be a language code such as en, fr or pt-BR")
    html = html.replace('<html lang="en">', f'<html lang="{args.lang}">', 1)
    settings = {"team": args.team, "footer": args.footer or args.title, "lang": args.lang}
    if custom_logo:
        name = "team-logo" + custom_logo.suffix.lower()
        shutil.copyfile(custom_logo, destination / "assets" / name)
        settings.update({"logo": f"assets/{name}", "logo-alt": args.team})
    for key, value in settings.items():
        html = re.sub(rf'data-{key}="[^"]*"', lambda _, value=value, key=key: f'data-{key}="{escape(value, quote=True)}"', html)
    (destination / "index.html").write_text(html, encoding="utf-8")
    print(f"Created {destination / 'index.html'}")
    return check(destination, require_current_runtime=True)


def sync(args):
    if not (args.destination / "index.html").is_file():
        raise ValueError("sync requires an existing deck directory")
    for name in RUNTIME:
        target = args.destination / name
        if target.is_symlink():
            raise ValueError(f"Refusing to replace a runtime symlink: {target}")
        if target.resolve() == (TEMPLATE / name).resolve():
            continue
        shutil.copyfile(TEMPLATE / name, target)
    print("Refreshed shared theme and player. Slide content, deck.css and logos were preserved.")
    return check(args.destination, require_current_runtime=True)


def translate(args):
    root = args.destination.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise ValueError("translate requires an existing deck directory")
    code = args.to
    if not LANGUAGE_CODE.match(code):
        raise ValueError("--to must be a language code such as es, de or pt-BR")
    html = index.read_text(encoding="utf-8")
    html, texts, slides = annotate(html)
    match = re.search(r'<div id="deck"[^>]*\bdata-lang="([^"]*)"', html)
    source = match[1] if match else None
    if not source:
        # Decks made before language support: take it from <html lang> and record it on #deck.
        page_lang = re.search(r'<html[^>]*\blang="([^"]+)"', html)
        if not page_lang or not re.search(r'<div id="deck"', html):
            raise ValueError("The deck needs data-lang on #deck (the language its slides are written in)")
        source = page_lang[1]
        html = html.replace('<div id="deck"', f'<div id="deck" data-lang="{source}"', 1)
    if code == source:
        raise ValueError(f"{code} is the language the slides are written in")
    for slide_id, group in slides:
        if group:
            texts[f"_group:{group}"] = group
    config = {name: (re.search(rf'<div id="deck"[^>]*\bdata-{name}="([^"]*)"', html) or [None, ""])[1] for name in ("team", "footer")}
    title = re.search(r"<title>(.*?)</title>", html, flags=re.S)
    texts["_title"] = normalize(title[1]) if title else ""
    texts["_team"], texts["_footer"] = config["team"], config["footer"]
    target = root / LANGUAGE_FILE.format(code=code)
    previous = read_language(target) if target.is_file() else {"strings": {}, "_source": {}}
    strings = {key: previous["strings"].get(key) for key in texts}
    stale = [key for key in texts if strings[key] is not None and previous["_source"].get(key) != texts[key]]
    write_language(target, code, {"strings": strings, "_source": texts})
    tag = f'<script src="i18n/{code}.js"></script>'
    if tag not in html:
        html = re.sub(r'(<script src="player\.js")', lambda found: tag + "\n" + found[1], html, count=1)
        if tag not in html:
            raise ValueError("index.html has no player.js script to place the language file before")
    index.write_text(html, encoding="utf-8")
    todo = [key for key, value in strings.items() if value is None]
    print(f"Wrote {target} ({len(strings)} strings, {len(todo)} to translate, {len(stale)} changed at the source)")
    if stale:
        print("Changed at the source, review: " + ", ".join(stale[:10]))
    return check(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="Copy a portable layout starter into a new directory")
    new.add_argument("destination", type=Path)
    new.add_argument("--title", required=True)
    new.add_argument("--team", default="Presentation")
    new.add_argument("--footer")
    new.add_argument("--logo", type=Path)
    new.add_argument("--lang", default="en", help="language the slides are written in (default en); add more later with translate")
    trans = commands.add_parser("translate", help="Add or refresh a language: keys the text, writes i18n/<code>.js")
    trans.add_argument("destination", type=Path)
    trans.add_argument("--to", required=True, help="target language code, e.g. es")
    refresh = commands.add_parser("sync", help="Refresh only an existing deck's shared theme/player")
    refresh.add_argument("destination", type=Path)
    verify = commands.add_parser("check", help="Check local dependencies, ids, settings and player controls")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--runtime", action="store_true", help="Also detect shared engine drift")
    args = parser.parse_args()
    try:
        if args.command == "new":
            passed = create(args)
        elif args.command == "translate":
            passed = translate(args)
        elif args.command == "sync":
            passed = sync(args)
        else:
            passed = check(args.destination, args.runtime)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
