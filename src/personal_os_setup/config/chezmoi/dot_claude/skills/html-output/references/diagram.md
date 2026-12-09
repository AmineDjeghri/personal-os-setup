# Diagrams: one specification, HTML, SVG and PNG

Create a fixed-layout diagram from `diagram.json`. The same generated SVG is embedded in HTML and
converted to PNG, so browser and browser-free outputs share geometry and logos. Existing hand-edited
HTML diagrams remain supported through the browser; this tool does not infer a model from arbitrary HTML.

## Create and edit

1. Read [design rules](design-rules.md) for grouping, colors, typography and edge routing.
2. Discover local capabilities once: `python3 scripts/diagram.py capabilities`. This checks local
   executables and macOS permissions; it launches no browser, installs nothing and makes no network call.
3. Create a starter:

   ```bash
   python3 scripts/diagram.py new /path/to/diagram --title "Architecture"
   ```

4. Edit `diagram.json`, then regenerate the derived files:

   ```bash
   python3 scripts/diagram.py build /path/to/diagram
   python3 scripts/diagram.py check /path/to/diagram
   ```

`diagram.json` is the editable source. `diagram.svg` and `index.html` are generated artifacts; edits to
them are overwritten by `build` or `render`. The starter needs no downloaded icons. Do not edit three
canvas heights independently: JSON `width` and `height` control every output.

## Specification (version 1)

| Field | Content |
|---|---|
| `version`, `title`, `width`, `height` | `1`, title text, positive integer canvas dimensions in pixels |
| `subtitle` | Optional single-line text |
| `zones` | Optional list: `id`, `title`, `x`, `y`, `width`, `height`; optional `color`, `icon`, `dashed` |
| `nodes` | List: same box fields; optional `caption`, `color`, `icon`, `dashed` |
| `edges` | List: `kind` (`request`, `answer`, `data`) and `points` (`[[x,y], ...]`); optional `badge` |
| `badge` | `text`, `x`, `y` (circle center); badge texts must be unique |
| `labels` | Optional list: `text`, `x`, `y` (text baseline), optional `size` |
| `legend` | Optional object: `x`, `y`; shows only edge kinds used |

Colors: `platform`, `cloud`, `workload`, `data`, `external`, `client`. Box coordinates use the top-left
corner. Edge segments are horizontal or vertical, endpoints touch node sides and paths cannot cross
node interiors. A node needs at least 180x90 pixels. IDs are unique across nodes and zones. Unknown
fields fail explicitly, so a misspelled field cannot silently disappear from the result.

An `icon` is a relative local SVG path, for example `"icon": "icons/postgresql.svg"`. Logos are embedded
with their actual SVG geometry; they are never redrawn. Widen a card when adding a logo (its text starts
100px from the left). Logos must be passive self-contained SVGs with a `viewBox` or numeric dimensions.
External references, scripts, document entities and embedded stylesheets are rejected. Use an upstream
presentation-attribute variant when a logo relies on a stylesheet; do not silently change its branding.

## Icons

Logos are downloaded on demand into the diagram's `icons/` and recorded, with the pinned
source, in `icons/SOURCES.md`:

```bash
python3 scripts/diagram.py icons /path/to/diagram simple:kubernetes aws:sqs aws:logo simple:terraform
```

Use the first source that has the logo:

1. `simple:<slug>`: [Simple Icons](https://github.com/simple-icons/simple-icons) (26k stars, CC0,
   pinned to a release). Monochrome, so known brand colors are applied (PostgreSQL, Terraform,
   Kubernetes, Redis, Docker, Grafana, JFrog, Helm...); an unlisted slug gets a neutral dark color. It no longer carries AWS service logos.
