#!/usr/bin/env python3
"""Check a generated SVG against the spacing rules of the diagram skill.

Text is measured from the class (JetBrains Mono 0.6 em per glyph, Aeonik 0.5 em),
arrows are parsed from M/H/V/L paths, absolute or relative; any other path command
is a violation. Violations are returned as strings; an empty
list means the drawing respects the grid.
Usage: layout.py <svg>...
"""
import html
import re
import sys

GRID = 8
TEXT_GAP = 8  # minimum clearance between two text blocks
ARROW_GAP = 4  # minimum clearance between an arrow and a shape it does not touch
LABEL_GAP = 3  # an arrow label sits 6 above the line, its descender leaves 3
LINE_GAP = 4  # stacked lines of one text block (same anchor x) may sit this close
SHAPE_GAP = 8  # minimum clearance between two leaf shapes
HALF = 4  # centers of grid-sized shapes land on the half grid
PAD = 8  # minimum inner padding between a shape edge and its text
MARGIN = 8  # minimum clearance between any drawn element and the canvas edge
CENTER_TOL = 4  # allowed imbalance between top and bottom padding of a text block
BOUNDS = ("c4-bound", "band", "lane", "bound", "zone", "grp")
SHAPES = ("box", "c4-system", "c4-container", "c4-component", "c4-ext", "c4-person", "c4-extperson", "card")
ARROWS = ("arrow", "path", "flow")
MIN_DECOR = 32  # smaller rects are shape decorations (component tabs, folder lips)
MAX_CHARS = 1_000_000  # the linear scans read this much in well under a second, so larger input is refused unread
MAX_ELEMENTS = 400  # the label-split check is cubic, and a worst case this dense runs in about half a second
MAX_ERRORS = 100

_OPAQUE = re.compile(r"<!(--|\[CDATA\[)")
_OPAQUE_END = {"--": "-->", "[CDATA[": "]]>"}
# XML bars "<" from attribute values, so a tag that never closes stops its scan at the next tag.
_ATTR_TOKEN = r"""(?:[^<>"']|"[^<"]*"|'[^<']*')"""
_STRIP = re.compile(rf"<(defs|script|style|symbol)\b(?!{_ATTR_TOKEN}*/>)")
_TEXT = re.compile(rf"<text\b({_ATTR_TOKEN}*)>")
_RECT = re.compile(rf"<rect\b({_ATTR_TOKEN}*)/?>")
_USE = re.compile(rf"<use\b({_ATTR_TOKEN}*)/?>")
_TRANSFORMED = re.compile(rf'{_ATTR_TOKEN}*?\stransform="(\s*[^"\s][^"]*)"')
_G_TAG = re.compile(rf"<(/?)g\b({_ATTR_TOKEN}*)>")
_EXEMPT_CLASS = re.compile(r'\sclass="(?:[^"<]*\s)?(glyph|icon)(?=[\s"])')
_STEP_CLASS = re.compile(r'\sclass="(?:[^"<]*\s)?step(?=[\s"])')
_HAS_TRANSFORM = re.compile(r'\stransform="\s*[^"\s]')
_EXEMPT_LAYOUT = re.compile(r"<(?:g|text|use)\b|\sclass=")
_TAG = re.compile(rf"<(\w+)\b({_ATTR_TOKEN}*)>")
_TAG_START = re.compile(r"<(\w+)")
_GLYPH = re.compile(r'<g class="glyph[^"]*" transform="translate\(([\d.]+) ([\d.]+)\)(?: scale\(([\d.]+)\))?"')
_PATH = re.compile(rf"<path\b({_ATTR_TOKEN}*)>")
_PATH_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1}
_ATTR = re.compile(r"""(?<![\w:-])([\w:-]+)="([^"]*)"|'[^']*'""")


