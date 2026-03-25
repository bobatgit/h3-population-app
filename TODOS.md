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

## Resolved

All QA issues (ISSUE-001 through ISSUE-009) resolved as of 2026-03-24 on branch `gstack-rewrite`. Zero open bugs.
