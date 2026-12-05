/* Canonical player. Refresh generated copies with deck.py sync. */
(() => {
  "use strict";

  const deck = document.getElementById("deck");
  const slides = [...deck.querySelectorAll(":scope > .slide")];
  const viewport = document.getElementById("viewport");
  const overview = document.getElementById("overview");
  const help = document.getElementById("help");
  const button = id => document.getElementById(id);
  const minimumScale = Math.max(0.85, Math.min(1, Number(deck.dataset.minScale) || 0.85));
  let current = 0;
  let helpTrigger;
  let resizeFrame;
  let reports = [];
  let entries = [];
  const sourceTitle = document.title;
  const sourceLang = (deck.dataset.lang || document.documentElement.lang || "en").toLowerCase();
  const catalogs = window.DECK_I18N || {};
  const languages = [sourceLang, ...Object.keys(catalogs).filter(code => code !== sourceLang)];
  const storageKey = `deck-lang:${location.pathname}`;
  let language = sourceLang;
  try {
    const saved = localStorage.getItem(storageKey);
    if (languages.includes(saved)) language = saved;
  } catch {
    // Storage is optional when the deck is opened from disk.
  }
  const FLAGS = {
    en: "\u{1F1EC}\u{1F1E7}", fr: "\u{1F1EB}\u{1F1F7}", es: "\u{1F1EA}\u{1F1F8}", de: "\u{1F1E9}\u{1F1EA}",
    it: "\u{1F1EE}\u{1F1F9}", pt: "\u{1F1F5}\u{1F1F9}", nl: "\u{1F1F3}\u{1F1F1}", ar: "\u{1F1F8}\u{1F1E6}",
    zh: "\u{1F1E8}\u{1F1F3}", ja: "\u{1F1EF}\u{1F1F5}", ko: "\u{1F1F0}\u{1F1F7}"
  };
  // Player chrome only. Slide text is translated through data-i18n keys and i18n/<lang>.js.
  const UI = {
    en: {
      slideTag: "SLIDE {n}", slide: "Slide {n}: {title}", announce: "Slide {n} of {total}: {title}",
      previous: "Previous slide", next: "Next slide", overview: "Overview", notes: "Notes",
      fullscreen: "Fullscreen", print: "Print / PDF", shortcuts: "Keyboard shortcuts",
      crowded1: "{n} crowded slide", crowded: "{n} crowded slides",
      helpTitle: "Presentation controls", close: "Close", language: "Language", chapters: "Chapters",
      noFullscreen: "Fullscreen unavailable. Use your browser fullscreen command.",
      help: "Arrow keys or Space: navigate<br>Home / End: first / last slide<br>O: slide overview<br>N: presenter notes and sources<br>F: fullscreen<br>P: print all slides or save as PDF<br>Esc: close notes or overview"
    },
    fr: {
      slideTag: "DIAPO {n}", slide: "Diapositive {n} : {title}", announce: "Diapositive {n} sur {total} : {title}",
      previous: "Diapositive pr\u00e9c\u00e9dente", next: "Diapositive suivante", overview: "Sommaire", notes: "Notes",
      fullscreen: "Plein \u00e9cran", print: "Imprimer / PDF", shortcuts: "Raccourcis clavier",
      crowded1: "{n} diapositive charg\u00e9e", crowded: "{n} diapositives charg\u00e9es",
      helpTitle: "Commandes de la pr\u00e9sentation", close: "Fermer", language: "Langue", chapters: "Chapitres",
      noFullscreen: "Plein \u00e9cran indisponible. Utilisez la commande de votre navigateur.",
      help: "Fl\u00e8ches ou Espace : naviguer<br>D\u00e9but / Fin : premi\u00e8re / derni\u00e8re diapositive<br>O : sommaire<br>N : notes et sources<br>F : plein \u00e9cran<br>P : imprimer ou enregistrer en PDF<br>\u00c9chap : fermer notes ou sommaire"
    }
  };
  const sources = new WeakMap();
  const groupOf = slide => slide.dataset.group || "";
  const groups = [...new Set(slides.map(groupOf).filter(Boolean))];
  const chrome = slides.map(() => ({ links: [] }));
  const teamLabels = [];
  const footerLabels = [];
  const selects = [];

  function t(key, vars = {}) {
    const table = UI[language] || UI[language.split("-")[0]] || UI.en;
    return String(table[key] ?? UI.en[key]).replace(/\{(\w+)\}/g, (_, name) => vars[name]);
  }

  function strings() {
    return language === sourceLang ? {} : (catalogs[language] && catalogs[language].strings) || {};
  }

  function groupLabel(group) {
    return strings()[`_group:${group}`] ?? group;
  }

  function element(tag, text, className) {
    const result = document.createElement(tag);
    if (text !== undefined) result.textContent = text;
    if (className) result.className = className;
    return result;
  }

  function title(slide) {
    const heading = slide.querySelector("h1");
    // textContent drops the whitespace at <br>, joining words in navigation.
    const copy = heading.cloneNode(true);
    copy.querySelectorAll("br").forEach(br => br.replaceWith(" "));
    return copy.textContent.replace(/\s+/g, " ").trim();
  }

  function languageSelect() {
    const select = element("select", undefined, "lang-switch");
    for (const code of languages) {
      const option = element("option", FLAGS[code] || code.toUpperCase());
      option.value = code;
      option.lang = code;
      try {
        option.setAttribute("aria-label", new Intl.DisplayNames([code], { type: "language" }).of(code));
      } catch {
        option.setAttribute("aria-label", code);
      }
      select.append(option);
    }
    select.value = language;
    select.onchange = () => setLanguage(select.value);
    select.addEventListener("keydown", event => event.stopPropagation());
    selects.push(select);
    return select;
  }

  function addChrome(slide, index) {
    const brand = element("header", undefined, "brand");
    if (deck.dataset.logo) {
      const logo = element("img");
      logo.src = deck.dataset.logo;
      logo.alt = deck.dataset.logoAlt || "Team logo";
      brand.append(logo);
    } else {
      brand.classList.add("no-logo");
    }
    const team = element("span", deck.dataset.team || "");
    teamLabels.push(team);
    brand.append(team);
    const right = element("div", undefined, "topright");
    if (groups.length > 1) {
      const nav = element("nav", undefined, "chapters");
      for (const group of groups) {
        const link = element("a", group);
        link.href = `#${slides.find(candidate => groupOf(candidate) === group).id || ""}`;
        link.onclick = event => { event.preventDefault(); go(slides.findIndex(candidate => groupOf(candidate) === group)); };
        chrome[index].links.push({ link, group });
        nav.append(link);
      }
      chrome[index].nav = nav;
      right.append(nav);
    }
    if (languages.length > 1) right.append(languageSelect());
    const footer = element("footer");
    const track = element("i", undefined, "track");
    const fill = element("b");
    fill.style.width = `${(index + 1) / slides.length * 100}%`;
    track.append(fill);
    const footerLabel = element("span", deck.dataset.footer || document.title);
    footerLabels.push(footerLabel);
    chrome[index].chapter = element("span", undefined, "chapter");
    const page = element("span", String(index + 1).padStart(2, "0"), "page");
    page.append(element("span", `/ ${slides.length}`));
    footer.append(track, footerLabel, chrome[index].chapter, page);
    slide.prepend(brand);
    if (right.children.length) slide.prepend(right);
    slide.append(footer);
    if (!slide.id) slide.id = `slide-${index + 1}`;
  }

  function buildOverview() {
    overview.replaceChildren();
    entries = [];
    slides.forEach((slide, index) => {
      const group = groupOf(slide);
      if (groups.length > 1 && group && (!index || group !== groupOf(slides[index - 1]))) {
        overview.append(element("h3", groupLabel(group)));
      }
      const entry = element("button");
      entry.type = "button";
      entry.append(element("span", t("slideTag", { n: String(index + 1).padStart(2, "0") })));
      entry.append(document.createTextNode(title(slide)));
      entry.onclick = () => { go(index); setOverview(false); button("overview-button").focus(); };
      entries.push(entry);
      overview.append(entry);
    });
  }

  function applyLanguage() {
    document.documentElement.lang = language;
    const table = strings();
    for (const node of deck.querySelectorAll("[data-i18n]")) {
      if (!sources.has(node)) sources.set(node, node.innerHTML);
      const value = table[node.dataset.i18n] ?? sources.get(node);
      if (node.innerHTML !== value) node.innerHTML = value;
    }
    document.title = table._title ?? sourceTitle;
    const hint = document.querySelector("#toolbar .hint");
    if (hint) hint.textContent = document.title;
    teamLabels.forEach(node => { node.textContent = table._team ?? (deck.dataset.team || ""); });
    footerLabels.forEach(node => { node.textContent = table._footer ?? (deck.dataset.footer || sourceTitle); });
    const label = (id, key, attribute) => {
      const node = button(id);
      if (!node) return;
      if (attribute) node.setAttribute(attribute, t(key));
      else node.textContent = t(key);
    };
    label("previous", "previous", "aria-label");
    label("next", "next", "aria-label");
    label("overview-button", "overview");
    label("notes-button", "notes");
    label("fullscreen", "fullscreen");
    label("print", "print");
    label("help-button", "shortcuts", "aria-label");
    label("help-title", "helpTitle");
    label("close-help", "close");
    const helpBody = help.querySelector("p");
    if (helpBody) helpBody.innerHTML = t("help");
    slides.forEach((slide, index) => {
      slide.setAttribute("aria-label", t("slide", { n: index + 1, title: title(slide) }));
      const parts = chrome[index];
      if (parts.nav) parts.nav.setAttribute("aria-label", t("chapters"));
      parts.links.forEach(({ link, group }) => { link.textContent = groupLabel(group); });
      parts.chapter.textContent = groups.length > 1 && groupOf(slide) ? groupLabel(groupOf(slide)) : "";
    });
    selects.forEach(select => { select.value = language; select.title = t("language"); select.setAttribute("aria-label", t("language")); });
    buildOverview();
    go(current, false);
  }

  function setLanguage(code) {
    if (!languages.includes(code)) return;
    language = code;
    try {
      localStorage.setItem(storageKey, code);
    } catch {
      // Storage is optional when the deck is opened from disk.
    }
    applyLanguage();
    layout();
  }

  function measureSlide(slide, index) {
    const previousDisplay = slide.style.display;
    const previousVisibility = slide.style.visibility;
    slide.style.display = "block";
    slide.style.visibility = "hidden";
    const content = slide.querySelector(".content");
    const main = slide.querySelector("main");
    const footer = slide.querySelector("footer");
    content.style.transform = "none";
    const available = footer.offsetTop - main.offsetTop - content.offsetTop - 22;
    const naturalHeight = content.scrollHeight;
    const required = naturalHeight > 0 ? Math.min(1, available / naturalHeight) : 1;
    // A cover has positioned artwork and is checked without scaling its composition.
    const scale = slide.classList.contains("cover") ? 1 : Math.max(minimumScale, required);
    if (!slide.classList.contains("cover")) {
      content.style.transform = `translateX(${(1440 - 1440 * scale) / 2}px) scale(${scale})`;
    }
    slide.dataset.contentScale = String(scale);
    const warnings = [];
    if (!slide.classList.contains("cover") && required < minimumScale - 0.005) {
      warnings.push("Content needs more space. Shorten it or split this slide.");
    }
    const frame = slide.getBoundingClientRect();
    const footerTop = footer.getBoundingClientRect().top;
    const unit = frame.width / 1600 || 1;
    const region = content.getBoundingClientRect();
    for (const child of slide.querySelectorAll("main h1, main .subtitle, .content p, .content pre, .content .node, .content table")) {
      const box = child.getBoundingClientRect();
      if (!box.width || !box.height) continue;
      if (box.bottom > footerTop - 12 * unit || box.left < frame.left + 65 * unit || box.right > frame.right - 65 * unit) {
        warnings.push(`Outside content area: ${child.textContent.trim().slice(0, 70)}`);
      }
    }
    for (const text of content.querySelectorAll("p, pre, td, li, .node strong, .node span")) {
      const pixels = parseFloat(getComputedStyle(text).fontSize) * scale;
      if (pixels < 17 - 0.01) {
        warnings.push(`Text below 17px on the slide canvas: ${text.textContent.trim().slice(0, 50)}`);
      }
    }
    if (region.width > frame.width) warnings.push("Content is wider than the slide.");
    slide.dataset.layoutWarning = warnings.length ? "true" : "false";
    slide.style.display = previousDisplay;
    slide.style.visibility = previousVisibility;
    return { slide: index + 1, title: title(slide), scale, requiredScale: required, warnings: [...new Set(warnings)] };
  }

  function layout() {
    // Measure once without the viewport transform, so screen size cannot change fit.
    deck.style.transform = "none";
    reports = slides.map(measureSlide);
    deck.style.transform = `scale(${Math.min(viewport.clientWidth / 1600, viewport.clientHeight / 900)})`;
    const warnings = reports.filter(report => report.warnings.length);
    const status = button("layout-status");
    if (status) {
      status.hidden = warnings.length === 0;
      status.textContent = t(warnings.length === 1 ? "crowded1" : "crowded", { n: warnings.length });
      status.title = warnings.map(report => `${report.slide}: ${report.warnings.join(" ")}`).join("\n");
    }
    return reports;
  }

  function go(index, updateHash = true) {
    current = Math.max(0, Math.min(slides.length - 1, index));
    slides.forEach((slide, i) => {
      slide.classList.toggle("active", i === current);
      slide.setAttribute("aria-hidden", String(i !== current));
      slide.inert = i !== current;
    });
    entries.forEach((entry, i) => {
      entry.classList.toggle("current", i === current);
      entry.setAttribute("aria-current", String(i === current));
    });
    button("counter").textContent = `${current + 1} / ${slides.length}`;
    button("announcement").textContent = t("announce", { n: current + 1, total: slides.length, title: title(slides[current]) });
    chrome.forEach(parts => parts.links.forEach(({ link, group }) => {
      if (group === groupOf(slides[current])) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }));
    button("progress").style.width = `${(current + 1) / slides.length * 100}%`;
    button("previous").disabled = current === 0;
    button("next").disabled = current === slides.length - 1;
    if (updateHash) history.replaceState(null, "", `#${slides[current].id}`);
  }

  function readHash() {
    const id = location.hash.slice(1);
    const index = slides.findIndex(slide => slide.id === id);
    go(index < 0 ? 0 : index, false);
  }

  function setOverview(open) {
    document.body.classList.toggle("overview-open", open);
    deck.inert = open;
    button("overview-button").setAttribute("aria-expanded", String(open));
    if (open) entries[current].focus();
  }

  function setNotes(open) {
    document.body.classList.toggle("notes-visible", open);
    button("notes-button").setAttribute("aria-pressed", String(open));
  }

  function closeHelp() {
    help.classList.remove("open");
    if (helpTrigger) helpTrigger.focus();
  }

  async function fullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      button("announcement").textContent = t("noFullscreen");
    }
  }

  if (!slides.length) throw new Error("The deck needs at least one slide.");
  slides.forEach((slide, index) => { if (!slide.id) slide.id = `slide-${index + 1}`; });
  slides.forEach(addChrome);
  applyLanguage();
  button("previous").onclick = () => go(current - 1);
  button("next").onclick = () => go(current + 1);
  button("overview-button").onclick = () => setOverview(!document.body.classList.contains("overview-open"));
  button("notes-button").onclick = () => setNotes(!document.body.classList.contains("notes-visible"));
  button("fullscreen").onclick = fullscreen;
  button("print").onclick = () => window.print();
  button("help-button").onclick = () => {
    helpTrigger = document.activeElement;
    help.classList.add("open");
    button("close-help").focus();
  };
  button("close-help").onclick = closeHelp;
  help.addEventListener("click", event => { if (event.target === help) closeHelp(); });
  if (button("layout-status")) button("layout-status").onclick = () => {
    const next = reports.findIndex(report => report.warnings.length);
    if (next >= 0) go(next);
    console.table(reports.filter(report => report.warnings.length));
  };

  window.addEventListener("keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.target.isContentEditable || /INPUT|TEXTAREA|SELECT/.test(event.target.tagName)) return;
    if (help.classList.contains("open")) {
      if (event.key === "Escape") closeHelp();
      if (event.key === "Tab") { event.preventDefault(); button("close-help").focus(); }
      return;
    }
    if (event.key === "Escape") {
      if (document.body.classList.contains("overview-open")) button("overview-button").focus();
      setOverview(false); setNotes(false); return;
    }
    if (document.body.classList.contains("overview-open")) {
      if (event.key.toLowerCase() === "o") { setOverview(false); button("overview-button").focus(); }
      return;
    }
    if (event.target.closest("button, a") && ["Enter", " "].includes(event.key)) return;
    if (["ArrowRight", "ArrowDown", "PageDown", " "].includes(event.key)) { event.preventDefault(); go(current + 1); }
    else if (["ArrowLeft", "ArrowUp", "PageUp"].includes(event.key)) { event.preventDefault(); go(current - 1); }
    else if (event.key === "Home") { event.preventDefault(); go(0); }
    else if (event.key === "End") { event.preventDefault(); go(slides.length - 1); }
    else if (event.key.toLowerCase() === "o") setOverview(true);
    else if (event.key.toLowerCase() === "n") setNotes(!document.body.classList.contains("notes-visible"));
    else if (event.key.toLowerCase() === "f") fullscreen();
    else if (event.key.toLowerCase() === "p") window.print();
    else if (event.key === "?") button("help-button").click();
  });

  let touch;
  viewport.addEventListener("touchstart", event => {
    const point = event.changedTouches[0];
    touch = { x: point.clientX, y: point.clientY, target: event.target };
  }, { passive: true });
  viewport.addEventListener("touchend", event => {
    if (!touch || touch.target.closest("a, button, .notes, pre") || document.body.classList.contains("overview-open")) return;
    const point = event.changedTouches[0];
    const dx = point.clientX - touch.x;
    const dy = point.clientY - touch.y;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) go(current + (dx < 0 ? 1 : -1));
    touch = undefined;
  }, { passive: true });
  window.addEventListener("resize", () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(layout);
  });
  window.addEventListener("hashchange", readHash);
  window.addEventListener("beforeprint", () => { layout(); document.body.classList.add("printing"); });
  window.addEventListener("afterprint", () => { document.body.classList.remove("printing"); layout(); });
  window.presentation = Object.freeze({ go, layout, inspect: () => reports, get current() { return current; }, get count() { return slides.length; }, get language() { return language; }, languages, setLanguage });
  readHash();
  layout();
  if (document.fonts) document.fonts.ready.then(layout);
  window.addEventListener("load", layout, { once: true });
})();