class _Errors:
    """The first MAX_ERRORS errors and a count of the rest. Not a list, so add is the only way in and nothing skips the cap."""

    __slots__ = ("_kept", "_dropped")

    def __init__(self):
        self._kept = []
        self._dropped = 0

    def add(self, err):
        if len(self._kept) < MAX_ERRORS:
            self._kept.append(err)
        else:
            self._dropped += 1

    def report(self):
        return self._kept + ([f"{self._dropped} more errors not shown"] if self._dropped else [])


def _find(s, sub, start):
    return s.find(sub, start)


def _closed(svg, opener, closer):
    """(open match, closer start, end) per opener and the first closer after it, as a lazy .*? matches, in one pass.

    The memo holds closer strings with no match after some opener end, and opener ends only grow, so it stays exact.
    """
    out, pos, missing, last_end = [], 0, set(), 0
    while m := opener.search(svg, pos):
        if m.end() < last_end:
            raise ValueError(f"opener {opener.pattern!r} ended before an earlier one, the missing-closer memo needs growing ends")
        last_end = m.end()
        close = closer(m)
        start = -1 if close in missing else _find(svg, close, m.end())
        if start < 0:
            missing.add(close)
            pos = m.start() + 1
        else:
            pos = start + len(close)
            out.append((m, start, pos))
    return out


def _opaque(s):
    """Blank a comment; turn a CDATA section into the escaped text it stands for."""
    return html.escape(s[9:-3], quote=False) if s.startswith("<![") else " " * len(s)


def _attrs(s):
    return {m[1]: m[2] for m in _ATTR.finditer(s) if m[1]}


def _font(cls, style):
    cls = set(cls.split())
    size = 13
    mono = True
    if "t-xs" in cls:
        size = 10
    elif "t-s" in cls or "lbl" in cls or "detail" in cls or "legend" in cls:
        size = 11
    elif "name" in cls:
        size = 12.5
    if "t-sans" in cls or "name" in cls or "detail" in cls or "legend" in cls or "grp" in cls:
        mono = False
    m = re.search(r"font-size:\s*([\d.]+)px", style)
    if m:
        size = float(m.group(1))
    per = size * (0.6 if mono else 0.5)
    if "lbl" in cls:
        per += size * 0.12
    return size, per


def _text_bodies(svg):
    return [(m[1], svg[m.end():stop]) for m, stop, _ in _closed(svg, _TEXT, lambda m: "</text>")]


def texts(svg):
    out = []
    for attrs, body in _text_bodies(svg):
        a = _attrs(attrs)
        s = html.unescape(re.sub(r"<[^<>]+>", "", body)).strip()
        if not s or "x" not in a or "y" not in a:
            continue
        size, per = _font(a.get("class", ""), a.get("style", ""))
        w = len(s) * per
        x, y = float(a["x"]), float(a["y"])
        anchor = a.get("text-anchor", "start")
        x0 = x - w / 2 if anchor == "middle" else x - w if anchor == "end" else x
        out.append((x0, y - 0.75 * size, x0 + w, y + 0.25 * size, s, x, anchor))
    return out


def _stacked(a, b):
    return a[6] == b[6] and abs(a[5] - b[5]) < 1 and (a[3] <= b[1] or b[3] <= a[1])


def bracket_errors(svg):
    """Every tag the checks cannot read: a '<' inside it, quoted or not, or no closing '>', would skip it silently."""
    return [f"<{m[1]}> holds a '<' or never closes, so the checks skip it: escape '<' as &lt; and close the tag"
            for m in _TAG_START.finditer(svg) if not _TAG.match(svg, m.start())]


def quote_errors(svg):
    """Every tag with a single-quoted attribute: the checks parse double-quoted attributes only."""
    return [f"<{tag}> has a single-quoted attribute, use double quotes"
            for tag, attrs in _TAG.findall(svg) if re.search(r"=\s*'", re.sub(r'"[^"]*"', "", attrs))]


