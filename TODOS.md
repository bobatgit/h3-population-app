# TODOS

## Open

### Playwright E2E Test Suite — Region History State Machine

**What:** Add Playwright E2E tests for the region history system introduced in the Region History + Cloud Run sprint.

**Why:** The "exactly 2 checked → compare enables" logic, delete cascades, and 10-region limit are edge cases with no test coverage. `/qa` catches visible regressions but not subtle state bugs that could break silently across future sprints.

**Context:** As of 2026-03-25, all 17 new code paths from Feature 1 are untested. Priority flows: (1) draw-save-compare, (2) tile popup, (3) delete cascade, (4) empty region toast. Test plan at `~/.gstack/projects/bobatgit-h3-population-app/bob-master-eng-review-test-plan-20260325-222108.md`.

**Depends on:** Feature 1 implementation complete.

---

## Resolved

- **Create DESIGN.md** — completed 2026-03-25 via `/design-consultation`. DESIGN.md written to repo root.
- All QA issues (ISSUE-001 through ISSUE-009) resolved as of 2026-03-24 on branch `gstack-rewrite`. Zero open bugs.
- **ISSUE-001: activeBands d1/d2/d3 false by default** — c5da1c7 was a false positive. d1/d2/d3 off by default is intentional design: sparse bands would fetch millions of low-value tiles on startup. Reverted in commit (2026-03-27). d4–d7 active on load; users opt in to d1–d3.
- **Adversarial review fixes (ship 2026-03-27)** — Fixed: TILE_STREAM_LIMIT cap (200K, OOM prevention), lat/lng input validation, get_stats/get_region_stats try/finally, AbortError spinner hang, truncated-stream toast. Commit 48e291c.
