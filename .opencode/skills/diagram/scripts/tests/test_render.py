"""render.py against rsvg-convert. Run every diagram test from the skill directory: python3 -I -B -m unittest discover -s scripts/tests."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
TEMPLATE = sorted((SCRIPTS.parent / "assets" / "templates").glob("*.svg"))[0]
PNG = b"\x89PNG\r\n\x1a\n"


def render(out, path=None):
    env = os.environ if path is None else {**os.environ, "PATH": path}
    return subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "render.py"), str(TEMPLATE), "--out", str(out)],
                          capture_output=True, text=True, check=False, env=env)


class Render(unittest.TestCase):
    def test_render_writes_a_png_per_theme_or_names_the_missing_rsvg_convert(self):
        with tempfile.TemporaryDirectory() as out:
            if shutil.which("rsvg-convert") is None:
                run = render(out)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("rsvg-convert", run.stderr, "a missing rsvg-convert must be named")
                return
            run = render(out)
            self.assertEqual(run.returncode, 0, run.stderr)
            for theme in ("light", "dark"):
                with self.subTest(theme=theme):
                    png = (Path(out) / f"{TEMPLATE.stem}-{theme}.png").read_bytes()
                    self.assertTrue(png.startswith(PNG) and len(png) > len(PNG), f"{theme} PNG is empty or has no PNG signature")

    def test_render_calls_rsvg_convert_with_the_width_backdrop_and_paths(self):
        with tempfile.TemporaryDirectory() as fake, tempfile.TemporaryDirectory() as out:
            home = Path(fake) / "fake tools"
            home.mkdir()
            calls, script, python, tool = (home / name for name in ("calls.jsonl", "rsvg_convert.py", "python", "rsvg-convert"))
            script.write_text(f"import json, sys\nopen({str(calls)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
            # a shebang breaks on a space or past the kernel length limit, so sh starts the interpreter instead
            tool.write_text(f'#!/bin/sh\nexec {shlex.quote(str(python))} {shlex.quote(str(script))} "$@"\n')
            # an interpreter under a spaced path keeps that tested; it runs the real one, so a venv stays a venv
            python.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
            for executable in (tool, python):
                executable.chmod(0o755)
            run = render(out, f"{home}{os.pathsep}{os.environ.get('PATH', '')}")
            self.assertEqual(run.returncode, 0, run.stderr)
            stem = Path(out) / TEMPLATE.stem
            self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], [
                ["-w", "1400", "-b", "#ffffff", "-o", f"{stem}-light.png", f"{stem}-light.svg"],
                ["-w", "1400", "-b", "#191919", "-o", f"{stem}-dark.png", f"{stem}-dark.svg"],
            ])
            for theme in ("light", "dark"):
                self.assertNotIn("var(--", Path(f"{stem}-{theme}.svg").read_text(), f"the {theme} SVG still holds a CSS variable")


if __name__ == "__main__":
    unittest.main()
