# Design System — H3 Population Explorer

## Product Context
- **What this is:** An interactive geo-data visualization tool for exploring global population density using H3 hexagonal tiles
- **Who it's for:** Small internal team and demo audiences (5–10 simultaneous users); stakeholders evaluating population data
- **Space/industry:** Geospatial data visualization / cartographic tooling
- **Project type:** Single-page web app — full-screen map is the hero, sidebar panel controls filters, floating overlays display analytics

## Aesthetic Direction
- **Direction:** Cartographic Instrument — precise, restrained, data-forward
- **Decoration level:** Minimal — typography and spacing carry the weight; the tier heat scale and region color palette provide all visual interest
- **Mood:** The UI is infrastructure for the map, not a product in its own right. Every chrome element should be invisible until needed. Users should feel they are looking at a precision instrument, not a web app.
- **Design philosophy:** Controls are sans-serif. Data is monospace. Map is the canvas. UI floats above it, never competes.

## Typography
- **UI / Controls / Labels:** `-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif` — system stack, zero loading cost, native rendering on every platform
- **Data identifiers / Values:** `'Menlo', 'Monaco', 'Cascadia Code', 'Consolas', monospace` — system monospace stack, zero loading cost
  - Applied to: H3 index display, region names (`#2834-01`), population values in popups, stat bar numbers
  - Semantic rule: if it's a UI label, use sans. If it's a data value or identifier, use monospace.
- **Loading strategy:** Both stacks are system fonts — no external font loading, no FOUT, no CDN dependency
- **Scale:**

| Name | Size | Weight | Use |
|------|------|--------|-----|
| heading | 15px | 700 | Panel title |
| subhead | 13px | 700 | Section headers, card titles |
| body | 13px | 400 | Compare card stats, info text |
| label | 11px | 700 | Control group labels (uppercase + tracking) |
| micro | 10px | 400 | Legend sub-labels, info notes |
| data-lg | 15px | 700 | Stat bar values (monospace) |
| data-md | 14px | 700 | Popup population values (monospace) |
| data-sm | 13px | 600 | Region names, H3 indices (monospace) |
| data-xs | 11px | 400 | Inline data rows (monospace) |

## Color

- **Approach:** Restrained — one accent, semantic heat scale for data, neutrals for chrome

### Accent
- **Primary:** `#0d9488` — cartographic teal. 40-year history in hydrological and geographic cartography. Reads "geographic precision," not "web app default."
- **Primary hover:** `#0f766e`
- **Primary dim (light bg):** `#ccfbf1` — used for active states, pill backgrounds
- **Primary border:** `#5eead4`

### Density Heat Scale — 7 bands (supersedes 3-tier scale as of 2026-03-27)

Colors are keyed to **density (pop / km²)**, not raw tile population. This makes the map zoom-invariant: the same geography shows the same color at R4 and R6.

| Band | Range (pop/km²) | Color | Notes |
|------|-----------------|-------|-------|
| d1 | < 9 | `#c8b890` | Very sparse — agriculture, tundra |
| d2 | 10 – 99 | `#f0c080` | Sparse — former "low" anchor |
| d3 | 100 – 499 | `#e09840` | Low-moderate |
| d4 | 500 – 999 | `#d06020` | Moderate — former "mid" anchor |
| d5 | 1,000 – 4,999 | `#b84010` | Dense suburban |
| d6 | 5,000 – 10,000 | `#982010` | Urban |
| d7 | > 10,000 | `#8b1a1a` | Urban core — former "high" anchor |

- **CSS classes:** `.hist-bar.d1` through `.hist-bar.d7`, `.tier-dot.d1` through `.tier-dot.d7`
- **Rationale:** The amber → crimson progression is preserved and extended. Former tier anchors (low/mid/high) are embedded at d2/d4/d7.

### Region Color Palette (assign in order, cycling)
```js
const REGION_COLORS = [
  '#ff7800', // 1 — orange  (matches legacy swatch-a)
  '#0d9488', // 2 — teal    (matches new accent)
  '#2ecc71', // 3 — green
  '#9b59b6', // 4 — purple
  '#e74c3c', // 5 — red
  '#1abc9c', // 6 — teal-green
  '#f39c12', // 7 — amber
  '#34495e', // 8 — slate
  '#e91e8c', // 9 — pink
  '#00bcd4', // 10 — cyan
];
```

### Surface & Background
- **Panel / sidebar background:** `#f7f8fa` — 1 step off white. Separates the UI layer from map tiles without a heavy "gray app" feeling.
- **Card surface:** `#ffffff`
- **Border:** `#e5e7eb`
- **Border light:** `#f3f4f6`

### Text
- **Text primary:** `#111827` (headings, stat values)
- **Text secondary:** `#374151` (body, control labels)
- **Text muted:** `#6b7280` (secondary labels)
- **Text subtle:** `#9ca3af` (placeholders, micro text)
- **Text faint:** `#d1d5db` (disabled states)

### Semantic
- **Error:** `#dc2626`
- **Success:** `#059669`
- **Warning:** `#d97706`
- **Info:** use accent teal

### Shadows
- **Small:** `0 1px 3px rgba(0,0,0,0.08)` — for tight components
- **Medium:** `0 2px 10px rgba(0,0,0,0.2)` — panels and cards
- **Large:** `0 4px 24px rgba(0,0,0,0.15)` — modals, elevated overlays

