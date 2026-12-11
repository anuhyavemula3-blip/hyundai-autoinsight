# Design system: night drive

A ground-up redesign (branch `ui-redesign`). Two registers share one system:

- **Brand** (sign-in, assistant welcome, library header): cinematic, expressive, motion-led. A night road, light trails and a car, in original vector art with no stock photography or Hyundai marks.
- **Product** (answers, tables, document rows, forms): calm, dense, legible. The scene never sits behind reading text.

## Themes
Light is the default; dark is the original night scene. A sun/moon switch (`components/ThemeToggle.tsx`) sets `data-theme` on `<html>`, persists to `localStorage` (`autoinsight-theme`), and crossfades via the View Transitions API (class-based fallback). All colors are CSS variables; the scene re-lights for morning in light mode.

## Color (dark values shown; light overrides live in `:root[data-theme="light"]`)
| Token | Value | Use |
|---|---|---|
| `--bg` / `--bg-2` | `#060a12` / `#090f1b` | Page, table well |
| `--surface` / `-2` / `-3` | `#0d1422` / `#131c2e` / `#1a2539` | Panels, hover, chips |
| `--ink` / `-2` / `-3` | `#eef3fb` / `#b7c3d8` / `#8b9bb5` | Text, all ≥ 4.5:1 on surfaces |
| `--accent` | `#46b9ff` | Primary action, focus, citations (signal blue) |
| `--amber` | `#ffb86b` | Headlight accent: emphasis word, numerals, progress glow |
| `--ok` `--warn` `--bad` | `#52e0a1` `#ffc65c` `#ff8478` | Support level, processing, errors (with tints) |

## Type
Bricolage Grotesque (display, 700-800, tight tracking) for headings and numerals; Instrument Sans for body and UI. Display scale is fluid (`clamp`) up to ~5.2rem on sign-in; product text stays 13-17px. Tabular numerals everywhere.

## Imagery (`components/Scene.tsx`)
Layered scene: sky gradient, parallax city silhouette, wet road with moving lane dashes, canvas light trails and bokeh, an SVG SUV with reflection, headlight beam and spinning wheels, vignette and film grain. Pointer parallax on desktop. Variants: `full` (sign-in), `hero` (assistant welcome), `strip` (library header, trails only). To use real photography, replace the `.scene-car` layer with an `<img>` and keep the trails and vignette above it.

## Motion
- Entrance: `reveal` rise-and-fade with per-element delay; car drives in on load; view transition on route change.
- Ambient: light trails, lane dashes, wheel spin, suspension bob, lamp flicker (all paused off-screen).
- Feedback: button sheen sweep, starter tiles lift, composer glow, headlight "scan" bar while searching, citation flash, upload drop pulse.
- `prefers-reduced-motion`: animations collapse to instant, trails render one static frame.

## Layout
Left rail (labels, light-beam underline on current page) + content. At 820px the rail becomes a bottom tab bar and conversation history becomes a slide-over. The library switches table to stacked rows by container width.
