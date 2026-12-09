#!/usr/bin/env python3
"""Resolve CSS custom properties in a themed SVG and render light and dark PNGs on a page backdrop.

librsvg ignores var() and prefers-color-scheme, so previews need the values inlined.
Usage: render.py <svg>... --out <dir> [--width 1400]
"""
import argparse, pathlib, re, subprocess, sys

ROOT = re.compile(r":root\{([^}]*)\}")
DARK = re.compile(r"@media \(prefers-color-scheme:dark\)\{:root\{([^}]*)\}\}")
VAR = re.compile(r"var\((--[\w-]+)\)")

def parse(block):
    return dict(kv.split(":", 1) for kv in block.strip().rstrip(";").split(";") if kv)

def resolve(svg, theme):
    light = parse(ROOT.search(svg).group(1))
    m = DARK.search(svg)
    dark = {**light, **parse(m.group(1))} if m else light
    table = dark if theme == "dark" else light
    body = DARK.sub("", svg)
    body = ROOT.sub("", body)
    return VAR.sub(lambda mm: table[mm.group(1)], body)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("svgs", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=1400)
    ap.add_argument("--bg-light", default="#ffffff", help="preview backdrop, light theme (Notion page)")
    ap.add_argument("--bg-dark", default="#191919", help="preview backdrop, dark theme (Notion page)")
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for s in a.svgs:
        src = pathlib.Path(s).read_text()
        for theme in ("light", "dark"):
            tmp = out / f"{pathlib.Path(s).stem}-{theme}.svg"
            tmp.write_text(resolve(src, theme))
            png = out / f"{pathlib.Path(s).stem}-{theme}.png"
            bg = a.bg_dark if theme == "dark" else a.bg_light
            subprocess.run(["rsvg-convert", "-w", str(a.width), "-b", bg, "-o", str(png), str(tmp)], check=True)
            print(png)

if __name__ == "__main__":
    sys.exit(main())