2. `aws:<service>` / `logos:<slug>`: [gilbarbara/logos](https://github.com/gilbarbara/logos)
   (6.8k stars, CC0, pinned to a commit). Full-color logos, including the AWS service icons
   (`aws:lambda`, `aws:s3`, `aws:dynamodb`, `aws:eventbridge`, `aws:sqs`, `aws:api-gateway`...) and
   `aws:logo` for the AWS mark. `logos:<slug>` takes any file name from its `logos/` folder.
3. `devicon:<slug>`: [devicon](https://github.com/devicons/devicon) (11.9k stars, MIT, pinned to a
   commit), original variant.
4. `lucide:<slug>`: [Lucide](https://github.com/lucide-icons/lucide) (26k stars, ISC, pinned to a
   release). Neutral line icons for a component with no public logo (`lucide:database`,
   `lucide:server`, `lucide:globe`, `lucide:user`). Saved as `lucide-<slug>.svg`.
5. Still missing: look in another **popular, maintained** repository and pass its raw file with
   `url:<name>=https://raw.githubusercontent.com/<owner>/<repo>/<commit>/<path>.svg`. Popular means
   thousands of stars and recent commits, with a license that allows reuse. Check both with
   `gh api repos/<owner>/<repo>`. Do not use a small or abandoned repository, even if it has the
   exact icon; pick a neighbouring logo from a popular one, or a neutral line icon, instead. Pin a
   commit, never a branch.

Do not draw or approximate a logo. A component with no public logo (an internal API, a client,
an unnamed service) can use a neutral line icon (`lucide:<slug>`), referenced by its local SVG path.
Logos remain trademarks of their owners (AWS icons follow the AWS trademark guidelines). Keep
`SOURCES.md` next to the diagram.

## Check and render

```bash
python3 scripts/diagram.py render /path/to/diagram -o /path/to/diagram.png
```

On macOS, Linux and Windows, structured-diagram `--renderer auto` prefers the first installed SVG converter: **resvg →
rsvg-convert**. If none is installed it uses the browser path with its isolated-page verification. In auto mode, an explicit `--browser` or `CHROME_BIN`
selects the browser path; an explicit `--renderer resvg` still selects resvg. Use `--renderer browser` or `--renderer resvg` to select deliberately; unavailable choices
fail without silently switching tools. A selected tool that fails verification stops the run, without
retrying other tools.

Each graphics renderer first converts a tiny local SVG and checks the new PNG dimensions. It then
renders `diagram.svg` into a fresh temporary PNG, verifies its dimensions, and publishes it to the
requested path. Existing output survives a failed render. Default scale is 2. Reduce `--scale` for
large canvases; output over 100 million pixels is rejected before rasterization.

`resvg` is the preferred optional tool for static SVG diagrams, including SVG logos and text. It needs
no browser or desktop application registration. It renders SVG, **not arbitrary HTML/CSS/JavaScript**.
Use an existing supported converter before proposing an installation; never install implicitly.
Tool installation requires the user's approval and the applicable pre-install audit. On macOS an
approved example is `brew install resvg`; installation is setup, not part of every render. Capability
checks are short local scripts; image rasterization uses the graphics tool, not model tokens.

`check` catches schema errors, missing/unsafe icons, node overlap, off-canvas boxes, disconnected edge
endpoints, paths crossing cards and duplicate badges. It does not measure rendered text or detect every
label collision. Always open the new PNG, inspect the entire image, fix the JSON and re-render. Never
weaken a failed check into a warning just to obtain an image.

## Existing HTML diagrams

A directory with only `index.html` continues through the browser renderer and the original HTML layout
checks. SVG converters do not render arbitrary HTML. If browser startup is blocked, either deliberately
recreate the diagram as `diagram.json`, preserving its content and real logos, or retain the HTML and
report that PNG rendering is unavailable. Do not silently drop unsupported content during migration.
See the [browser guidance](browser.md) for macOS service denials. Linux root browser launches
receive Chromium's required `--no-sandbox`; it does not remove an enclosing macOS sandbox.

## Deliver

Keep `diagram.json`, generated `diagram.svg`, `index.html` and `icons/` together. Put the PNG where it is
used. Describe the flow in image alt text, including numbered steps when present. Run the destination
repository's checks when adding the output to a repository. Report which renderer was used and whether
the PNG was visually inspected.
