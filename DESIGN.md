# Design system

Built following [Impeccable](https://github.com/pbakaus/impeccable): Operate mode, restrained palette, one family, fixed type scale, designed states, and its "craft floor" bans (no eyebrow labels, side-stripe borders, gradient text, nested cards, emoji-as-icons, decorative motion).

## Color (light, chosen for daylight desk use)
| Token | Value | Use |
|---|---|---|
| `--bg` | `#f3f5f8` | App background |
| `--panel` | `#ffffff` | Content surfaces |
| `--panel-2` | `#e8ecf2` | Second neutral: rail, table heads |
| `--ink` / `--ink-2` / `--ink-3` | `#101a2b` / `#435063` / `#596578` | Text; all ≥ 4.5:1 on panel and bg |
| `--accent` | `#00316b` | Primary action, selection, citations only |
| `--accent-tint` | `#e3ebf7` | Selected/active surfaces, citation chips |
| `--ok` `--warn` `--bad` | `#17663f` `#7d4e08` `#a5231b` + tints | Support level, processing result, errors |
| `--focus` | `#1f6feb` | Keyboard focus ring (2 px + 3 px glow on inputs) |

## Type
Hanken Grotesk (system sans fallback) for everything. Fixed rem scale, ratio ≈1.2: 12 / 13 / 15 / 17 / 20 / 24 / 30 px. Tabular numerals on, so spec columns align. Prose measure capped at 72ch; tables run wider inside a scroll container.

## Shape and depth
Radii 6 / 10 / 14. Shadow only on the assistant answer and composer, offset + soft blur. Hairline borders elsewhere.

## Components and states
Buttons (primary / ghost / danger / small), inputs, pills (ok / warn / bad / info / plain), citation chips, disclosure panels, drop zone, document rows, progress bar. All have hover, focus-visible, disabled; async ones have loading; documents have processing and failed; lists have skeleton and empty states; destructive actions confirm inline (no modals).

## Layout
Side rail (second neutral) + content. ≤ 820 px: rail becomes a bottom tab bar. The Library switches from a table to stacked rows by **container width**, since the rail changes the column's width independent of the window. Comparison tables scroll horizontally inside their own region with a sticky first column.

## Browser surfaces themed
Text selection, caret color, thin scrollbars, focus rings, tabular numerals, `prefers-reduced-motion`.

## Motion
150–250 ms ease-out on state changes only (hover, progress, disclosure, citation flash). No page-load choreography.