def _groups(svg, kind_of):
    """Every <g> tag, and the outermost closed groups kind_of names, matched to their own </g>: (open, close, kind)."""
    tags, stack, closed = list(_G_TAG.finditer(svg)), [], []
    for i, m in enumerate(tags):
        if m[1]:
            if stack:
                j, kind = stack.pop()
                if kind:
                    closed.append((j, i, kind))
        elif not m[2].endswith("/"):
            stack.append((i, kind_of(m)))
    # Stack matching nests the pairs and appends them by close index, so the backward walk keeps the outermost.
    out, first = [], len(tags)
    for j, i, kind in reversed(closed):
        if i < first:
            out.append((j, i, kind))
            first = j
    return tags, out[::-1]


def _exempt_kind(tag):
    kind = _EXEMPT_CLASS.search(tag[2])
    return kind[1] if kind and _HAS_TRANSFORM.search(tag[2]) and not _STEP_CLASS.search(tag[2]) else None


def exempt_groups(svg):
    """Closed, transformed glyph and icon groups, matched to their own </g>: (start, end, kind, head, inner, nested heads)."""
    tags, groups = _groups(svg, _exempt_kind)
    return [(tags[j].start(), tags[i].end(), kind, tags[j][0], svg[tags[j].end():tags[i].start()],
             [t[0] for t in tags[j + 1:i] if not t[1]]) for j, i, kind in groups]


def _cut(svg, spans, fill=None):
    pieces, last = [], 0
    for start, end in spans:
        pieces.append(svg[last:start])
        if fill:
            pieces.append(fill(svg[start:end]))
        last = end
    return "".join(pieces) + svg[last:]


def _step_groups(svg):
    tags, groups = _groups(svg, lambda tag: bool(_STEP_CLASS.search(tag[2])))
    return [(tags[j].start(), tags[i].end(), svg[tags[j].end():tags[i].start()]) for j, i, _ in groups]


def strip_steps(svg):
    return _cut(svg, [g[:2] for g in _step_groups(svg)])


def strip_exempt(svg):
    return _cut(svg, [g[:2] for g in exempt_groups(svg)])


def exempt_errors(svg):
    """Glyph and icon groups: only drawing inside, and glyphs in the one form glyphs() reads."""
    errs = [f"{kind[1]} group {m[0]} has no transform, only a transformed group is exempt from the checks"
            for m in _G_TAG.finditer(svg) if not m[1] and not m[2].endswith("/")
            and (kind := _EXEMPT_CLASS.search(m[2])) and not _HAS_TRANSFORM.search(m[2])]
    for _, _, kind, head, inner, nested in exempt_groups(svg):
        errs += [f"{kind} group {head} nests the group {g}, exempt groups cannot nest groups" for g in nested]
        if _EXEMPT_LAYOUT.search(_G_TAG.sub("", inner)):
            errs.append(f"{kind} group {head} holds a text, use, group or classed element, move it out of the group")
        if kind == "glyph" and not _GLYPH.match(head):
            errs.append(f"glyph group {head} must read <g class=\"glyph ...\" transform=\"translate(X Y)\"> "
                        "with an optional scale(S), X, Y and S non-negative and space-separated")
    return errs


def transform_errors(svg):
    """Every transform left once glyph and icon groups are stripped: the checks read raw coordinates only."""
    return [f"<{tag}> transform '{m[1]}' hides its coordinates from the checks, flatten coordinates"
            for tag, attrs in _TAG.findall(svg) if (m := _TRANSFORMED.match(attrs))]


def shapes(svg):
    out = []
    for attrs in _RECT.findall(svg):
        a = _attrs(attrs)
        cls = a.get("class", "")
        if not any(c in cls.split() for c in SHAPES) or "width" not in a or "height" not in a:
            continue
        w, h = float(a["width"]), float(a["height"])
        if w < MIN_DECOR or h < MIN_DECOR:
            continue
        x, y = float(a.get("x", 0)), float(a.get("y", 0))
        out.append((x, y, x + w, y + h, f"rect {cls} at {x:g},{y:g}"))
    for attrs in _USE.findall(svg):
        a = _attrs(attrs)
        if "width" not in a or "height" not in a:
            continue
        x, y, w, h = (float(a.get(k, 0)) for k in ("x", "y", "width", "height"))
        out.append((x, y, x + w, y + h, f"{a.get('href', 'use')} at {x:g},{y:g}"))
    return out


