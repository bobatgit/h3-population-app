# TODOS

## Design Debt

### Create DESIGN.md

**What:** Capture the visual design system established during the Demo Weapon sprint — pill toggle specs, comparison card typography scale, color tokens (tier colors, accent green, text grays), layout grid (left sidebar 240px, comparison card 200px).

**Why:** All visual decisions currently live only in the CEO plan. If this grows to Approach C (Comparison Engine) or Approach B (Self-Serve Platform), these decisions will be re-made ad-hoc without the reasoning behind them.

**Pros:** Prevents design drift across sprints. Makes `/design-consultation` and future `/plan-design-review` runs faster and more specific.

**Cons:** Overhead for a single-sprint tool; premature if the demo doesn't get a greenlight.

**Context:** Demo Weapon design decisions documented in `~/.gstack/projects/bobatgit-h3-population-app/ceo-plans/2026-03-23-demo-weapon-full-sprint.md` under "Design Decisions." Run `/design-consultation` to generate DESIGN.md from those decisions.

**Depends on:** Demo Weapon shipped and greenlit by VP.

---

## QA-Deferred Bugs

**QA run 2026-03-23** — found ISSUE-001 through ISSUE-008; 001 and 002 fixed immediately, 003–008 tracked below.
**QA run 2026-03-24** (branch gstack-rewrite) — 0 new issues found. All prior bugs resolved.

### ISSUE-003 — Mobile layout: control panel covers full viewport
~~**Severity:** Low | **Category:** UX~~
**Fixed** (2026-03-24, branch gstack-rewrite) — added `.mobile-toggle` hamburger button (visible ≤600px); panel defaults hidden and toggles open/closed. Panel expands to full viewport width on mobile.

### ISSUE-004 — Server returns 500 for invalid API params
~~**Severity:** Low | **Category:** API~~
**Fixed** by Demo Weapon sprint (2026-03-24, branch gstack-rewrite) — `try/except ValueError` added to both `/api/hexagons` and `/api/region_stats`.

### ISSUE-005 — "Hide empty tiles" toggle has no visible effect
~~**Severity:** Low | **Category:** UX~~
**Resolved** by Demo Weapon sprint (2026-03-24) — toggle removed; Low tier now uses `min: 1` which excludes empty hexagons at the API level.

### ISSUE-008 — Leaflet attribution clipped under stats bar
~~**Severity:** Low | **Category:** Visual~~
**Fixed** (2026-03-24, branch gstack-rewrite) — bumped `.stats-bar` `bottom` from `10px` to `24px`, giving Leaflet attribution room below the bar.

### ISSUE-009 — Region comparison card shows no stats after drawing
~~**Severity:** High | **Category:** Bug~~
**Fixed** (2026-03-24, branch gstack-rewrite) — `style.display = ''` in the `L.Draw.Event.CREATED` handler was removing the inline style on `regionABlock`, `regionBBlock`, `compareDivider`, and `equalAreaNote`, causing them to fall back to their CSS class default of `display: none`. Changed to `style.display = 'block'` in `static/index.html` lines 843, 850, 851.
