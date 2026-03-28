# Next Iteration — Feature Requests & Feedback

## Shipped (2026-03-28)

Client-side full dataset preload + R6 zoom gate — **SHIPPED to Cloud Run** (revision h3-population-app-00007-6zh).
QA score: 97/100. Live at https://h3-population-app-62381780549.europe-west1.run.app

---

## User Feedback (2026-03-28)

### What's working well
- Density levels are well-received — users find them genuinely useful
- Core feature set is solid

---

## User Story: Client-Side Full Dataset Loading

**As a** data analyst,
**I want** the full R4 and R6 hexagon datasets to be loaded and cached in my browser once,
**so that** I can pan, zoom, and filter the map instantly without waiting for repeated network requests.

---

### Background

Under the current model, every map pan/zoom fires a new `/api/hexagons` request bounded to the visible viewport. Data analysts exploring large areas find this slow and disruptive to their workflow. The fix is to load the entire dataset for each resolution once, upfront, and serve all subsequent interactions from a client-side cache.

---

### Acceptance Criteria

**AC1 — Parallel dataset load on startup**
- Given the app loads, both R4 (~71K hexagons) and R6 (~2M hexagons) datasets begin streaming from the backend in parallel
- Neither load blocks the other; both run concurrently

**AC2 — Progress feedback**
- Given either dataset is loading, a progress bar is visible with the label "Loading dataset..."
- The progress bar reflects actual transfer progress (tiles received vs total expected)
- Once a dataset is fully loaded, the progress bar disappears

**AC3 — Client-side cache holds both resolutions**
- Given both loads complete, R4 and R6 data are held in separate client-side stores
- Switching between R4 and R6 is instant — no network request is made
- R4 data is never evicted when R6 loads, and vice versa

**AC4 — Map renders from local cache**
- Given a dataset is fully loaded, all pan, zoom, density band toggle, and filter interactions render from the local cache only
- No `/api/hexagons` requests are made after the initial load

**AC5 — All existing features work against local cache**
- Region history, compare card, stats bar, tile popups, and CSV export all continue to function correctly using the cached data

**AC6 — Complete and reliable transfer**
- Every hexagon in the database for the requested resolution is delivered to the client — no records are silently skipped or truncated
- The streaming approach must not crash or freeze the frontend tab on a mid-range consumer laptop or smartphone
- Data is streamed in chunks small enough to avoid network timeouts or memory spikes

---

### Out of Scope

- No user confirmation dialog before loading R6
- No Web Worker or additional threading libraries
- No per-tile time performance target — completeness of the transfer is the only success criterion
- No change to `/api/region_stats` or `/api/stats` endpoints

---

### Technical Notes

**Backend**
- Remove the 200K tile hard cap for full-dataset streaming requests
- Simplify `/api/hexagons` (or add a new endpoint) to stream all rows for a given resolution with no bounding-box filter — low code complexity is preferred over cleverness
- Stream in small chunks (e.g. flush every N rows) to avoid holding a large buffer in memory or triggering client-side timeouts

**Frontend**
- Store each resolution in its own `Map` keyed by H3 index
- Initiate both R4 and R6 streams on page load; render whichever resolves first
- Parse the NDJSON stream incrementally as chunks arrive — do not buffer the full response before processing

---

### Definition of Done

- [ ] Backend streams the full R4 and R6 datasets with no truncation
- [ ] Both loads run in parallel on page load
- [ ] "Loading dataset..." progress bar shown and dismissed correctly for each resolution
- [ ] Pan/zoom/filter interactions produce no `/api/hexagons` calls after load completes
- [ ] Region history, compare card, stats bar, popups, and CSV export verified against cached data
- [ ] No tab crash or freeze observed during R6 load on a standard laptop
- [ ] No new libraries or Web Workers introduced
