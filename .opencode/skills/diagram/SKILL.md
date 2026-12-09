---
name: diagram
description: >
  House-style diagrams and slide decks. Use for any architecture,
  flow, C4, AWS, Kubernetes, sequence, entity or boxes-and-arrows picture, when a
  doc needs one, or a talk needs slides.
---

# Diagram

One way to draw: an SVG in the Electra palette that renders on a light or a dark
page. Prose around the picture follows `pe-experiments:prose` if installed, else run `vale` on it, else proofread it by hand.

## Rules

- **SVG, except sequence and entity diagrams.** Those stay Mermaid: the layout is the content.
- **Transparent background.** The page color shows through on both themes.
- **One file, two themes.** Light palette plus a `prefers-color-scheme` override.
- **Viewers that ignore the override get light.** Nobody gets a black diagram.
- **Small arrowheads, always.** The template markers set the size.
- **Boxes and arrows use the Brand Book palette.** Colors come from the tables in
  `references/style.md`, nothing else.
- **Color coding comes from the extended palette.** One hue per system across a
  picture. Environment colors are reserved.
- **C4 uses the default C4 colors.** Structurizr shapes, Electra fonts, and arrows.
- **Kubernetes uses the official icons and their blue.** Heptagon, white glyph, short
  kind name. Lanes, bands and arrows share the icon blue, never the Electra teal.
- **AWS follows the AWS Architecture Icons conventions.** Groups, icons, label cards.
- **The source travels with the picture.** A rendered SVG or PNG gets its source in a
  toggle below. A Mermaid block is its own source, no toggle.
- **Every SVG caption ends `Arrows point from caller to callee.`** Queue
  diagrams: `publisher to consumer`.
- **Sequence captions end `Solid arrows are calls, dashed arrows are replies.`**
- **Connectors are horizontal or vertical.** A diagonal line is a layout bug.
- **A change to an existing system draws only the new or changed parts.** Add
  the one hop they touch. Landscape and context kinds show the whole scope.
- **Shapes sit on the 8 pixel grid, arrow vertices and text anchor x on its
  half.** `scripts/layout.py` fails the build on a miss.
- **`layout.py` caps a drawing at 400 elements.**
  Past that it refuses the drawing: split it into two drawings.
- **Only `glyph()` and `class="icon"` groups carry a `transform`**, and each
  holds no nested group. Write every other coordinate absolute: `layout.py`
  fails a `transform` anywhere else, step badges included. A group classed
  `step` and also `icon` or `glyph` is a step badge.

## Kinds

| Kind | Template | When |
|---|---|---|
| Boxes and arrows | `assets/templates/boxes-prose-pipeline.svg` | Lanes of actors, one focal box, a few surfaces |
| C4 system landscape | `assets/templates/c4-landscape-electra.svg` | Every system of the enterprise and its people |
| C4 context | `assets/templates/c4-context-eta.svg` | One system, its users and neighbors |
| C4 container | `assets/templates/c4-container-eta.svg` | Containers inside one system boundary |
| C4 component | `assets/templates/c4-component-eta.svg` | Components inside one container |
| C4 dynamic | `assets/templates/c4-dynamic-eta.svg` | Numbered steps of one scenario |
| C4 deployment | `assets/templates/c4-deployment-eta.svg` | Containers mapped to nodes, `xN` counts |
| C4 microservices and queues | `assets/templates/c4-microservices-queues.svg` | Pipes for streams and queues, workers |
| C4 notation sheet | `assets/templates/c4-notation-sheet.svg` | Every shape, color and relationship style |
| AWS architecture | `assets/templates/aws-realm.svg` | Account, VPC, subnet tiers, service icons |
| Kubernetes | `assets/templates/k8s-eta-namespace.svg` | One namespace, official resource icons |
| Sequence | Mermaid `sequenceDiagram` block | Call order between participants |
| Entity | Mermaid `erDiagram` block | Data model, new or changed fields only |

`python3 scripts/templates.py assets/templates` regenerates every template. The checks live
in `scripts/tests/test_layout.py`, `scripts/tests/test_deck_tokens.py` and
`scripts/tests/test_render.py`.

Slide decks use their own HTML template, `assets/deck/template.html`, see `references/deck.md`.

## Procedure

`<skill-dir>` is the directory of this skill. The work happens next to the
doc, so scripts run by full path.

1. **Pick the kind** from the table. Sequence or entity: write the Mermaid block, then
   skip to step 5.
2. **Copy the template** to `diagrams/<kebab-name>.svg` next to the doc and edit it.
   1000-unit wide canvas, height to content, laid out per the rules.
3. **Validate:** `xmllint --noout <file>.svg`, then
   `python3 <skill-dir>/scripts/layout.py <file>.svg` for the spacing rules in
   `references/style.md`. Both must exit 0.
4. **Render both themes and look at them:**
   `python3 <skill-dir>/scripts/render.py <file>.svg --out <dir>` writes
   `<stem>-light.png`, `<stem>-dark.png` and resolved `<stem>-<theme>.svg`
   copies. It needs `rsvg-convert` (`brew install librsvg`). The resolved SVG
   files are previews only: they lose the theme switch, so never ship them.
   Open both PNG files before declaring done.
5. **Caption and source** per the rules. The toggle is
   `<details><summary>SVG source</summary>`.
6. **Notion target:** publish through the `notion` skill, which owns uploads. Check
   the SVG in Notion dark mode once. If the override does not fire, ship the light
   and dark PNG files side by side instead.

The stylesheet is `assets/electra.css`, read by `scripts/templates.py` at run time and
copied into every SVG but `aws-realm.svg`, which carries `AWS_CSS` from that script.
Edit the file, never a copy.

## Style

Palette, classes, C4, Kubernetes and AWS colors, spacing and geometry: `references/style.md`.
`assets/electra.css` and `scripts/templates.py` hold the values and win on a conflict.

## Gotchas

- **`librsvg` renders CSS variables black.** Every preview goes through `render.py`.
- **A single PNG breaks on the other theme.** A PNG has no theme: export one per theme, on the
  page color, when a PNG is needed.
- **Text laid out on `Aeonik` metrics overflows where the font is missing.** `Aeonik` is licensed
  and falls back to a system sans, so geometry never depends on its glyph widths.
- **`render.py` parses `:root{` and the dark `@media` block byte-exact.** No spaces, no
  reformatting of those two lines in the stylesheet file.
- **The root declares `color-scheme:light dark`.** Without it a standalone SVG keeps a white
  canvas under the dark override, so dark cards sit on white and white text vanishes.
