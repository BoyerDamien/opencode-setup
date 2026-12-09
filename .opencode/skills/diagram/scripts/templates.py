#!/usr/bin/env python3
"""Generate the showroom SVGs: boxes-and-arrows, the C4 family, AWS, Kubernetes.

Rulings baked in (2026-10-11): transparent background (the Notion page color shows
through), small arrowheads (5-unit tips), AWS diagrams follow the AWS Architecture
Icons conventions, C4 uses the default C4 colors with Structurizr shape proportions
(person, robot, cylinder, pipe, folder, browser, mobile, component, hexagon) and the
icon centered above the name (C4-PlantUML and Structurizr both do that), Kubernetes
resources use the official community icon conventions (blue heptagon, white glyph,
abbreviation). Text ink is --text in assets/electra.css.
Usage: templates.py <out_dir>, assets/templates for the shipped copies.
"""
import argparse
import math
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import layout  # noqa: E402

ELECTRA_CSS = (pathlib.Path(__file__).resolve().parent.parent / "assets" / "electra.css").read_text().strip().strip()

MARKERS = "\n".join(
    f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path class="mk {cls}" d="M0,0 L10,5 L0,10 z"/></marker>'
    for mid, cls in (("arr", ""), ("arr-teal", "teal"), ("arr-warn", "warn"), ("arr-c4", "c4"), ("arr-k8s", "k8s"), ("arr-bad", "bad"), ("arr-ok", "ok"),
                    ("arr-blue", "blue"), ("arr-sky", "sky"), ("arr-steel", "steel"), ("arr-indigo", "indigo"), ("arr-violet", "violet"), ("arr-gold", "gold"), ("arr-grey", "grey")))

GLYPHS = {
    "terminal": '<path d="M1 3 l5 4.5 -5 4.5 M8 13 h7"/>',
    "chat": '<path d="M2 2 h12 a2 2 0 0 1 2 2 v6 a2 2 0 0 1 -2 2 h-7 l-4 3 v-3 h-1 a2 2 0 0 1 -2 -2 v-6 a2 2 0 0 1 2 -2z"/>',
    "hex": '<path d="M8 1 l6 3.5 v7 l-6 3.5 -6 -3.5 v-7z M5.5 6 L3.5 8 5.5 10 M10.5 6 L12.5 8 10.5 10"/>',
    "clock": '<circle cx="8" cy="8" r="6.5"/><path d="M8 4 v4 l3 2"/>',
    "db": '<ellipse cx="8" cy="4" rx="6" ry="2.5"/><path d="M2 4 v8 a6 2.5 0 0 0 12 0 v-8 M2 8 a6 2.5 0 0 0 12 0"/>',
    "cloud": '<path d="M5 13 h8 a3 3 0 0 0 0 -6 a4 4 0 0 0 -8 -1 a3.5 3.5 0 0 0 0 7z"/>',
    "shield": '<path d="M8 1.5 l5.5 2 v4.5 c0 3 -2.5 5.5 -5.5 6.5 c-3 -1 -5.5 -3.5 -5.5 -6.5 v-4.5z M5.5 8 l2 2 3.5 -3.5"/>',
    "cube": '<path d="M8 1.5 l6 3.25 v6.5 l-6 3.25 -6 -3.25 v-6.5z M2 4.75 L8 8 l6 -3.25 M8 8 v6.5"/>',
    "cycle": '<path d="M3.5 7 a4.5 4.5 0 0 1 8.5 -2.5 M12.5 9 a4.5 4.5 0 0 1 -8.5 2.5 M12 2 v2.5 h-2.5 M4 14 v-2.5 h2.5"/>',
    "net": '<circle cx="8" cy="8" r="2.2"/><path d="M8 5.8 V2 M8 10.2 V14 M5.8 8 H2 M10.2 8 H14"/>',
    "ingress": '<path d="M1 8 h6 M5 5.5 l2.5 2.5 -2.5 2.5 M9 2 h6 v12 h-6"/>',
    "doc": '<path d="M3.5 1.5 h6 l3 3 v10 h-9z M9.5 1.5 v3 h3 M6 8 h4 M6 11 h4"/>',
    "lock": '<rect x="3" y="7" width="10" height="7" rx="1.5"/><path d="M5.5 7 v-2.5 a2.5 2.5 0 0 1 5 0 v2.5"/>',
    "crd": '<path d="M8 1.5 l5.5 3 v7 l-5.5 3 -5.5 -3 v-7z M8 5 v6 M5 8 h6"/>',
    "scale": '<path d="M2 14 L14 2 M2 14 v-5 M2 14 h5 M14 2 h-5 M14 2 v5"/>',
    "queue": '<path d="M2 5 h9 M2 8 h9 M2 11 h9 M11 3 l3 5 -3 5"/>',
    "bolt": '<path d="M9 1 L3 9 h5 l-1 6 6 -8 h-5z"/>',
    "map": '<path d="M1.5 4 l4 -2 5 2 4 -2 v10 l-4 2 -5 -2 -4 2z M5.5 2 v10 M10.5 4 v10"/>',
    "card": '<rect x="1.5" y="3" width="13" height="10" rx="1.5"/><path d="M1.5 6.5 h13 M4 10.5 h3"/>',
    "bell": '<path d="M4 11 V7 a4 4 0 0 1 8 0 v4 l1.5 2 h-11z M6.5 14.5 a1.5 1.5 0 0 0 3 0"/>',
    "globe": '<circle cx="8" cy="8" r="6.5"/><path d="M1.5 8 h13 M8 1.5 c-3 3 -3 10 0 13 c3 -3 3 -10 0 -13"/>',
    "phone": '<rect x="4" y="1.5" width="8" height="13" rx="1.5"/><path d="M7 12.5 h2"/>',
    "box": '<rect x="2" y="2" width="12" height="12" rx="1"/>',
}


