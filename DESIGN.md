# Pit Wall Telemetry — Design Specification

**Status**: Active specification (reflects live implementation as of 2026-12-14)

---

## 1. Identity

| Dial | Value | Evidence |
|------|-------|----------|
| ENERGY | 1 | Single dominant accent (F1 red) used only for emphasis |
| RHYTHM | 1 | 4 px base spacing, consistent vertical rhythm in panels |
| MOTION | 1 | Entrance fades, hover lifts, loading spinners, and crosshair follow; no autoplay or decorative motion |

**Identity motif**: Timing-tower numerals, hairline dividers, driver-colour coding, red identity stripe across the top bar.

---

## 2. Colour System

| Token | Hex / Value | Role | WCAG AA on Surface |
|-------|-------------|------|---------------------|
| `--f1-red` | `#E10600` | Canonical F1 brand red (fills, marks) | — |
| `--f1-red-bright` | `#FF2E1F` | **Accessible accent** — strokes, delta trace, emphasis text | 4.89:1 |
| `--f1-red-deep` | `#B30500` | Pressed / high-contrast white-on-red fills | — |
| `--f1-red-soft` | `rgba(225,6,0,0.14)` | Focus rings, highlight windows | — |
| `--pit-bg` | `#0A0A0F` | Page background | — |
| `--pit-panel` | `#15151E` | Card / panel surface (F1 near-black) | — |
| `--pit-panel-2` | `#1C1C25` | Raised surface: inputs, table heads | — |
| `--pit-panel-3` | `#24242F` | Hover / active surface | — |
| `--pit-panel-4` | `#2C2C38` | Control fill: slider rails, scrollbar thumbs | — |
| `--pit-line` | `#262633` | Hairline dividers, chart gridlines | — |
| `--pit-line-strong` | `#343444` | Emphasised borders, focus-adjacent | — |
| `--pit-text` | `#F3F3F4` | Display / headings (F1 off-white) | 16.36:1 |
| `--pit-text-body` | `#DCDCE2` | Body copy | 13.28:1 |
| `--pit-muted` | `#9C9CAA` | Secondary text, labels | 6.69:1 |
| `--pit-faint` | `#8B8B98` | Tertiary text, still AA | 4.27:1 |

**Compound colours (chart-safe, ≥ 3:1 on `--pit-panel`)**

| Compound | Hex | Contrast |
|----------|-----|----------|
| SOFT | `#FF4B3A` | 5.46 |
| MEDIUM | `#F5C842` | 11.42 |
| HARD | `#EDEDED` | 15.49 |
| INTERMEDIATE | `#3BC760` | 8.23 |
| WET | `#3B7BD9` | 4.34 |

---

## 3. Typography

| Role | Family | Source | Notes |
|------|--------|--------|-------|
| Display (headings, driver codes, labels) | `Barlow Condensed` | Google Fonts | 500/600/700, tight tracking, uppercase labels |
| Body (prose, notes, table headers) | `Titillium Web` | Google Fonts | 400/600/700, readable at 14-15 px |
| Numeric / Tabular (timings, readouts) | `Roboto Mono` | Google Fonts | 400/500/700, tabular-nums enabled |

Type scale uses a major-third ratio (1.25) with a 16 px base. Line height 1.5 for body, 1.15 for headings.

---

