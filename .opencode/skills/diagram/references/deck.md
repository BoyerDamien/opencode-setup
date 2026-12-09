# Slide decks

`assets/deck/template.html` is the house slide deck: one self-contained HTML file,
one slide per screen, light and dark themes, Electra palette, 8 pixel grid. Copy it,
delete the slide types you do not need, fill the rest.

## When to use

- **A talk, a brainstorm, a review in front of people.** Anything presented, not read.
- **Not for a doc that people read alone.** Write markdown with the `prose` skill instead.
- **Not for one picture.** A single diagram is an SVG from the main skill.

## Slide types

Each slide in the template sits under a `<!-- type: ... -->` comment. Its placeholder
text says how to use it.

| Type | Markup | Use it for |
|---|---|---|
| `cover` | Electra logo, `h1`, `ul.lead-list`, `p.note` | Title, date, audience, three promises |
| `agenda` | `ol.agenda` | Four to six parts, one line each |
| `part` | `section.slide.part` | Divider before each agenda part, teal left rail |
| `quote` | `blockquote.quote`, `ul` | A sourced definition, then the points it backs |
| `bullets` | `h2`, `ul`, `ul.sub` | One headline, three bullets |
| `diagram` | `div.diagram` inline SVG | Boxes and arrows drawn in the slide itself |
| `stats` | `div.stats`, `p.lead` | Four numbers with labels, one line of meaning |
| `quotes` | `div.cards.quotes` | Four verbatim survey answers in one row |
| `cards` | `div.cards.uc` | Use cases in a two-column grid, command row last |
| `columns` | `div.cols.three`, `.col.teal`, `.col.warn` | Three options with one rule each |
| `key-value` | `dl.kv` | Terms and their one-line definitions |
| `comparison` | `table.cmp`, `.y`, `.n`, `.m` | Options scored per criterion, in color |
| `verdict` | `div.verdict`, `ul.emo-list` | Pains on the left, wins on the right |
| `split` | `blockquote.said`, `div.split`, `pre` | A user's ask beside a terminal transcript |
| `big-number` | `p.big` | One number that carries the slide |
| `next-steps` | `table.next` | Steps with their Linear issue on the right |
| `closing` | `h1`, `ul` of links | The closing question and reading links |

## How to fill

1. **Copy the template** next to the doc that owns the talk, named after the talk.
2. **Keep the slide order of a story:** cover, agenda, then one `part` per agenda item,
   then `next-steps` and `closing`.
3. **Write slide text per the `prose` skill.**
4. **Color carries meaning, never decoration.** `<em>` and `.ok-t` are teal for
   the good news, `.warn-t` is orange for the problem, `table.cmp .n` is red for
   a failure.
5. **Draw diagrams by the SVG template rules** with the `.box`, `.arrow` and `.t-*`
   classes of the `diagram` slide.
   The slide SVG passes the layout gate like any diagram: keep its `viewBox` at
   `0 0 1000 <height>`, save it to its own file, and run
   `python3 <skill-dir>/scripts/layout.py` on that file.
   A template kind (C4, AWS, Kubernetes) goes on a slide as
   `<img src="diagrams/<name>.svg">`. Pasted inline, its stylesheet overrides
   the deck colors on every slide.
6. **Change the eyebrow and counter text, never the CSS tokens.** The `:root` block holds
   palette rows only. A new color goes into `assets/electra.css` and a palette row in `style.md` first.
   A token named like one in `assets/electra.css` carries its value. Deck-only tokens use a prefix
   `scripts/tests/test_deck_tokens.py` whitelists: `--deck-`, `--bg`, `--code-`, `--sans` or `--mono`.
7. **Render both themes and look at every slide** before sharing: serve the folder on
   `127.0.0.1`, screenshot each slide with `prefers-color-scheme` set to light, then dark.

The deck follows the viewer's color scheme. To force one, set
`<html lang="en" data-theme="dark">` or `data-theme="light"`.

## Publish to Notion

Place the deck as an HTML embed per the `notion` skill's embed rule. It renders as a
live, isolated preview.

**Select the embed before using the keyboard.** The preview only gets key
presses once it has focus.

## Gotchas

- **`Aeonik` is not embedded.** Machines without it fall back to the system sans, see
  the `Aeonik` gotcha in `SKILL.md`.
- **JetBrains Mono is not embedded either.** The deck makes no font request, so machines
  without it show code in `ui-monospace`.
- **The slide memory uses `localStorage`.** A sandbox that blocks it starts at slide 1.
- **One `.slide` per screen.** A slide taller than the screen breaks the snap, so split it.
