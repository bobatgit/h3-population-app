# TODOS

## Open

### (Optional) Migrate tile rendering from L.geoJSON to L.polygon

**What:** Replace the current `L.geoJSON` layer with a `L.layerGroup` of individual `L.polygon` instances, with population, density, and band data attached directly to each polygon object.

**Why:** The current `L.geoJSON` approach bakes colour and visibility into the layer at creation time via a `style` callback. Changing any display dimension (density band toggle, future colour mode switch) requires recreating the entire layer from scratch. `L.polygon` objects are persistent — you repaint them in place with `setStyle()`, no rebuild needed.

**Compute savings:**
- Density band toggle: currently `O(n)` layer rebuild (remove + recreate all polygons). With `L.polygon`: `O(n)` `setStyle()` calls on existing DOM/SVG elements — no allocation, no GC pressure.
- Colour dimension switch (e.g. density → population → growth rate): currently impossible without a full layer rebuild. With `L.polygon`: one `eachLayer` pass calling `setStyle()`.
- Coordinate flip eliminated: `h3.cellToBoundary()` returns `[lat, lng]` — Leaflet's native order. `L.polygon` accepts it directly. The current code flips every coordinate pair to `[lng, lat]` for GeoJSON, then Leaflet flips them back internally.

**How it makes colour dimensions easy to add:**

```js
// Define as many colour modes as you want
const COLOR_MODES = {
    density:    layer => getDensityBand(layer.h3density).color,
    population: layer => populationScale(layer.h3pop),
    growth:     layer => growthScale(layer.h3growthRate),
};

// Switching modes is one loop, no layer rebuild
function applyColorMode(mode) {
    hexLayer.eachLayer(layer => {
        layer.setStyle({ fillColor: COLOR_MODES[mode](layer) });
    });
}
```

**Data models — current vs proposed:**

Current (`L.geoJSON`) — data lives inside a GeoJSON feature properties object:
```js
// What gets passed to L.geoJSON().addData():
{
    type: 'Feature',
    geometry: {
        type: 'Polygon',
        coordinates: [[ [lng, lat], [lng, lat], ... ]]  // [lng,lat] GeoJSON order
    },
    properties: {
        h3_index:     '841f91dffffffff',
        population:   142300,
        cell_area_km2: 1770.3,
    }
}
// Accessed later as: feature.properties.population
// Colour is set once at layer creation via the style() callback — not mutable per-tile
```

Proposed (`L.polygon`) — data attached directly to the layer object:
```js
// Create polygon — coords from h3.cellToBoundary(), already [lat,lng], no flip needed
const coords = h3.cellToBoundary(h3Index);  // [[lat,lng], ...]
const density = entry.pop / H3_CELL_AREAS[resolution];
const band    = getDensityBand(density);

const poly = L.polygon(coords, {
    fillColor:   band.color,
    color:       band.color,
    weight:      0.5,
    fillOpacity: 0.72,
});

// Attach data directly to the layer instance
poly.h3index   = h3Index;
poly.h3pop     = entry.pop;
poly.h3density = density;
poly.h3band    = band.key;

// Accessed later as: layer.h3pop, layer.h3density, layer.h3band
// Colour is mutable: layer.setStyle({ fillColor: newColor }) — no rebuild
```

Managing the collection:
```js
const hexLayer = L.layerGroup().addTo(map);

hexLayer.addLayer(poly);       // add one tile
hexLayer.clearLayers();        // clear on resolution switch

// Density band filter — hide/show in place, no rebuild:
hexLayer.eachLayer(layer => {
    const visible = activeBands[layer.h3band];
    layer.setStyle({
        fillOpacity:  visible ? 0.72 : 0,
        interactive:  visible,
    });
});
```

**Cons:**
- Non-standard pattern — attaching custom properties to Leaflet layer objects works but isn't documented API. Use a `WeakMap` keyed by layer if you want to be strict.
- `L.geoJSON` `addData()` is convenient for incremental streaming. With `L.polygon` you manage `addLayer()` calls yourself — equivalent complexity but more explicit.
- Migration touches `makeLayerOpts()`, `rebuildLayer()`, `renderFromCache()`, density pill handlers, and popup/tooltip bindings. Medium scope refactor.

**Context:** Discussed 2026-03-28 after shipping client-side preload. The coordinate flip in `cellBoundaryGeoJSON()` (`[lat,lng] → [lng,lat]`) and the layer rebuild in `rebuildLayer()` are the two concrete pain points this resolves. The colour dimension use case is the stronger long-term motivation — the app currently has one colour axis (density band) and there's no clean path to adding a second without this change.

**Depends on:** Client-side preload feature shipped (it is — as of 2026-03-28). h3-js vendored (it is).

---

### E2E Test Suite — Playwright

**What:** Add Playwright E2E tests covering the two major untested feature areas: the region history system and the client-side preload lifecycle.

**Why:** No automated test infrastructure exists. `/qa` catches visible regressions but not subtle state bugs that break silently across sprints.

#### Client tests (browser behavior)

- **Region history state machine:** "exactly 2 checked → compare enables" logic, delete cascades, 10-region cap, empty region toast
- **Preload lifecycle:** R4 loads on page load with progress bar → pan/zoom with zero `/api/hexagons` calls; R6 preload on first click, background continuation when switching back to R4
- **Render from cache:** viewport tiles render correctly post-preload; density band toggle produces no API calls
- **CSV export:** full 71K-tile cache export (R4 fully loaded) vs visible-viewport-only fallback (pre-load)
- **Stream error fallback:** truncated stream does not set `r4FullyLoaded`/`r6FullyLoaded`; app falls back to API correctly
- **R6 zoom gate:** button disabled below zoom 8, auto-switch to R4 on zoom-out, auto-restore on zoom-in

#### Server tests (API behavior)

- **`/api/full_dataset`:** returns `_meta` first line with correct `total`; emits `{"_done":true}` as final line; returns 429 when semaphore is saturated (mock 2 concurrent streams)
- **`/api/hexagons`:** bounding box filter correctness; antimeridian split query; `_meta.truncated: true` when 200K cap is hit
- **`/api/region_stats`:** tier counts match raw data; antimeridian split; empty bounding box returns zeroes
- **Input validation:** lat/lng out of range, unsupported resolution, non-integer parameters all return 400

**Depends on:** Both region history and client-side preload features shipped (they are, as of 2026-03-28).

---

## Resolved

- **Create DESIGN.md** — completed 2026-03-25 via `/design-consultation`. DESIGN.md written to repo root.
- All QA issues (ISSUE-001 through ISSUE-009) resolved as of 2026-03-24 on branch `gstack-rewrite`. Zero open bugs.
- **ISSUE-001: activeBands d1/d2/d3 false by default** — c5da1c7 was a false positive. d1/d2/d3 off by default is intentional design: sparse bands would fetch millions of low-value tiles on startup. Reverted in commit (2026-03-27). d4–d7 active on load; users opt in to d1–d3.
- **Adversarial review fixes (ship 2026-03-27)** — Fixed: TILE_STREAM_LIMIT cap (200K, OOM prevention), lat/lng input validation, get_stats/get_region_stats try/finally, AbortError spinner hang, truncated-stream toast. Commit 48e291c.
