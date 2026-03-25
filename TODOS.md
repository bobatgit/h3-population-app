# TODOS

## Open

### Playwright E2E Test Suite — Region History State Machine

**What:** Add Playwright E2E tests for the region history system introduced in the Region History + Cloud Run sprint.

**Why:** The "exactly 2 checked → compare enables" logic, delete cascades, and 10-region limit are edge cases with no test coverage. `/qa` catches visible regressions but not subtle state bugs that could break silently across future sprints.

**Pros:** Demo-day confidence; protects the region history state machine as new features are added; establishes the test infrastructure for future sprints.

**Cons:** ~1 hour CC time to scaffold Playwright from scratch; adds `node_modules` and a CI consideration.

**Context:** As of 2026-03-25, all 17 new code paths from Feature 1 are untested. Priority flows: (1) draw-save-compare, (2) tile popup, (3) delete cascade, (4) empty region toast. Test plan at `~/.gstack/projects/bobatgit-h3-population-app/bob-master-eng-review-test-plan-20260325-222108.md`.

**Depends on:** Feature 1 implementation complete.

---

## Resolved

- **Create DESIGN.md** — completed 2026-03-25 via `/design-consultation`. DESIGN.md written to repo root.
- All QA issues (ISSUE-001 through ISSUE-009) resolved as of 2026-03-24 on branch `gstack-rewrite`. Zero open bugs.