def frames(svg):
    """Every rect large enough to be layout, with its classes: leaf shapes and boundaries."""
    out = []
    for attrs in _RECT.findall(svg):
        a = _attrs(attrs)
        cls = a.get("class", "").split()
        if any(c in SHAPES + BOUNDS for c in cls):
            a = {"x": "0", "y": "0", **a}
        if not {"x", "y", "width", "height"} <= a.keys():
            continue
        x, y, w, h = (float(a[k]) for k in ("x", "y", "width", "height"))
        if w < MIN_DECOR or h < MIN_DECOR:
            continue
        out.append((x, y, x + w, y + h, f"rect {' '.join(cls)} at {x:g},{y:g}", cls))
    return out


def _on(v, step):
    return abs(v / step - round(v / step)) < 1e-6


def _vertices(d):
    """Absolute (command, x, y) vertices of a path, and the reason parsing stopped early, if any."""
    toks = _PATH_TOKEN.findall(d)
    out, x, y, cmd, i = [], 0.0, 0.0, "", 0
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
        kind = cmd.upper()
        if kind not in _ARITY:
            return out, f"unsupported command '{cmd}', use M, H, V or L" if cmd else "no leading command"
        if not out and kind != "M":
            return out, "does not start with M"
        args = toks[i:i + _ARITY[kind]]
        if len(args) < _ARITY[kind] or any(t.isalpha() for t in args):
            return out, f"command '{cmd}' is missing coordinates"
        i += len(args)
        v = [float(t) for t in args]
        rel = cmd.islower()
        if kind in "ML":
            x, y = (x + v[0], y + v[1]) if rel else (v[0], v[1])
        elif kind == "H":
            x = x + v[0] if rel else v[0]
        else:
            y = y + v[0] if rel else v[0]
        out.append((kind, x, y))
        if kind == "M":
            cmd = "l" if rel else "L"
    return out, None


def arrows(svg):
    """Per arrow path, in any attribute order: its d, its vertices, and its parse error or None."""
    out = []
    for attrs in _PATH.findall(svg):
        a = _attrs(attrs)
        if "d" in a and any(c in ARROWS for c in a.get("class", "").split()):
            out.append((a["d"], *_vertices(a["d"])))
    return out


def grid_errors(arrs, cw, ch, fs, ts, errs):
    """Canvas size, frame grid and margin, arrow vertices and text anchors: one look per element, so it runs past the limit."""
    if not (_on(cw, GRID) and _on(ch, GRID)):
        errs.add(f"canvas {cw:g}x{ch:g} is not a multiple of {GRID}")
    for f in fs:
        x0, y0, x1, y1, name, _ = f
        if not all(_on(v, GRID) for v in (x0, y0, x1, y1)):
            errs.add(f"{name} size {x1 - x0:g}x{y1 - y0:g} is off the {GRID} grid")
        if x0 < MARGIN or y0 < MARGIN or x1 > cw - MARGIN or y1 > ch - MARGIN:
            errs.add(f"{name} closer than {MARGIN} to the canvas edge")
    for d, vs, _ in arrs:
        for j, (_, x, y) in enumerate(vs):
            last = j == len(vs) - 1
            for v in (x, y):
                if _on(v, HALF) or (last and (_on(v + 2, HALF) or _on(v - 2, HALF))):
                    continue
                errs.add(f"arrow '{d}' vertex {x:g},{y:g} is off the {HALF} half grid")
                break
    for t in ts:
        if not _on(t[5], HALF):
            errs.add(f"text '{t[4]}' anchor x {t[5]:g} is off the {HALF} half grid")