def svg_open(w, h, label, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{label}">\n<title>{title}</title>\n')


def glyph(name, x, y, cls="", scale=1):
    s = f" scale({scale})" if scale != 1 else ""
    return f'<g class="glyph {cls}" transform="translate({x} {y}){s}">{GLYPHS[name]}</g>'


def head(w, h, label, title):
    return svg_open(w, h, label, title) + f"<style>\n{ELECTRA_CSS}\n</style>\n<defs>\n{MARKERS}\n</defs>"


def caption(y, text):
    """Caption baseline sits 28 below the lowest drawing; the canvas ends 20 below the caption."""
    return f'<text x="16" y="{y}" class="t-muted t-sans" style="font-size:14px">{text}</text>'


def _size(cls):
    return layout._font(cls, "")[0]


def _block(lines):
    """Baselines for stacked (text, class, gap) lines so the block is centered on 0."""
    tops, y = [], 0.0
    for i, (_, cls, gap) in enumerate(lines):
        y += gap if i else 0
        tops.append(y)
    first, last = _size(lines[0][1]), _size(lines[-1][1])
    top, bottom = tops[0] - 0.75 * first, tops[-1] + 0.25 * last
    mid = (top + bottom) / 2
    return [round((t - mid) * 2) / 2 for t in tops]


def box(x, y, w, h, title, sub=None, cls="", tcls="", scls="t-muted", g=None, gcls=""):
    cx = x + w / 2
    out = [f'<rect class="box {cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="8"/>']
    lines = [(title, tcls, 0)] + ([(sub, scls, 20)] if sub else [])
    for (text, c, _), b in zip(lines, _block(lines)):
        out.append(f'<text x="{cx}" y="{y + h / 2 + b:g}" text-anchor="middle" class="{c}">{text}</text>')
    if g:
        out.append(glyph(g, x + w - 24, y + h / 2 - 8, gcls))
    return "\n".join(out)


def boxes_svg():
    o = [head(1000, 368,
              "An author or agent writes through the prose skill; hooks run Vale and a judge before text reaches a PR, Slack, Linear or Notion",
              "Prose pipeline: one skill, one gate, four surfaces"),
         '<text x="16" y="32" class="t-muted lbl">WRITERS</text>',
         '<rect class="lane" x="16" y="48" width="200" height="144" rx="12"/>',
         box(32, 64, 168, 48, "engineer"), box(32, 128, 168, 48, "agent"),
         '<path class="arrow teal" d="M216 120 H270"/>',
         '<text x="272" y="32" class="t-teal lbl">ONE SKILL</text>',
         '<rect class="box teal" x="272" y="48" width="200" height="144" rx="8"/>',
         '<text x="372" y="103.5" text-anchor="middle" class="t-teal t-b">prose</text>',
         '<text x="372" y="125.5" text-anchor="middle" class="t-muted t-s">register · shape · wording</text>',
         '<text x="372" y="143.5" text-anchor="middle" class="t-muted t-s">calls diagram · notion</text>',
         '<path class="arrow teal" d="M472 120 H526"/>',
         '<text x="528" y="32" class="t-muted lbl">ONE GATE</text>',
         '<rect class="box" x="528" y="48" width="200" height="144" rx="8"/>',
         '<text x="628" y="94.5" text-anchor="middle" class="t-b">hooks</text>',
         '<text x="628" y="116.5" text-anchor="middle" class="t-muted t-s">Vale on the text</text>',
         '<text x="628" y="134.5" text-anchor="middle" class="t-muted t-s">judge on the shape</text>',
         '<text x="628" y="152.5" text-anchor="middle" class="t-muted t-s">deny → rewrite</text>',
         '<path class="arrow" d="M728 120 H782"/>',
         '<text x="784" y="32" class="t-muted lbl">SURFACES</text>',
         '<rect class="lane" x="784" y="48" width="200" height="272" rx="12"/>',
         box(800, 64, 168, 48, "PR body · comment"), box(800, 128, 168, 48, "Slack message"),
         box(800, 192, 168, 48, "Linear issue"), box(800, 256, 168, 48, "Notion page"),
         '<rect class="band" x="16" y="216" width="712" height="40" rx="8"/>',
         '<text x="32" y="240.5" class="t-teal t-b">Style source</text><text x="160" y="240.5" class="t-muted">electra-devex prose package · one Vale config for every repo and hook</text>',
         '<text x="16" y="348" class="t-muted t-sans" style="font-size:14px">Every <tspan class="t-teal t-b">teal line</tspan> is the paved road. Text that skips it meets the same gate anyway. Arrows point from caller to callee.</text>',
         "</svg>"]
    return "\n".join(o) + "\n"


# C4: default colors, Structurizr proportions, icon above the name as in C4-PlantUML.
def c4_text(cx, y0, kind, title, sub, desc, g, big):
    t, t2, gc = ("t-k", "t-k2", "k") if kind == "component" else ("t-w", "t-w2", "w")
    ts = ' style="font-size:16px"' if big else ""
    out = []
    if g:
        out.append(glyph(g, cx - 8, y0, gc))
        y0 += 26
    out.append(f'<text x="{cx}" y="{y0 + 14:g}" text-anchor="middle" class="{t} t-b"{ts}>{title}</text>')
    if sub:
        out.append(f'<text x="{cx}" y="{y0 + 32:g}" text-anchor="middle" class="{t2} t-s">{sub}</text>')
    for i, line in enumerate(desc):
        out.append(f'<text x="{cx}" y="{y0 + 54 + 18 * i:g}" text-anchor="middle" class="{t2} t-s">{line}</text>')
    return out


def c4_block_h(g, sub, desc):
    return (26 if g else 0) + 20 + (18 if sub else 0) + (6 + 18 * len(desc) if desc else 0)


def c4_shape(shape, x, y, w, h, kind, title, sub="", desc=(), g=None, big=False):
    """One C4 element. shape in box, rounded, cylinder, pipe, hexagon, folder, browser,
    mobile, component, circle, ellipse, diamond. Colors by kind: person, system,
    container, component, ext, extperson, node."""
    cx, cls = x + w / 2, f"c4-{kind}"
    need = c4_block_h(g, sub, desc) + 4
    if h < need:
        raise ValueError(f"{title}: box height {h} under the {need} its text needs")
    top_pad = bottom_pad = 0
    out = []
    if shape == "box":
        out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="2"/>')
    elif shape == "rounded":
        out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="8"/>')
    elif shape == "cylinder":
        ry = round(h * 0.09)
        out.append(f'<path class="{cls}" d="M{x} {y + ry} a{w / 2:g} {ry} 0 0 0 {w} 0 a{w / 2:g} {ry} 0 0 0 -{w} 0 v{h - 2 * ry} a{w / 2:g} {ry} 0 0 0 {w} 0 v-{h - 2 * ry}"/>')
        top_pad = ry
    elif shape == "pipe":
        rx = round(w * 0.05)
        out.append(f'<path class="{cls}" d="M{x + rx} {y} a{rx} {h / 2:g} 0 0 1 0 {h} a{rx} {h / 2:g} 0 0 1 0 -{h} h{w - 2 * rx} a{rx} {h / 2:g} 0 0 1 0 {h} h-{w - 2 * rx}"/>')
    elif shape == "hexagon":
        d = h / 4
        out.append(f'<polygon class="{cls}" points="{x + d:g},{y} {x + w - d:g},{y} {x + w},{y + h / 2:g} {x + w - d:g},{y + h} {x + d:g},{y + h} {x},{y + h / 2:g}"/>')
    elif shape == "folder":
        out.append(f'<rect class="{cls}" x="{x + 8}" y="{y}" width="{8 * round(w / 24)}" height="24" rx="6"/>')
        out.append(f'<rect class="{cls}" x="{x}" y="{y + 16}" width="{w}" height="{h - 16}" rx="4"/>')
        top_pad = 16
    elif shape == "browser":
        bar = 24
        out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{bar}" rx="6" fill="#000" fill-opacity=".18"/>')
        out.append("".join(f'<circle cx="{x + 12 + 12 * i}" cy="{y + 12}" r="3.5" fill="#fff" fill-opacity=".7"/>' for i in range(3)))
        out.append(f'<rect x="{x + 48}" y="{y + 7}" width="{w - 56}" height="10" rx="3" fill="#fff" fill-opacity=".3"/>')
        top_pad = bar
    elif shape == "mobile":
        out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>')
        out.append(f'<rect x="{cx - 16:g}" y="{y + 8}" width="32" height="4" rx="2" fill="#fff" fill-opacity=".6"/>')
        out.append(f'<circle cx="{cx:g}" cy="{y + h - 12}" r="6" fill="none" stroke="#fff" stroke-opacity=".6" stroke-width="1.5"/>')
        top_pad, bottom_pad = 8, 24
    elif shape == "component":
        out.append(f'<rect class="{cls}" x="{x + 8}" y="{y}" width="{w - 8}" height="{h}" rx="2"/>')
        out.append(f'<rect class="{cls}" x="{x}" y="{y + 8}" width="16" height="8"/>')
        out.append(f'<rect class="{cls}" x="{x}" y="{y + 24}" width="16" height="8"/>')
        cx = x + w / 2 + 4
    elif shape == "circle":
        out.append(f'<circle class="{cls}" cx="{cx:g}" cy="{y + h / 2:g}" r="{min(w, h) / 2:g}"/>')
    elif shape == "ellipse":
        out.append(f'<ellipse class="{cls}" cx="{cx:g}" cy="{y + h / 2:g}" rx="{w / 2:g}" ry="{h / 2:g}"/>')
    elif shape == "diamond":
        out.append(f'<polygon class="{cls}" points="{cx:g},{y} {x + w},{y + h / 2:g} {cx:g},{y + h} {x},{y + h / 2:g}"/>')
    else:
        raise ValueError(shape)
    y0 = y + top_pad + (h - top_pad - bottom_pad - c4_block_h(g, sub, desc)) / 2
    return "\n".join(out + c4_text(cx, y0, kind, title, sub, desc, g, big))


def c4_person(x, body_top, w, name, sub, kind="person", robot=False):
    """Structurizr proportions snapped to the grid. Body w x 0.55w, head 0.36w above the body
    top, so a person and a robot share one footprint: w wide, 0.91w tall."""
    h, top = 8 * round(w * 0.55 / 8), 8 * round(w * 0.36 / 8)
    cx, cls = x + w / 2, f"c4-{kind}"
    stroke = {"person": "#073B6F", "extperson": "#5A5A5A"}.get(kind, "#073B6F")
    out = []
    if robot:
        hw = 16 * round(w / 2.2 / 16)
        out.append(f'<rect class="{cls}" x="{cx - hw / 2:g}" y="{body_top - top}" width="{hw}" height="{top}" rx="{round(w * 0.067)}"/>')
        out.append(f'<rect class="{cls}" x="{cx - hw / 2 - 8:g}" y="{body_top - top + 16}" width="{hw + 16}" height="8" rx="4"/>')
        out.append(f'<rect class="{cls}" x="{x}" y="{body_top}" width="{w}" height="{h}" rx="{round(w * 0.067)}"/>')
    else:
        r = round(top * 0.5625)
        out.append(f'<circle class="{cls}" cx="{cx:g}" cy="{body_top - top + r}" r="{r}"/>')
        out.append(f'<rect class="{cls}" x="{x}" y="{body_top}" width="{w}" height="{h}" rx="{round(w * 0.156)}"/>')
    out.append(f'<path class="c4-arm" stroke="{stroke}" d="M{x + 8 * round(0.2 * w / 8)} {body_top + h / 2:g} V{body_top + h} M{x + w - 8 * round(0.2 * w / 8)} {body_top + h / 2:g} V{body_top + h}"/>')
    b1, b2 = _block([(name, "t-w t-b", 0), (sub, "t-w2 t-s", 18)])
    out.append(f'<text x="{cx:g}" y="{body_top + h / 2 + b1:g}" text-anchor="middle" class="t-w t-b">{name}</text>')
    out.append(f'<text x="{cx:g}" y="{body_top + h / 2 + b2:g}" text-anchor="middle" class="t-w2 t-s">{sub}</text>')
    return "\n".join(out)


PW = 176  # person width; body 96 tall, head 64 above the body top


def c4_node(x, y, w, h, name, sub, instances=None):
    """Deployment node: card-colored box, name and [type: tech] top left, instance count top right.
    The header takes 48; children start 56 below the node top, 16 in from each side."""
    out = [f'<rect class="c4-node" x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/>',
           f'<text x="{x + 16}" y="{y + 24}" class="t-b">{name}</text>',
           f'<text x="{x + 16}" y="{y + 40}" class="t-muted t-s">{sub}</text>']
    if instances:
        out.append(f'<text x="{x + w - 16}" y="{y + 24}" text-anchor="end" class="t-muted t-b">x{instances}</text>')
    return "\n".join(out)


def c4_bound(x, y, w, h, label, anchor="start"):
    lx = x + w if anchor == "end" else x
    return (f'<text x="{lx}" y="{y - 8}" text-anchor="{anchor}" class="t-muted lbl">{label}</text>'
            f'<rect class="c4-bound" x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>')


def rel(d, label=None, lx=None, ly=None, cls="c4", tech=None, step=None, step_left=False):
    """Relationship: path, then the label stacked over its [technology]; ly is the baseline of the
    lowest line. A dynamic step number sits above the label, or left of it with step_left."""
    out = [f'<path class="arrow {cls}" d="{d}"/>']
    top = ly - 16 if tech else ly
    if label:
        out.append(f'<text x="{lx}" y="{top}" text-anchor="middle" class="t-muted t-s">{label}</text>')
    if tech:
        out.append(f'<text x="{lx}" y="{ly}" text-anchor="middle" class="t-muted t-xs">[{tech}]</text>')
    if step is not None:
        half = max(len(label or "") * 3.3, len(tech or "") * 3 + 3)
        sx, sy = (lx - half - 16, top - 4) if step_left else (lx, top - 20)
        out.append(f'<g class="step"><circle cx="{sx:g}" cy="{sy:g}" r="8"/><text x="{sx:g}" y="{sy + 3.5:g}" text-anchor="middle">{step}</text></g>')
    return "\n".join(out)


def c4_context_svg():
    o = [head(1000, 456,
              "C4 system context: engineers and coding agents use the eta platform, which talks to GitHub, AWS, Linear, Incident.io and Slack",
              "eta: system context"),
         c4_person(16, 80, PW, "Engineer", "[Person]"),
         c4_person(16, 312, PW, "Coding agent", "[Person · bot]", robot=True),
         rel("M192 128 H318", "uses", 256, 122, tech="CLI · Slack"),
         rel("M192 360 H318", "uses", 256, 354, tech="CLI"),
         c4_shape("box", 320, 16, 296, 392, "system", "eta platform", "[Software System]", g="hex", big=True,
                  desc=("Platform API: roles, workflows,", "repositories, one audit trail")),
         c4_shape("box", 744, 16, 240, 80, "ext", "GitHub", "[External System]", g="cloud"),
         c4_shape("box", 744, 120, 240, 80, "ext", "AWS", "[External System]", g="cloud"),
         c4_shape("box", 744, 224, 240, 80, "ext", "Linear · Incident.io", "[External System]", g="cloud"),
         c4_shape("box", 744, 328, 240, 80, "ext", "Slack", "[External System]", g="chat"),
         rel("M616 56 H742", "webhooks", 680, 50),
         rel("M616 160 H742", "assume roles", 680, 154),
         rel("M616 264 H742", "issues", 680, 258),
         rel("M616 368 H742", "commands", 680, 362, cls="c4 bi"),
         caption(436, "Level 1. People and external systems around one software system. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_landscape_svg():
    o = [head(1000, 728,
              "C4 system landscape of Electra engineering: engineers and coding agents use the eta platform, on-call reads the data lake; the backend, Atlas and ems-planner sit in the same enterprise; GitHub, charging stations and the grid operator sit outside",
              "Electra engineering: system landscape"),
         c4_person(368, 80, PW, "Engineer", "[Person]"),
         c4_person(576, 80, PW, "Coding agent", "[Person · bot]", robot=True),
         c4_person(16, 552, PW, "On-call", "[Person]"),
         c4_bound(280, 224, 424, 456, "ELECTRA [ENTERPRISE]"),
         c4_shape("box", 304, 248, 376, 104, "system", "eta platform", "[Software System]", g="hex", desc=("Roles, workflows, repos",)),
         c4_shape("box", 304, 400, 160, 104, "system", "Atlas", "[Software System]", g="map", desc=("EV route planner",)),
         c4_shape("box", 520, 400, 160, 104, "system", "Backend", "[Software System]", g="box", desc=("Charging, billing",)),
         c4_shape("box", 304, 552, 160, 104, "system", "Data lake", "[Software System]", g="db", desc=("Iceberg, Athena",)),
         c4_shape("box", 520, 552, 160, 104, "system", "ems-planner", "[Software System]", g="bolt", desc=("Energy management",)),
         rel("M456 176 V246", "uses", 480, 200),
         rel("M664 176 V246", "calls", 692, 200),
         rel("M192 604 H302", "reads", 236, 598),
         rel("M600 352 V398", "deploys", 632, 380),
         rel("M520 452 H466", "routes", 492, 446),
         rel("M384 504 V550", "writes", 412, 532),
         rel("M520 604 H466", "reads", 492, 598),
         rel("M600 552 V506", "schedules", 640, 532),
         c4_shape("box", 792, 256, 192, 88, "ext", "GitHub", "[External System]", g="cloud"),
         c4_shape("box", 792, 408, 192, 88, "ext", "Charging stations", "[External System]", g="bolt"),
         c4_shape("box", 792, 560, 192, 88, "ext", "Grid operator", "[External System]", g="globe"),
         rel("M680 300 H790", "webhooks", 748, 294),
         rel("M680 452 H790", "OCPP", 748, 446, cls="c4 bi", tech="WebSocket"),
         rel("M680 604 H790", "prices", 748, 598),
         caption(708, "Landscape. Every software system of the enterprise, with the people and systems around them. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_container_svg():
    o = [head(1000, 656,
              "C4 container diagram: engineers reach eta over the CLI or Slack, coding agents call the API; eta runs on EKS with Temporal and Aurora; GitHub, AWS and Linear are external systems",
              "eta: container view"),
         c4_person(512, 80, PW, "Coding agent", "[Person · bot]", robot=True),
         rel("M600 176 V246", "calls", 632, 208, tech="HTTPS"),
         c4_person(16, 256, PW, "Engineer", "[Person]"),
         rel("M192 288 H302", "runs", 236, 282, tech="CLI"),
         rel("M192 320 H256 V392 H302", "chats", 220, 348, tech="Slack"),
         c4_bound(280, 224, 424, 384, "ETA PLATFORM [SOFTWARE SYSTEM]"),
         c4_shape("rounded", 304, 248, 160, 80, "container", "eta CLI", "[Container: Rust]", g="terminal"),
         c4_shape("rounded", 304, 352, 160, 80, "container", "Slack bot", "[Container: Rust]", g="chat"),
         c4_shape("rounded", 520, 248, 160, 184, "container", "eta API", "[Container: axum]", g="hex", big=True),
         rel("M464 288 H518", "calls", 492, 282), rel("M464 392 H518", "calls", 492, 386),
         c4_shape("cylinder", 304, 504, 160, 80, "container", "Aurora PostgreSQL", "[Container: database]", g="db"),
         c4_shape("rounded", 520, 504, 160, 80, "container", "Temporal", "[Container: workers]", g="clock"),
         rel("M560 432 V472 H384 V502", "reads", 472, 466, tech="SQL"),
         rel("M640 432 V502", "runs", 664, 488, tech="gRPC"),
         c4_shape("box", 792, 248, 192, 80, "ext", "GitHub", "[External System]", g="cloud"),
         c4_shape("box", 792, 352, 192, 80, "ext", "AWS · STS", "[External System]", g="cloud"),
         c4_shape("box", 792, 504, 192, 80, "ext", "Linear · Incident.io", "[External System]", g="cloud"),
         rel("M680 288 H790", "repos", 748, 282, tech="REST"),
         rel("M680 392 H790", "AssumeRole", 748, 386, cls="c4 bi", tech="STS"),
         rel("M680 544 H790", "issues", 748, 538, tech="HTTPS"),
         caption(636, "Level 2. Containers inside the system boundary: EKS, one realm per env, Authentik JWT. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_component_svg():
    o = [head(1000, 488,
              "C4 component diagram of the eta API: a router hands requests to the auth middleware, the workflow client drives Temporal and the role broker, the webhook handler takes GitHub events, the repository reads Aurora",
              "eta API: component view"),
         c4_shape("rounded", 16, 64, 160, 80, "container", "eta CLI", "[Container: Rust]", g="terminal"),
         c4_shape("rounded", 16, 200, 160, 80, "container", "Slack bot", "[Container: Rust]", g="chat"),
         c4_shape("box", 16, 336, 160, 80, "ext", "GitHub", "[External System]", g="cloud"),
         rel("M176 104 H278", "calls", 212, 98, tech="HTTPS"),
         rel("M176 240 H200 V128 H278", "calls", 224, 184),
         rel("M176 376 H278", "webhooks", 212, 370),
         c4_bound(248, 40, 488, 400, "ETA API [CONTAINER: RUST · AXUM]"),
         c4_shape("component", 272, 64, 192, 80, "component", "HTTP router", "[Component: axum]", g="hex"),
         c4_shape("component", 520, 64, 192, 80, "component", "Auth middleware", "[Component: JWT]", g="shield"),
         c4_shape("component", 272, 200, 192, 80, "component", "Role broker", "[Component: AWS STS]", g="hex"),
         c4_shape("component", 520, 200, 192, 80, "component", "Workflow client", "[Component: Temporal SDK]", g="clock"),
         c4_shape("component", 272, 336, 192, 80, "component", "Webhook handler", "[Component: webhooks]", g="cloud"),
         c4_shape("component", 520, 336, 192, 80, "component", "Repository", "[Component: sqlx]", g="db"),
         rel("M464 104 H526", "checks", 492, 98),
         rel("M620 144 V198", "dispatches", 664, 176),
         rel("M528 240 H466", "assumes", 492, 234),
         rel("M372 336 V308 H592 V282", "starts", 484, 302),
         rel("M648 280 V334", "records", 684, 312),
         c4_shape("box", 808, 64, 176, 80, "ext", "Authentik", "[External System]", g="cloud"),
         c4_shape("rounded", 808, 200, 176, 80, "container", "Temporal", "[Container: workers]", g="clock"),
         c4_shape("cylinder", 808, 336, 176, 80, "container", "Aurora PostgreSQL", "[Container: database]", g="db"),
         rel("M712 104 H806", "verifies", 772, 98, tech="OIDC"),
         rel("M712 240 H806", "runs", 772, 234, tech="gRPC"),
         rel("M712 376 H806", "reads", 772, 370, tech="SQL"),
         caption(468, "Level 3. Components inside one container. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_dynamic_svg():
    o = [head(1000, 560,
              "C4 dynamic diagram: a coding agent assumes an AWS role through eta in six numbered steps across the CLI, the API, Authentik, STS and Aurora",
              "eta: assume a role (dynamic)"),
         c4_person(48, 80, PW, "Coding agent", "[Person · bot]", robot=True),
         c4_bound(16, 224, 600, 288, "ETA PLATFORM [SOFTWARE SYSTEM]", anchor="end"),
         c4_shape("rounded", 40, 248, 192, 80, "container", "eta CLI", "[Container: Rust]", g="terminal"),
         c4_shape("rounded", 400, 248, 192, 80, "container", "eta API", "[Container: Rust · axum]", g="hex"),
         c4_shape("cylinder", 400, 408, 192, 80, "container", "Aurora", "[Container: database]", g="db"),
         c4_shape("box", 784, 248, 200, 80, "ext", "Authentik", "[External System]", g="shield"),
         c4_shape("box", 784, 408, 200, 80, "ext", "AWS STS", "[External System]", g="cloud"),
         rel("M136 176 V246", "assume role", 184, 216, step=1),
         rel("M232 272 H398", "POST /assume", 316, 266, tech="HTTPS · JWT", step=2, step_left=True),
         rel("M592 272 H782", "verify token", 700, 266, tech="OIDC", step=3, step_left=True),
         rel("M592 304 H688 V448 H782", "AssumeRole", 732, 392, tech="AWS API", step=4),
         rel("M496 328 V406", "audit row", 536, 372, step=5),
         rel("M400 304 H234", "credentials", 316, 320, cls="c4 dash", step=6, step_left=True),
         caption(540, "Dynamic. Numbered steps of one scenario; a dashed arrow is a return. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_deployment_svg():
    o = [head(1000, 432,
              "C4 deployment diagram: the eta CLI runs on a developer laptop; the eta API runs as two pods in the eta namespace of the platform-blue EKS cluster in the tools-production account; Aurora holds state and Temporal Cloud runs the workflows",
              "eta: deployment, production"),
         c4_node(16, 16, 208, 152, "Developer laptop", "[Deployment Node: macOS]"),
         c4_shape("rounded", 32, 72, 176, 80, "container", "eta CLI", "[Container: Rust]", g="terminal"),
         c4_node(16, 232, 208, 152, "Temporal Cloud", "[Deployment Node: SaaS]"),
         c4_shape("rounded", 32, 288, 176, 80, "container", "eta.prod", "[Container: namespace]", g="clock"),
         c4_node(336, 16, 648, 368, "AWS account tools-production", "[Deployment Node: eu-west-3]"),
         c4_node(352, 72, 304, 296, "EKS platform-blue", "[Deployment Node: Auto Mode]"),
         c4_node(368, 128, 272, 224, "Namespace eta", "[Deployment Node: Kubernetes]"),
         c4_node(384, 184, 240, 152, "eta-7d9f", "[Deployment Node: Pod]", instances=2),
         c4_shape("rounded", 400, 240, 208, 80, "container", "eta API", "[Container: Rust · axum]", g="hex"),
         c4_node(768, 72, 200, 152, "Aurora Serverless v2", "[Deployment Node: RDS]"),
         c4_shape("cylinder", 784, 128, 168, 80, "container", "eta", "[Container: database]", g="db"),
         rel("M208 112 H288 V264 H398", "calls", 260, 200, tech="HTTPS"),
         rel("M400 296 H210", "runs", 280, 324, tech="mTLS"),
         rel("M608 280 H712 V168 H782", "reads", 736, 232, tech="TLS"),
         caption(412, "Deployment. Containers mapped to infrastructure; x2 is the instance count. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_microservices_svg():
    o = [head(1000, 608,
              "C4 container diagram of an event-driven slice: charging stations push OCPP messages to a station gateway, which publishes to a NATS JetStream; billing, telemetry and notification workers consume; a dead-letter stream catches failures",
              "Charging telemetry: microservices and queues"),
         c4_shape("box", 56, 16, 144, 80, "ext", "Charging station", "[External System]", g="bolt"),
         rel("M128 96 V270", "OCPP", 168, 128, tech="WebSocket"),
         c4_bound(16, 152, 720, 408, "CHARGING BACKEND [SOFTWARE SYSTEM]", anchor="end"),
         c4_shape("hexagon", 40, 272, 176, 80, "container", "Station gateway", "[Container: Go · OCPP]", g="net"),
         c4_shape("pipe", 320, 272, 176, 80, "container", "sessions", "[NATS JetStream]", g="queue"),
         c4_shape("pipe", 320, 472, 176, 64, "container", "sessions.dlq", "[NATS stream]"),
         c4_shape("rounded", 600, 176, 112, 64, "container", "Billing", "[worker]"),
         c4_shape("rounded", 600, 280, 112, 64, "container", "Telemetry", "[worker]"),
         c4_shape("rounded", 600, 384, 112, 64, "container", "Notifier", "[worker]"),
         rel("M216 312 H318", "publish", 268, 306, cls="c4 dash"),
         rel("M496 288 H520 V208 H598", "consume", 560, 202, cls="c4 dash"),
         rel("M496 312 H598", "consume", 560, 306, cls="c4 dash"),
         rel("M496 336 H520 V416 H598", "consume", 560, 410, cls="c4 dash"),
         rel("M656 448 V504 H498", "nack ×5", 576, 498, cls="c4 dash"),
         c4_shape("cylinder", 840, 168, 144, 80, "container", "Aurora", "[PostgreSQL]", g="db"),
         c4_shape("folder", 840, 264, 144, 96, "container", "Data lake", "[S3 · Iceberg]", g="doc"),
         c4_shape("box", 840, 376, 144, 80, "ext", "Slack", "[External System]", g="chat"),
         rel("M712 208 H838", "invoices", 776, 202),
         rel("M712 312 H838", "append", 776, 306, tech="Parquet"),
         rel("M712 416 H838", "alerts", 776, 410),
         caption(588, "Containers with queues. A pipe is a stream or queue; dashed arrows are asynchronous. Arrows point from publisher to consumer."),
         "</svg>"]
    return "\n".join(o) + "\n"


def c4_notation_svg():
    """Every C4 notation property on one sheet: element shapes, colors by level, text parts,
    boundaries, deployment nodes, relationship styles."""
    o = [head(1000, 784,
              "C4 notation sheet: every element shape, the color per abstraction level, the text parts of an element, boundary styles, deployment nodes and relationship styles",
              "C4 notation sheet")]
    col = [16 + 168 * i for i in range(6)]
    o.append('<text x="16" y="32" class="t-muted lbl">ELEMENT SHAPES · STRUCTURIZR SET</text>')
    row1 = [("person", "Person", "[Person]"), ("robot", "Robot", "[Person · bot]"), ("box", "Box", "[System]"),
            ("rounded", "Rounded box", "[Container]"), ("component", "Component", "[Component]"), ("cylinder", "Cylinder", "[database]")]
    for x, (shape, name, sub) in zip(col, row1):
        if shape in ("person", "robot"):
            o.append(c4_person(x, 96, 128, name, sub, robot=(shape == "robot")))
        else:
            kind = {"component": "component", "cylinder": "container", "rounded": "container"}.get(shape, "system")
            o.append(c4_shape(shape, x, 48, 128, 120, kind, name, sub, g="box"))
    row2 = [("pipe", "Pipe", "[queue]", "container"), ("hexagon", "Hexagon", "[service]", "container"),
            ("folder", "Folder", "[file store]", "container"), ("browser", "Web browser", "[Container: SPA]", "container"),
            ("mobile", "Mobile app", "[Container: iOS]", "container"), ("ellipse", "Ellipse", "[System]", "system")]
    for x, (shape, name, sub, kind) in zip(col, row2):
        o.append(c4_shape(shape, x, 208, 128, 104, kind, name, sub, g="box"))
    o.append(c4_shape("circle", col[0], 352, 128, 104, "system", "Circle", "[System]"))
    o.append(c4_shape("diamond", col[1], 352, 128, 104, "system", "Diamond", "[decision]"))
    o.append(c4_shape("box", col[2], 352, 128, 104, "ext", "External", "[External]", g="box"))
    o.append(c4_person(col[3], 384, 128, "External", "[Person]", kind="extperson"))
    o.append('<text x="688" y="344" class="t-muted lbl">TEXT PARTS, TOP TO BOTTOM</text>')
    o.append(c4_shape("rounded", col[4], 352, 296, 104, "container", "Name", "[Container: Technology]", g="box",
                      desc=("Description: what it does",)))
    o.append(c4_bound(16, 504, 320, 128, "ENTERPRISE · SYSTEM · CONTAINER [DASHED]"))
    o.append(c4_shape("box", 40, 528, 120, 80, "system", "Inside", "[System]"))
    o.append(c4_shape("rounded", 192, 528, 120, 80, "container", "Inside", "[Container]"))
    o.append(c4_node(376, 504, 288, 208, "Deployment node", "[Deployment Node: technology]", instances=3))
    o.append(c4_node(392, 560, 256, 136, "Nested node", "[Deployment Node: pod]"))
    o.append(c4_shape("rounded", 408, 616, 224, 64, "container", "Instance", "[Container]"))
    o.append('<text x="704" y="496" class="t-muted lbl">RELATIONSHIPS</text>')
    o.append(rel("M704 552 H982", "synchronous call", 844, 546, tech="HTTPS · JSON"))
    o.append(rel("M704 608 H982", "asynchronous message", 844, 602, cls="c4 dash", tech="NATS"))
    o.append(rel("M704 656 H982", "bidirectional", 844, 650, cls="c4 bi"))
    o.append(rel("M704 704 H982", "dynamic step", 844, 698, step=1, step_left=True))
    o.append(caption(740, "Colors by level: person #08427B · system #1168BD · container #438DD5 · component #85BBF0 · external #999999."))
    o.append(caption(764, "Notation sheet. Shapes follow Structurizr, the icon sits above the name as in C4-PlantUML. Arrows point from caller to callee."))
    o.append("</svg>")
    return "\n".join(o) + "\n"


# ---------------------------------------------------------------------------------------
# Kubernetes: official community icon conventions (kubernetes/community/icons): a #326CE5
# heptagon, a white glyph, the resource abbreviation inside. Groups follow the house lanes.
# ---------------------------------------------------------------------------------------
def heptagon(cx, cy, r):
    pts = [(cx + r * math.cos(math.radians(-90 + k * 360 / 7)), cy + r * math.sin(math.radians(-90 + k * 360 / 7))) for k in range(7)]
    return " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)


K8S = {"pod": "cube", "deploy": "cycle", "svc": "net", "ing": "ingress", "cm": "doc", "secret": "lock", "crd": "crd", "hpa": "scale", "node": "hex"}


def k8s_symbols():
    return "\n".join(
        f'<symbol id="k8s-{abbr}" viewBox="0 0 100 100"><polygon class="k8s-hep" points="{heptagon(50, 52, 46)}"/>'
        f'<g class="k8s-g" transform="translate(29 16) scale(2.6)">{GLYPHS[g]}</g>'
        f'<text x="50" y="82" text-anchor="middle" class="k8s-l">{abbr}</text></symbol>'
        for abbr, g in K8S.items())


def k8s_node(cx, cy, abbr, name, detail, size=64, side="below"):
    use = f'<use href="#k8s-{abbr}" x="{cx - size / 2:g}" y="{cy - size / 2:g}" width="{size}" height="{size}"/>'
    if side == "right":
        x = cx + size / 2 + 8
        return "\n".join([use, f'<text x="{x:g}" y="{cy - 4:g}" class="t-b">{name}</text>',
                          f'<text x="{x:g}" y="{cy + 12:g}" class="t-muted t-s">{detail}</text>'])
    return "\n".join([use,
        f'<text x="{cx:g}" y="{cy + size / 2 + 16:g}" text-anchor="middle" class="t-b">{name}</text>',
        f'<text x="{cx:g}" y="{cy + size / 2 + 32:g}" text-anchor="middle" class="t-muted t-s">{detail}</text>'])


def k8s_svg():
    o = [head(1000, 552,
              "Kubernetes view of one namespace on the platform-blue cluster: an Ingress routes to a Service that selects two Pods managed by a Deployment; the Deployment mounts a ConfigMap and a Secret, an ExternalSecret fills the Secret from Secrets Manager",
              "eta namespace on platform-blue"),
         f"<defs>\n{k8s_symbols()}\n</defs>",
         box(16, 168, 144, 48, "AWS ALB", g="cloud"),
         '<text x="200" y="32" class="t-muted lbl">CLUSTER: PLATFORM-BLUE [EKS AUTO MODE]</text>',
         '<rect class="lane k8s" x="200" y="40" width="784" height="464" rx="12"/>',
         '<rect class="band k8s" x="216" y="56" width="752" height="432" rx="8"/>',
         '<text x="232" y="80" class="t-k8s t-b t-s">namespace: eta</text>',
         k8s_node(312, 192, "ing", "eta", "host eta.&lt;env&gt;.electra.zone"),
         k8s_node(480, 192, "svc", "eta", "ClusterIP :8080"),
         k8s_node(656, 136, "pod", "eta-7d9f-a", "ready 1/1"),
         k8s_node(656, 248, "pod", "eta-7d9f-b", "ready 1/1"),
         k8s_node(848, 192, "deploy", "eta", "replicas 2", side="right"),
         k8s_node(616, 400, "cm", "eta-config", "Flux substitution keys"),
         k8s_node(776, 400, "secret", "eta-db", "db_runtime_password"),
         k8s_node(912, 400, "crd", "eta-db", "ExternalSecret"),
         rel("M160 192 H278"),
         rel("M344 192 H446", "route", 396, 186, cls="k8s"),
         rel("M512 192 H568 V136 H622", "select", 596, 130, cls="k8s"), rel("M568 192 V248 H622", cls="k8s"),
         rel("M816 192 H752 V136 H690", "manage", 720, 130, cls="k8s"), rel("M752 192 V248 H690", cls="k8s"),
         rel("M848 224 V336 H616 V366", "mounts", 812, 330, cls="k8s"), rel("M776 336 V366", cls="k8s"),
         rel("M880 400 H810", "fills", 844, 394, cls="k8s"),
         caption(532, "Kubernetes. One namespace, official resource icons. Arrows point from caller to callee."),
         "</svg>"]
    return "\n".join(o) + "\n"


# ---------------------------------------------------------------------------------------
# AWS Architecture Icons conventions: group colors and service category colors.
# ---------------------------------------------------------------------------------------
AWS = {
    "account": "#E7157B", "vpc": "#8C4FFF", "private": "#00A4A6", "public": "#7AA116",
    "compute": "#ED7100", "network": "#8C4FFF", "database": "#C925D1", "security": "#DD344C",
    "storage": "#7AA116", "path": "#ED7100", "other": "#8B949E", "ext": "#7D8590",
}


def electra_tokens(*names):
    """Light and dark `electra.css` values of the named variables, as `--name:value` declarations."""
    light, dark = ELECTRA_CSS.split("@media", 1)
    return tuple(";".join(f"--{n}:{re.search(rf'--{n}:([^;}}]+)', block)[1]}" for n in names) for block in (light, dark))


AWS_LIGHT, AWS_DARK = electra_tokens("card", "text", "muted")
AWS_CSS = (f":root{{color-scheme:light dark;{AWS_LIGHT};--line:#8B949E}}\n"
           f"@media (prefers-color-scheme:dark){{:root{{{AWS_DARK};--line:#6E7781}}}}\n") + """
svg{font-family:"Aeonik",Inter,system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}
.card{fill:var(--card);fill-opacity:.95;stroke:var(--line);stroke-opacity:.6}
.name{font-size:12.5px;font-weight:700;fill:var(--text)} .detail{font-size:11px;fill:var(--muted)}
.grp{font-size:13px;font-weight:600} .ico{fill:none;stroke:#fff;stroke-width:3;stroke-linejoin:round;stroke-linecap:round}
.path{stroke:#ED7100;stroke-width:2;fill:none;stroke-linejoin:round;marker-end:url(#end-o)}
.flow{stroke:#8B949E;stroke-width:2;fill:none;stroke-linejoin:round;marker-end:url(#end-g)}
.legend{font-size:11.5px;fill:var(--text)} .legend.muted{fill:var(--muted)}
""".strip()

AWS_MARKERS = """
<marker id="end-o" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="#ED7100"/></marker>
<marker id="end-g" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="#8B949E"/></marker>
""".strip()

HEX = 'M50 18 L77.7 34 L77.7 66 L50 82 L22.3 66 L22.3 34 Z'
AWS_SYMBOLS = {
    "eks": ("compute", f'<rect width="100" height="100" rx="6"/><path class="ico" d="{HEX}"/><path class="ico" style="stroke-width:4" d="M41 34 V66 M62 34 L42 51 L63 66"/>'),
    "ecs": ("compute", f'<rect width="100" height="100" rx="6"/><path class="ico" d="{HEX}"/><path class="ico" d="M34 41 L50 32 L66 41 L66 60 L50 69 L34 60 Z M34 41 L50 50 L66 41 M50 50 L50 69"/>'),
    "lambda": ("compute", '<rect width="100" height="100" rx="6"/><path class="ico" style="stroke-width:5" d="M30 24 H44 L66 70 H74 M48 42 L28 76"/>'),
    "elb": ("network", '<circle cx="50" cy="50" r="50"/><circle class="ico" cx="50" cy="50" r="10"/><path class="ico" d="M40 50 H26 M57 43 L68 32 M60 50 H74 M57 57 L68 68"/><circle cx="70" cy="30" r="3.5" fill="#fff"/><circle cx="76" cy="50" r="3.5" fill="#fff"/><circle cx="70" cy="70" r="3.5" fill="#fff"/>'),
    "nat": ("network", '<circle cx="50" cy="50" r="50"/><path class="ico" d="M30 42 H64 M56 34 L64 42 L56 50 M70 58 H36 M44 50 L36 58 L44 66"/>'),
    "aurora": ("database", '<rect width="100" height="100" rx="6"/><ellipse class="ico" cx="50" cy="38" rx="17" ry="6"/><path class="ico" d="M33 38 V62 A17 6 0 0 0 67 62 V38 M33 50 A17 6 0 0 0 67 50"/><path class="ico" d="M14 24 L24 14 M14 14 H23 M14 14 V23 M86 14 L76 24 M77 14 H86 M86 14 V23"/>'),
    "cache": ("database", '<rect width="100" height="100" rx="6"/><ellipse class="ico" cx="50" cy="34" rx="17" ry="6"/><path class="ico" d="M33 34 V66 A17 6 0 0 0 67 66 V34"/><path class="ico" d="M54 42 L44 56 H52 L46 70"/>'),
    "secrets": ("security", '<rect width="100" height="100" rx="6"/><circle class="ico" style="stroke-width:4" cx="38" cy="50" r="12"/><path class="ico" style="stroke-width:4" d="M50 50 H76 M68 50 V60 M60 50 V58"/>'),
    "s3": ("storage", '<rect width="100" height="100" rx="6"/><path class="ico" d="M28 30 H72 L66 74 H34 Z"/><ellipse class="ico" cx="50" cy="30" rx="22" ry="7"/>'),
}


def aws_symbols():
    return "\n".join(f'<symbol id="aws-{k}" viewBox="0 0 100 100"><g fill="{AWS[cat]}">{body}</g></symbol>' for k, (cat, body) in AWS_SYMBOLS.items())


def aws_group(x, y, w, h, kind, label, dashed=False, opacity=0.06):
    c = AWS[kind]
    dash = ' stroke-dasharray="8 5"' if dashed else ""
    g = {
        "account": '<path d="M7 24 h18 v-11 l-9 -6 l-9 6 z" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><rect x="13" y="17" width="6" height="7" fill="#fff"/>',
        "vpc": '<path d="M6 22 a5 5 0 0 1 1 -9 a7 7 0 0 1 13 -2 a5 5 0 0 1 6 6 a4 4 0 0 1 -1 5 z" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>',
        "private": '<rect x="9" y="15" width="14" height="10" rx="1.5" fill="none" stroke="#fff" stroke-width="2"/><path d="M12 15 v-3 a4 4 0 0 1 8 0 v3" fill="none" stroke="#fff" stroke-width="2"/>',
    }
    g["public"] = g["private"]
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{c}" fill-opacity="{opacity}" stroke="{c}" stroke-width="1.6"{dash}/>',
        f'<g class="icon" transform="translate({x} {y}) scale(.75)"><rect width="32" height="32" fill="{c}"/>{g[kind]}</g>',
        f'<text x="{x + 32}" y="{y + 17}" class="grp" fill="{c}">{label}</text>',
    ])


def aws_node(x, y, sym, name, detail, size=48, card=144):
    """Service icon at (x, y), its name card 16 to the right; both 48 tall."""
    cx = x + size + 16
    b1, b2 = _block([(name, "name", 0), (detail, "detail", 16)])
    return "\n".join([
        f'<use href="#aws-{sym}" x="{x}" y="{y}" width="{size}" height="{size}"/>',
        f'<rect class="card" x="{cx}" y="{y}" width="{card}" height="{size}" rx="6"/>',
        f'<text x="{cx + 12}" y="{y + size / 2 + b1:g}" class="name">{name}</text>',
        f'<text x="{cx + 12}" y="{y + size / 2 + b2:g}" class="detail">{detail}</text>'])


def aws_svg():
    cols = (264, 496, 728)
    rows = (128, 240, 352)
    o = [svg_open(1000, 504,
                  "AWS architecture of one realm: Cloudflare in front, one account, one VPC with a public loadbalancer tier and private service and data tiers; the ALB routes to EKS, which reads Secrets Manager, Aurora, Valkey and S3",
                  "One realm, one VPC, three subnet tiers"),
         f"<style>\n{AWS_CSS}\n</style>\n<defs>\n{AWS_MARKERS}\n{aws_symbols()}\n</defs>",
         f'<g class="icon" transform="translate(72 64) scale(.48)"><path d="M12 72 A20 20 0 0 1 16 38 A26 26 0 0 1 64 26 A22 22 0 0 1 90 54 A18 18 0 0 1 84 72 Z" fill="{AWS["ext"]}" fill-opacity=".12" stroke="{AWS["ext"]}" stroke-width="5" stroke-linejoin="round"/><path d="M34 54 H70 M62 47 L70 54 L62 61" fill="none" stroke="{AWS["ext"]}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>',
         '<rect class="card" x="16" y="128" width="160" height="48" rx="6"/>',
         f'<text x="96" y="{152 + _block([("", "name", 0), ("", "detail", 16)])[0]:g}" text-anchor="middle" class="name">Cloudflare</text>',
         f'<text x="96" y="{152 + _block([("", "name", 0), ("", "detail", 16)])[1]:g}" text-anchor="middle" class="detail">WAF · DNS · TLS</text>',
         aws_group(216, 16, 768, 432, "account", "AWS account: &lt;realm&gt;-&lt;env&gt;", dashed=True, opacity=0.03),
         aws_group(232, 56, 736, 376, "vpc", "VPC 10.x.0.0/16", opacity=0.04),
         aws_group(248, 96, 704, 96, "public", "Public subnet: loadbalancer tier", opacity=0.1),
         aws_group(248, 208, 704, 96, "private", "Private subnet: service tier", opacity=0.08),
         aws_group(248, 320, 704, 96, "private", "Private subnet: data tier", opacity=0.08),
         aws_node(cols[1], rows[0], "elb", "Shared ALB", "one rule per app"),
         aws_node(cols[2], rows[0], "nat", "NAT gateway", "egress only"),
         aws_node(cols[0], rows[1], "secrets", "Secrets Manager", "app/secret_name"),
         aws_node(cols[1], rows[1], "eks", "EKS platform-blue", "Flux · Pod Identity"),
         aws_node(cols[2], rows[1], "lambda", "Datadog forwarder", "Lambda · logs, metrics"),
         aws_node(cols[0], rows[2], "cache", "ElastiCache Valkey", "TLS 1.2"),
         aws_node(cols[1], rows[2], "aurora", "Aurora PostgreSQL", "writer · reader"),
         aws_node(cols[2], rows[2], "s3", "S3 buckets", "access logs · data"),
         '<path class="path" d="M176 152 H494"/>',
         '<path class="path" d="M520 176 V238"/>',
         '<path class="path" d="M520 288 V350"/>',
         '<path class="flow" d="M496 256 H474"/>',
         '<path class="flow" d="M496 272 H484 V376 H474"/>',
         '<path class="flow" d="M680 288 V312 H752 V350"/>',
         '<path class="flow" d="M752 240 V178"/>',
         '<path class="path" d="M16 480 H64"/><text x="72" y="484" class="legend">Request path</text>',
         '<path class="flow" d="M192 480 H240"/><text x="248" y="484" class="legend">Other calls</text>',
         '<text x="368" y="484" class="legend muted">Public subnets hold load balancers and NAT only. Arrows point from caller to callee.</text>',
         "</svg>"]
    return "\n".join(o) + "\n"


# A new kind: copy the closest function, rename it, edit its coordinates, add it here, then regenerate.
KINDS = (("boxes-prose-pipeline", boxes_svg), ("c4-landscape-electra", c4_landscape_svg), ("c4-context-eta", c4_context_svg),
         ("c4-container-eta", c4_container_svg), ("c4-component-eta", c4_component_svg), ("c4-dynamic-eta", c4_dynamic_svg),
         ("c4-deployment-eta", c4_deployment_svg), ("c4-microservices-queues", c4_microservices_svg), ("c4-notation-sheet", c4_notation_svg),
         ("aws-realm", aws_svg), ("k8s-eta-namespace", k8s_svg))


def main():
    parser = argparse.ArgumentParser(description="Write every house-style SVG template into OUT.")
    parser.add_argument("out", type=pathlib.Path)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    bad = False
    for name, fn in KINDS:
        svg = fn()
        for err in layout.check_svg(svg):
            print(f"{name}: {err}", file=sys.stderr)
            bad = True
        (out / f"{name}.svg").write_text(svg)
        print(out / f"{name}.svg")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