## 4. Layout Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  TOP BAR (60 px)  ── identity stripe, context chips, auth  │
├──────────────────────┬──────────────────────────────────────┤
│  CONTROL RAIL (292 px) │  MAIN CONTENT (flex)               │
│  ────────────────────  ├────────────────────────────────────┤
│  Event pickers         │  Verdict band (driver cards + VS)  │
│  Driver / lap pickers  │  KPI strip (5 metrics)             │
│  F1 TV auth note       │  Telemetry panel (5-row chart)     │
│                        │  ┌───────────────┬────────────────┐ │
│  sticky, scrollable    │  │ Track map     │ Corner table   │ │
│                        │  │ + sector legend│ CSV export    │ │
│                        │  ├───────────────┼────────────────┤ │
│                        │  │ Stint chart   │ Stint table    │ │
│                        │  │               │ + compound offs│ │
│                        │  └───────────────┴────────────────┘ │
└──────────────────────┴──────────────────────────────────────┘
```

- **Top bar**: sticky, translucent with backdrop blur, red identity stripe.
- **Control rail**: sticky below top bar, collapses to horizontal on ≤1024 px.
- **Panels**: `pw-panel` cards with 10 px radius, hairline borders, subtle hover lift.
- **Grid**: 4 px base spacing (`--s1..--s10`), content max-width 1760 px.

---

## 5. Component Patterns

| Component | Key Rules |
|-----------|-----------|
| **Driver card** | 92×116 portrait, 3 px colour bar on left, code + tag top row, name/team below, lap time on right |
| **KPI strip** | 5 equal columns, monospace tabular figures, delta row uses accent colour |
| **Telemetry chart** | 5 shared-x rows (Speed, Delta, Throttle, Brake, Gear); left-aligned gutter labels; follow-along crosshair with per-trace markers |
| **Track map** | Sector-coloured track line (faster driver), corner markers, direction arrow, follow-along lap position marker with heading arrow |
| **Corner table** | Sticky header, hover row highlight, winner `V_min` cell highlighted in accent red |
| **Stint chart** | Compound-colour dots, open-circle = first plotted lap of stint >1, dotted fit lines per stint |
| **Empty / Error states** | `pw-empty` (illustration + action), `pw-error` (icon + message + auth hint pre) |
| **Downloads** | Bare `<a>` styled via CSS `::after` content, disabled until callback populates `href` |

---

## 6. Interaction & Motion

| Interaction | Duration | Easing |
|-------------|----------|--------|
| Hover (cards, buttons, table rows) | 120 ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Focus ring | 120 ms | same |
| Slider drag / crosshair follow | 0 ms (instant) | — |
| Panel hover lift | 180 ms | same |
| Page entrance (staggered) | 400 ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Content update fade | 250 ms | same |
| Dropdown menu open | 150 ms | same |
| Loading spinner | 600 ms linear | continuous |
| Skeleton shimmer | 1500 ms ease-in-out | continuous |
| Status chip pulse | 2000 ms ease-in-out | continuous |
| Error shake | 200 ms ease-in-out | both |
| Button press | 120 ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| `prefers-reduced-motion` | **All transitions disabled** | — |

---

## 7. Accessibility

- All text ≥ 4.5:1 on every surface (WCAG AA normal).
- Chart colours ≥ 3:1 on `--pit-panel` (WCAG AA large).
- Focus visible on every interactive element (`:focus-visible` ring).
- No colour-only encoding (sector advantage has legend; winner cells also bold).
- `prefers-reduced-motion` respected.
- Semantic HTML: `<header>`, `<aside>`, `<main>`, `<section>`, `<table>`, `<button>`.
- ARIA labels on icon-only controls.

---

## 8. Responsive Breakpoints

| Width | Change |
|-------|--------|
| ≤ 1400 px | Track/corner and stint rows stack to single column |
| ≤ 1180 px | KPI strip → 3 columns |
| ≤ 1024 px | Shell → column; rail becomes horizontal bar above content; top bar loses sticky |
| ≤ 820 px | Topbar context chips hidden; verdict band stacks; VS divider becomes horizontal |
| ≤ 700 px | KPI strip → 2 columns; driver portrait shrinks; panel padding reduced |

---

## 9. Anti-Patterns (Explicitly Avoided)

- No gradients, glows, glassmorphism, or decorative shadows.
- No emoji icons — all marks are SVG or CSS.
- No centred subplot titles — row labels are left-aligned gutter labels.
- No colour-only state changes.
- No layout shift on hover (cards lift but don't reflow neighbours).
- No hardcoded pixel colours in components — all route through `components.theme` tokens.

---

## 10. Token Locations

| Layer | File | Purpose |
|-------|------|---------|
| Python (charts, logic) | `components/theme.py` | Single source of truth for contrast, mixing, dark-safe, compounds |
| CSS (layout, components) | `assets/style.css :root` | Mirrors Python tokens as `--pit-*` / `--f1-*` custom properties |
| Design doc | `DESIGN.md` | Specification of record for audits and handoffs |

---

## 11. Quality Gates (from antislop audit)

| Gate | Status |
|------|--------|
| Hard gate (no HIGH findings) | ✅ Pass |
| Purpose gate (findings 1, 3 resolved) | ✅ Pass |
| Liveliness (dials recorded, identity motif present) | ✅ Pass |
| Quality locks (empty states, copy accuracy) | ✅ Pass |
| Accessibility (contrast, focus, semantics) | ✅ Pass |
| Tests | 83/83 passing |

---

*This document is the living spec. When the implementation diverges, update this file.*