def placement_errors(fs, ts, segs, gs, errs):
    """Leaf padding and centering, boundary straddles and label splits: they compare elements, so only under the limit."""
    leaves = [f for f in fs if any(c in SHAPES for c in f[5])]
    for f in leaves:
        inner = [t for t in ts if _inside(t, f[:4], 2)]
        if not inner:
            continue
        inner += [g + (None, None, None) for g in gs if _inside(g, f[:4], 2)]
        top = min(t[1] for t in inner) - f[1]
        bottom = f[3] - max(t[3] for t in inner)
        left = min(t[0] for t in inner) - f[0]
        right = f[2] - max(t[2] for t in inner)
        if min(top, bottom, left, right) < PAD:
            errs.add(f"{f[4]} inner padding {min(top, bottom, left, right):.0f} under {PAD}")
        if not any(c in ("c4-system", "c4-container", "c4-component", "c4-ext") for c in f[5]) and abs(top - bottom) > CENTER_TOL:
            errs.add(f"{f[4]} text block off center vertically (top {top:.0f}, bottom {bottom:.0f})")
        cx = (f[0] + f[2]) / 2
        for t in inner:
            if t[6] == "middle" and abs(t[5] - cx) > 0.5:
                errs.add(f"text '{t[4]}' not on the center of {f[4]}")
    for f in fs:
        if not any(c in BOUNDS for c in f[5]):
            continue
        for t in ts:
            if _overlap(t, f[:4]) and not _inside(t, f[:4], 2):
                errs.add(f"text '{t[4]}' straddles the boundary {f[4]}")
    for i, a in enumerate(ts):
        for b in ts[i + 1:]:
            if not _stacked(a, b):
                continue
            up, lo = (a, b) if a[1] < b[1] else (b, a)
            if lo[1] - up[3] > 12:
                continue
            for s in segs:
                if s[1] == s[3] and up[3] - 1 <= s[1] <= lo[1] + 1 and min(s[0], s[2]) < max(up[2], lo[2]) and max(s[0], s[2]) > min(up[0], lo[0]):
                    errs.add(f"arrow '{s[4]}' splits the label '{up[4]}' from '{lo[4]}'")
                    break


def glyphs(svg):
    return [(float(x), float(y), float(x) + 16 * float(s or 1), float(y) + 16 * float(s or 1), f"glyph at {x},{y}")
            for x, y, s in _GLYPH.findall(svg)]


def segments(arrs):
    segs = []
    for d, vs, _ in arrs:
        for (_, x0, y0), (kind, x1, y1) in zip(vs, vs[1:]):
            if kind != "M":
                segs.append((x0, y0, x1, y1, d))
    return segs


def _overlap(a, b, pad=0):
    return a[0] < b[2] + pad and b[0] < a[2] + pad and a[1] < b[3] + pad and b[1] < a[3] + pad


def _inside(a, b, pad=0):
    return a[0] >= b[0] - pad and a[1] >= b[1] - pad and a[2] <= b[2] + pad and a[3] <= b[3] + pad


def _composite(a, b):
    touch = abs(a[3] - b[1]) < 1 or abs(b[3] - a[1]) < 1
    return touch and (a[0] >= b[0] and a[2] <= b[2] or b[0] >= a[0] and b[2] <= a[2])


def _seg_hits(seg, r, pad):
    x0, y0, x1, y1 = min(seg[0], seg[2]), min(seg[1], seg[3]), max(seg[0], seg[2]), max(seg[1], seg[3])
    return _overlap((x0, y0, x1, y1), r, pad)


def _visible(svg):
    """The markup the checks read: comments blanked, CDATA escaped, defs, script, style and symbol blocks cut, self-closing ones kept."""
    svg = _cut(svg, [(m.start(), end) for m, _, end in _closed(svg, _OPAQUE, lambda m: _OPAQUE_END[m[1]])], _opaque)
    return _cut(svg, [(m.start(), end) for m, _, end in _closed(svg, _STRIP, lambda m: f"</{m[1]}>")])


