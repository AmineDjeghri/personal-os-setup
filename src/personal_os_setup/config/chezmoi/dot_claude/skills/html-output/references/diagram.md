# Diagrams: architecture and flow, rendered to PNG

Build the diagram as HTML, then render it to PNG with a headless browser. The HTML is the
source: edit it and re-render instead of redrawing an image. The look is the approved one:
tinted zones, white node cards with a colored accent and logo tile, blue request / red answer /
grey dashed lookup arrows, numbered step badges and a legend. The starter is a neutral
client / service / database / external API sample, not a requirement: replace everything, and
drop the arrow kinds, badges or chip your diagram does not need.

## Create

Resolve paths relative to the skill directory (the parent of `references/`).

```bash
python3 scripts/diagram.py new /path/to/diagram --title "Diagram title"
```

The destination must not exist. It receives `index.html` (one file, CSS inline). The starter
uses only built-in line icons, so nothing is downloaded. Add logos for your components with
`--icons simple:postgresql aws:lambda` or later with the `icons` command below.

Edit `index.html`: replace the sample zones, nodes, edges and badges. Read
[design rules](design-rules.md) first: it lists the classes, colors, the layout
recipe per diagram type (request flow, deployment topology, pipeline, C4 context) and the
geometry rules for edges.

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
an unnamed service) gets a neutral line icon (`lucide:<slug>`, or the starter sprite) on a colored tile.
Logos remain trademarks of their owners (AWS icons follow the AWS trademark guidelines). Keep
`SOURCES.md` next to the diagram.

## Check and render

```bash
python3 scripts/diagram.py check /path/to/diagram
python3 scripts/diagram.py render /path/to/diagram -o /path/to/diagram.png
```

`check` is offline: icons referenced exist, no remote URLs, nodes inside the canvas and not
overlapping, arrow markers defined, step badges unique. `render` runs the check, then takes the
screenshot with a Chromium-based browser (lookup: Browser in [SKILL.md](../SKILL.md)).
It needs no Playwright and installs nothing. Scale
defaults to 2 (a 2000x830 canvas gives a 4000x1660 PNG).

The canvas height lives in three places: `<meta name="diagram-size">`, `#canvas{height}` in the
CSS and the `svg.edges` `viewBox`. Change all three when rows are added: an element placed below
the CSS height (a legend) is clipped in the PNG while `check` still passes.

Removing or adding a card row means moving every element below it by the same amount: the `top:` of each node, band and legend, the zone heights, the edge `<path>` y values (one blue and one dashed per row), and the three canvas-height places above. A longer footer chip or legend text collides with its neighbour on the same line: widen the gap or shorten the text, then re-render.

Always open the PNG and look at it: `check` does not catch a wrapped title, an arrow that
crosses a card, a badge sitting on a label or a legend cut off at the bottom edge. Fix, re-render, look again. Say the PNG was
not rendered only after searching for a browser as above.

When running as root (containers, CI), Chromium refuses to start without `--no-sandbox`; `render` then reports
"did not produce a screenshot" and an old PNG at the same path stays in place. Point `--browser` at a 2-line
wrapper script that `exec`s the browser with `--no-sandbox "$@"`, and check the PNG's mtime changed before
looking at it.

## Deliver

Keep `index.html` and `icons/` together as the source and put the PNG where it is used.
Describe the diagram in the alt text of the image (the numbered steps, in order). Run the
destination repository's own checks when adding files to it.