### Dark Mode
- Surface: `#1a1f2e` / Raised: `#1e2533` / BG: `#0f1117`
- Accent: `#14b8a6` (teal-500 — slightly brighter in dark)
- Border: `#2e3647` / Border light: `#232b3a`
- Text: inverted — primary `#f1f5f9`, secondary `#cbd5e1`, muted `#94a3b8`
- Tier heat scale: unchanged — heat colors read well on dark backgrounds
- Strategy: reduce surface brightness; do not change accent saturation aggressively

## Spacing
- **Base unit:** 4px
- **Density:** Compact — this is a data-dense control sidebar; generous spacing wastes screen real estate
- **Scale:**

| Token | Value | Use |
|-------|-------|-----|
| 2xs | 2px | Internal component gaps |
| xs | 4px | Tight padding |
| sm | 6–8px | Standard gap between items |
| md | 12–14px | Control group internal padding |
| lg | 20–24px | Between major sections |
| xl | 32–48px | Page-level spacing |

- **Sidebar padding:** 14–15px
- **Control group bottom margin:** 13–14px
- **Button padding:** 8–9px vertical / 14–16px horizontal

## Layout
- **Approach:** Grid-disciplined — fixed sidebar, floating overlays at extremes
- **Sidebar:** 240px, fixed left, `max-height: calc(100vh - 30px)`, scrollable
- **Compare card:** 220px, fixed top-right, `z-index: 1000`
- **Stats bar:** Fixed bottom, `left: 260px`, `right: 10px`, height ~50px
- **Map:** Fills remaining space (position absolute, inset 0, z-index 1)
- **Mobile breakpoint:** 600px — sidebar collapses behind hamburger toggle. Regions panel scrollable within collapsed panel.

## Border Radius
- **Panels / cards:** `8px`
- **Buttons:** `5–6px`
- **Pills / tier toggles:** `20px` (full pill)
- **Small elements (swatches, chips):** `2–4px`
- **Histograms:** `3px`
- **Rule:** Radius scales with element size. Do not apply uniform border-radius to all elements — the hierarchy matters.

## Motion
- **Approach:** Minimal-functional — only transitions that aid comprehension
- **Easing:** `ease-out` (enter) / `ease-in` (exit) / `ease-in-out` (state change)
- **Durations:**
  - Micro (hover, active): 100–150ms
  - Short (button fill, panel appear): 150ms
  - Toast: 150ms fade-in, 150ms fade-out, 2500ms hold
- **What moves:** Button state changes, tier pill active/inactive, compare button fill, region row fade-in on save, toast appear/dismiss
- **What does not move:** Panel layout, map overlays, stats bar — these are static chrome

## Component Patterns

### Density pills
Compact vertical stack (`border-radius: 10px`, `padding: 2px 7px`, `font-size: 10px`). Each pill uses its band color as background (always visible); `opacity: 0.28` when inactive. Font: UI sans, 10px 700.

### Region rows
Three-zone layout: [checkbox 44×44px touch target] [color swatch 10×10px] [name + meta + histogram]. Name in monospace. Delete `×` on hover with `aria-label`.

### Density histogram
Seven `<div class="hist-bar d1">` through `<div class="hist-bar d7">` children with percentage widths. Shared class `tier-histogram`, modifier `tier-histogram--inline` for 7px height (region rows) vs 10px (compare card). Bar widths in the stats panel histogram are relative to the max band count; in mini histograms they are relative to total tile count.

### Tile popup
White background, system monospace for H3 index and population value. Density shown as a filled `.density-chip` (colored background, white text). Min-width: 180px.

### Toast
Dark background (`#1f2937`), white text, bottom-center, `bottom: 80px`, `z-index: 2000`. Max 1 visible at a time. 150ms fade-in → 2500ms → 150ms fade-out.

### Compare card delta row
Positive deltas: `#059669` (success green). Negative deltas: `#dc2626` (error red). Use both absolute and percentage: `+1.2M (+128%)`.

## Accessibility
- Color is never the only differentiator — region names and row position distinguish regions in addition to color swatch
- All interactive elements have visible focus states
- Checkbox touch targets: 44×44px minimum (wrap in `<label>` with min dimensions)
- `×` delete buttons: `aria-label="Delete region [name]"`
- Regions panel container: `role="list"`, rows: `role="listitem"`
- "Compare Selected" button: `aria-disabled="true"` when <2 regions checked (keep focusable)
- Contrast: tier-low on white requires dark text (`#c48000` not `#f0c080`)

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-03-25 | Initial design system created | Inferred from existing index.html tokens + /design-consultation session |
| 2026-03-25 | Accent: `#0d9488` teal replaces `#4CAF50` Material green | Cartographic teal signals geographic precision; Material green is a generic default with no product character |
| 2026-03-25 | Panel background `#f7f8fa` replaces pure white | 1-step off-white separates UI layer from map tiles; eliminates flat white-on-white |
| 2026-03-25 | System monospace for data identifiers | Semantic split: controls = sans, data = mono. H3 indices and region IDs read as technical references, not UI labels |
| 2026-03-25 | Tier heat scale kept exactly as-is | `#f0c080 → #d06020 → #8b1a1a` is the strongest existing design element — heat logic is correct and intuitive |
| 2026-03-25 | Region color palette (10 colors) | Fixed assignment in order, cycling. Colors 1–2 match legacy swatch-a/swatch-b for continuity |
