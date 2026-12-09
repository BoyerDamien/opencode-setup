"""Deck tokens against electra.css. Run every diagram test from the skill directory: python3 -I -B -m unittest discover -s scripts/tests."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets"
DECK_ONLY = ("--bg", "--deck-", "--code-", "--sans", "--mono")
TOKEN = re.compile(r"(--[\w-]+):([^;}]+)")
FETCH_ATTR = re.compile(r"""\b(?:src|href|srcset|data|poster)\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", re.I)
EXTERNAL = re.compile(r"(?:^|[\s,])(?:https?:)?//", re.I)


def themes(css, light, dark):
    base = dict(TOKEN.findall(re.search(light, css).group(1)))
    return base, {**base, **dict(TOKEN.findall(re.search(dark, css).group(1)))}


class DeckTokens(unittest.TestCase):
    def test_shared_names_carry_the_electra_values(self):
        electra = themes((ASSETS / "electra.css").read_text(), r":root\{([^}]*)\}",
                         r"@media \(prefers-color-scheme:dark\)\{:root\{([^}]*)\}")
        template = (ASSETS / "deck" / "template.html").read_text()
        deck = themes(template, r":root\{([^}]*)\}", r':root\[data-theme="dark"\]\{([^}]*)\}')
        _, media = themes(template, r":root\{([^}]*)\}",
                          r'@media \(prefers-color-scheme: dark\)\{\s*:root:not\(\[data-theme="light"\]\)\{([^}]*)\}')
        for theme, ours, theirs in zip(("light", "dark", "system dark"), (*deck, media), (*electra, electra[1])):
            for name, value in ours.items():
                if name.startswith(DECK_ONLY):
                    continue
                with self.subTest(theme=theme, token=name):
                    self.assertIn(name, theirs, "deck-only tokens take a prefix from DECK_ONLY")
                    self.assertEqual(value.strip(), theirs[name].strip())

    def test_deck_md_names_the_deck_only_prefixes(self):
        doc = " ".join((ASSETS.parent / "references" / "deck.md").read_text().split())
        named = re.search(r"test_deck_tokens\.py` whitelists: (.*?)\.(?:\s|$)", doc)
        sentence = "references/deck.md, the sentence 'Deck-only tokens use a prefix `scripts/tests/test_deck_tokens.py` whitelists: ...'"
        self.assertIsNotNone(named, f"{sentence} is gone or reworded: restore it, or change this pattern with it")
        self.assertEqual(sorted(re.findall(r"`(--[\w-]+)`", named.group(1))), sorted(DECK_ONLY),
                         f"{sentence} and the DECK_ONLY tuple in scripts/tests/test_deck_tokens.py list different prefixes: update both")

    def test_opening_a_deck_fetches_nothing(self):
        template = (ASSETS / "deck" / "template.html").read_text()
        fetches = [m[0] for tag in re.findall(r"<(?!a\b)\w[^>]*>", template, re.I)
                   for m in FETCH_ATTR.finditer(tag) if EXTERNAL.search(m[1].strip("\"'"))]
        fetches += re.findall(r'@import|url\(\s*["\']?(?:https?:)?//', template)
        self.assertEqual(fetches, [])


if __name__ == "__main__":
    unittest.main()