def check_svg(svg):
    """Errors in a fixed order: the refusal, markup, grid, arrow parsing, canvas edge, then the checks that compare elements."""
    if len(svg) > MAX_CHARS:
        return [f"svg is {len(svg)} characters, over the {MAX_CHARS} the checks read: split the drawing"]
    body = _visible(svg)
    m = re.search(r'viewBox="([^"]*)"', body)
    if not m:
        return ["no viewBox"]
    box = re.findall(r"-?[\d.]+", m.group(1))
    if len(box) != 4 or float(box[0]) or float(box[1]):
        return [f"viewBox must be '0 0 W H', found '{m.group(1)}'"]
    cw, ch = float(box[2]), float(box[3])
    stepless = strip_steps(body)
    gs = glyphs(stepless)
    drawn = strip_exempt(stepless)
    arrs = arrows(drawn)
    ts, ss, segs, fs = texts(drawn), shapes(drawn), segments(arrs), frames(drawn)
    # A leaf rect is both a shape and a frame, so it counts once.
    elements = len(ts) + len(ss) + len(segs) + len(gs) + len(fs) - sum(1 for f in fs if any(c in SHAPES for c in f[5]))
    errs = _Errors()
    over = elements > MAX_ELEMENTS
    if over:
        # First, so the error cap never drops it.
        errs.add(f"svg has {elements} texts, shapes, frames, glyphs and arrow segments, "
                 f"over the {MAX_ELEMENTS} the checks compare pairwise: split the drawing")
    for err in bracket_errors(body) + quote_errors(body) + transform_errors(strip_exempt(body)):
        errs.add(err)
    for _, _, inner in _step_groups(body):
        for err in exempt_errors(inner):
            errs.add(err)
    for err in exempt_errors(stepless):
        errs.add(err)
    grid_errors(arrs, cw, ch, fs, ts, errs)
    for d, _, err in arrs:
        if err:
            errs.add(f"arrow '{d}' {err}")
    for t in ts:
        if not _inside(t, (0, 0, cw, ch), -GRID):
            errs.add(f"text '{t[4]}' closer than {GRID} to the canvas edge")
    if over:
        return errs.report()
    placement_errors(fs, ts, segs, gs, errs)
    for i, a in enumerate(ts):
        for b in ts[i + 1:]:
            if _overlap(a, b, LINE_GAP if _stacked(a, b) else TEXT_GAP):
                errs.add(f"text '{a[4]}' within {TEXT_GAP} of text '{b[4]}'")
    for t in ts:
        for s in ss:
            if _overlap(t, s) and not _inside(t, s, 2):
                errs.add(f"text '{t[4]}' crosses the edge of {s[4]}")
        for g in gs:
            if _overlap(t, g):
                errs.add(f"text '{t[4]}' overlaps {g[4]}")
    for i, a in enumerate(ss):
        for b in ss[i + 1:]:
            if _overlap(a, b, SHAPE_GAP) and not _composite(a, b):
                errs.add(f"{a[4]} within {SHAPE_GAP} of {b[4]}")
    for seg in segs:
        for t in ts:
            if _seg_hits(seg, t, LABEL_GAP):
                errs.add(f"arrow '{seg[4]}' within {LABEL_GAP} of text '{t[4]}'")
        for s in ss:
            if _seg_hits(seg, (s[0] + ARROW_GAP, s[1] + ARROW_GAP, s[2] - ARROW_GAP, s[3] - ARROW_GAP), 0):
                errs.add(f"arrow '{seg[4]}' crosses {s[4]}")
    return errs.report()


def main():
    bad = 0
    for p in sys.argv[1:]:
        errs = check_svg(open(p).read())
        bad += bool(errs)
        for e in errs:
            print(f"{p}: {e}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
