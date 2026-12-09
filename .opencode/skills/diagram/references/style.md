# Diagram style

Exact colors live in `assets/electra.css` (light and dark variables, C4 and
Kubernetes classes) and the `AWS` map in `scripts/templates.py`. This page maps each
role to its token and class.

## Electra palette

Brand Book 2026 tokens. Bright teal decorates and never carries text on the
light page.

| Role | Variable | Brand token |
|---|---|---|
| Failure | `--bad` | Red at Electra tone, production |
| Warning | `--warn` | Orange at Electra tone, staging |
| Success | `--ok` | Green at Electra tone, sandbox |
| Mark (highlight) | `--mark` | Bright teal |
| Pale band | `--pale` | Pale teal |
| Accent stroke (teal) | `--teal` | Charging teal, Bright teal |
| Accent text | `--teal-text` | Charging gradient end, Bright teal |
| Ink (filled box) | `--ink` | Dark teal, Charging teal |
| Info | `--blue` | Metabase hue at Electra tone |
| Card (label background) | `--card` | Notion page color |
| Surface (box fill) | `--surface` | Neutral 10, Dark teal |
| Muted text | `--muted` | Neutral 50, Neutral 40 |
| Text | `--text` | Black teal, Neutral 10 |

Classes:

- **Boxes:** `.box.teal`, `.box.warn`, `.box.bad`, `.box.ok`, `.box.blue`, `.box.fill`,
  `.box.ghost`.
- **Arrows:** `.arrow.teal`, `.arrow.warn`, `.arrow.bad`, `.arrow.ok`.
- **Zones:** `.zone` and `.zone.ok` for a dashed blast-radius frame.
- **Text:** `.t-teal`, `.t-warn`, `.t-bad`, `.t-ok`.

## Extended palette

The Authentik icon recolor derived these hues from the Brand Book and the design
system. Each is the vendor's hue at the Electra tone: teal 600 on the light page,
teal 400 on the dark one. Never use them as decoration. The `Info` token `--blue`
doubles as the Metabase hue.

| Hue | Variable | Source |
|---|---|---|
| Gold | `--gold` | Warm accent at Electra tone |
| Sky | `--sky` | Alpitronic |
| Steel | `--steel` | Sentinel |
| Violet | `--violet` | Voltalis |
| Indigo | `--indigo` | Airbyte |
| Grey | `--grey` | Neutral vendors |

- **Red, orange and green only ever mean** production, staging and sandbox, or
  failure, warning and success.
- **Warm vendor hues collapse to grey.** A warm hue reads as an environment.
- **Classes:** each hue has `.box.<hue>`, `.arrow.<hue>` and `.t-<hue>`.
- **Markers:** each hue has an `arr-<hue>` marker.

## Spacing and sizing

`scripts/layout.py` owns the grid, inner padding, text clearance and shape gaps,
and prints the exact miss. Box sizes and icon-node offsets are checked by eye.

- **Grid.** Box sizes and the canvas sit on the grid too. Gaps are one, two or three
  grid steps.
- **Box.** 48 tall title-only, 64 with a subtitle. Width is text width plus 16 a side.
- **Label.** Sits just above its arrow; `scripts/layout.py` checks the clearance.
- **Lane and band.** 16 lane padding, 16 band inset.
- **Icon nodes.** Name 16 below the icon, detail 32 below.
- **Columns.** Pitch is the widest label plus at least 16.
- **Caption.** `caption()` in `scripts/templates.py` sets its font and offsets.

## C4 colors

| Element | Class |
|---|---|
| Person | `.c4-person` |
| Software system | `.c4-system` |
| Container | `.c4-container` |
| Component | `.c4-component` |
| External system | `.c4-ext` |
| External person | `.c4-extperson` |
| Deployment node | `.c4-node` |
| Boundary | `.c4-bound` |
| Relationship | `.arrow.c4`, `.t-c4` |

C4 elements stack, centered: icon, bold name, `[Type: Technology]`, description.
The icon sits over the name, as in C4-PlantUML and Structurizr.

## Kubernetes colors

| Element | Class |
|---|---|
| Resource heptagon | `.k8s-hep`, glyph `.k8s-g`, kind label `.k8s-l` |
| Relationship | `.arrow.k8s` |
| Cluster lane | `.lane.k8s` |
| Namespace band | `.band.k8s` |

Kind abbreviations: the `K8S` map in `scripts/templates.py`.

## AWS colors

AWS Architecture Icons colors, keyed in the `AWS` map of `scripts/templates.py`.

| Scope | Key | Glyph or members |
|---|---|---|
| Security icon | `security` | Secrets Manager |
| Compute icon | `compute` | EKS, ECS, Lambda |
| Request path | `path` | orange arrow |
| Public subnet | `public` | lock |
| Storage icon | `storage` | S3 |
| Private subnet | `private` | lock |
| VPC group | `vpc` | cloud |
| Networking icon | `network` | ELB, NAT, endpoint |
| Database icon | `database` | Aurora, ElastiCache |
| Account group | `account`, dashed | home |
| Other calls | `other` | gray arrow |

## Typography and geometry

Sizes, strokes and dashes live in `assets/electra.css` and the `scripts/templates.py`
helpers below. Spacing, box size and offsets live in the spacing and sizing section.

| Element | Owner | Placement |
|---|---|---|
| Labels | `svg` in `electra.css` | Fixed width |
| Captions | `.t-sans`, `caption()` | Sans |
| Section labels | `.lbl` | Uppercase |
| Box | `.box`, `box()` | Focal box `.box.teal` |
| Lane | `.lane` | Dashed, no fill |
| Band | `.band` | Pale fill, no stroke |
| Arrow | `.arrow`, `.mk` markers | Secondary call `.arrow.thin` |
| Glyph | `glyph()` | Boxes and AWS: top right |
| Kubernetes icon | `heptagon()`, `k8s_node()` | Name and detail below |
| C4 person and robot | `c4_person()` | |
| C4 cylinder and pipe | `c4_shape()` | Cylinder text below the lid, pipe horizontal |
| Deployment node | `.c4-node`, `c4_node()` | Bold name top left, `xN` top right |
| AWS icon | `aws_node()` | Label card to its right |
