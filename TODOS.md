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

## QA-Deferred Bugs (from /qa run 2026-03-23)

### ISSUE-003 — Mobile layout: control panel covers full viewport
**Severity:** Low | **Category:** UX
On 375×812px, the 320px control panel is positioned absolute with no collapse toggle. Users can't see the full map on mobile without scrolling past the panel. Fix: add a collapse/expand toggle button for mobile viewports.

### ISSUE-004 — Server returns 500 for invalid API params
**Severity:** Low | **Category:** API
`/api/hexagons?min_lat=abc` causes an unhandled ValueError in `server.py:97`, returning a 500. Should catch ValueError and return 400 with a descriptive message.

### ISSUE-005 — "Hide empty tiles" toggle has no visible effect
**Severity:** Low | **Category:** UX
All hexagons in the DB have population ≥ 1009 (empty tiles excluded during build). The toggle sets `min_pop=1 vs 0` but never changes what's shown. Consider either removing the toggle or explaining in the label that all stored hexagons are populated.
