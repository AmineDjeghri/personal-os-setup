# Browser rendering and startup diagnosis

Use this page for reports, existing HTML diagrams, explicitly selected browser rendering, or browser
startup failures. Structured diagrams normally use resvg; see the [diagram page](diagram.md).

## Discovery

`report.py` (`--pdf`, `--png`), `diagram.py render` and `course.py shots` share
[scripts/browser.py](../scripts/browser.py). Order: `--browser`, `CHROME_BIN`, then discovery. An
unavailable override fails instead of silently switching browsers.

| Platform | Discovery |
|---|---|
| macOS | installed apps **Helium → Brave → Chromium → Chrome → Vivaldi**, then known names on `PATH`. Edge is never chosen automatically, including by the last-resort `PATH` scan; pass it with `--browser` or `CHROME_BIN`. |
| Linux | known names on `PATH` |
| Windows | known names on `PATH`, installs under `%ProgramFiles%`, `%ProgramFiles(x86)%`, `%LOCALAPPDATA%` (Edge is a normal fallback) |

Last resort everywhere: any `PATH` executable named like a Chromium fork. If nothing is found, look
before giving up (`ls /usr/bin /opt | grep -i -E 'chrom|helium|brave|edge|vivaldi'`, `flatpak list`,
`ls /Applications`, `where /r "%ProgramFiles%" msedge.exe`) and pass `--browser`. Install nothing
implicitly. Google Chrome specifically is not required.

## Verification

Before rendering user content, `verify_browser` launches the browser once per process on an offline
page with a temporary profile and requires a valid PNG. Any launch failure, non-zero exit, timeout or
missing output stops with a message; do not loop or switch browsers automatically. Run
`python3 scripts/browser.py` (`--browser` supported) for a standalone check.

The deck's `render.mjs` uses an existing Playwright + Chromium and verifies a blank-page screenshot
before opening the deck.

## macOS startup failures

Headless Chromium still registers with macOS application services (LaunchServices, WindowServer). An
enclosing execution sandbox can deny them and abort the process (`SIGABRT` at `_RegisterApplication` /
`TransformProcessType`) before any HTML loads. This is an execution-context restriction, not a broken
computer or a missing Chrome. Switching browsers, `--disable-gpu` and Chromium's `--no-sandbox` do not
lift it. Never change OS or agent security settings automatically.

## When rendering is unavailable

1. Keep the generated HTML, JSON/SVG where applicable, and static-check results.
2. Report the selected tool and the specific failure. Do not claim visual inspection.
3. For a structured diagram, use an installed SVG renderer (resvg). For existing HTML, migrate only
   with an explicit explanation; resvg cannot interpret HTML.
4. For browser-only output, give one concrete command with the real paths to run from macOS Terminal.
