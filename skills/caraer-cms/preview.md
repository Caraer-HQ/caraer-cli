# Fast CMS v2 preview & listing modules

Companion to [SKILL.md](SKILL.md) for CMS v2 Astro listing and preview sections
(`kind: "section"`, `category: "listing"` or `"previews"`): record card grids
with optional sidebar filters, search, and pagination.

For CRM object preview layout schemas, use `caraer-previews`, not this guide.

## 1. SSR data fetching (single query, immediate first paint)

Render the first page of cards (`records.slice(0, pageSize)`), total count, and
sidebar filter controls in the initial SSR HTML via `locals.listRecords(...)` so
card info and filters appear before client JavaScript runs.

Keep SSR to **one** `locals.listRecords(...)` call. Only fetch past `pageSize`
when sidebar filters need distinct option values from matching records:

```ts
const fetchLimit = filterKeys.length > 0
  ? Math.min(100, Math.max(pageSize * 8, 24))
  : pageSize;

const result = await locals.listRecords({
  object,
  limit: fetchLimit,
  filter: staticFilter,
  publishedOnly: fields.published_only,
  ...recordListOrder,
});
```

- **Select vs. non-select filter properties**: `facetProperties` only returns
  schema options for select properties (including 0-match options) and omits
  non-select properties such as free-text `location`. Derive filter options
  from the single SSR fetch (`uniqueOptions`) rather than issuing a second
  fallback `listRecords` call during SSR, unless every configured filter is
  guaranteed to be a select property and showing 0-match options is intended.
- **Cache tags and clean records**: call `locals.tag(\`object:${object}\`)`
  whenever `listRecords` succeeds, and filter out `sample-` records.
- **Property binding**: read configured property names from `rawFields` (for
  example `rawFields.title_property`), not `fields`, which resolves
  `PROPERTY_*` against the current page record.

## 2. Card images (never starve text, filters, or LCP)

- **Right-size and proxy raster photos**: route card images through
  `/caraer/asset?...&w=<width>` sized to roughly `2x` the rendered card width
  (for example `w=700` for ~350 px cards), and pass `pageUuid={card.uuid}` so
  `/caraer/asset` authorizes against the record that owns the image. Leave
  `.svg` and `.gif` URLs unresized.
- **Keep priority low on listing grids**: reserve `fetchpriority="high"` for the
  page's primary above-the-fold hero image. On listing cards, use
  `loading="eager"` with `fetchpriority="auto"` on at most the first visible row
  (`index < 3`), and `loading="lazy"` with `fetchpriority="low"` on all later
  cards. Always set `decoding="async"` alongside explicit `width`, `height`, and
  CSS `aspect-ratio` to prevent layout shift.
- **Match attributes on client renders**: when cloning `<template>` cards after
  filtering or pagination, apply the same width (`w=700`), `decoding="async"`,
  `loading` (`index < 3 ? "eager" : "lazy"`), and `fetchPriority`
  (`index < 3 ? "auto" : "low"`).

## 3. Client interactivity (zero initial fetch, cache, intent preload)

- **Zero fetch on initial load**: keep `bind()` quiet on page load; issue **0**
  `POST /caraer/records` requests until the visitor interacts with filters,
  search, or pagination.
- **SSR snapshot + bounded client cache**: in `bind()`, capture the initial SSR
  page-1 state before any mutation (`initialBody`, `initialTotal`, and cloned
  initial card elements) and store subsequent `POST /caraer/records` payloads in
  a bounded in-memory `Map` (for example 30 s TTL, max 20 entries) keyed by the
  serialized request body. When `load()` hits `initialBody` or a fresh cache
  entry, restore the DOM synchronously without setting `aria-busy="true"` or
  flashing loading copy.
- **Preload only on pagination intent**: trigger `preloadNext(active)` on
  `pointerenter` or `focusin` of the pager (deduplicated against cached and
  in-flight requests) and after explicit page turns (`prev`, `next`, `pages`).
- **Race safety and debouncing**: abort superseded requests with
  `AbortController`, ignore stale completions with a monotonic `requestId`,
  debounce free-text `input` (~300 ms), and run immediately on `Enter`, `search`
  clear, checkbox `change`, chip removal, or pagination clicks.
- **Idempotent binding**: mark bound roots (`root.dataset.bound = "1"`) and
  re-run `init` on `astro:page-load` and `caraer:module-swapped` so builder
  fragment swaps re-bind without duplicate listeners.

## 4. Local testing & completion checklist

Test against a real tenant locally via `caraer-web` (`CARAER_LOCAL_APPS=../<app>`,
`CARAER_SUBDOMAIN=<subdomain>`) and verify every item below:

1. Initial SSR HTML already contains page-1 cards and sidebar filters before JS
   executes.
2. **0** `POST /caraer/records` requests fire on initial page load.
3. Every raster card `<img>` requests `/caraer/asset?...&w=<2x-card-width>` with
   `pageUuid`, `decoding="async"`, explicit dimensions / `aspect-ratio`, and no
   `fetchpriority="high"`, and receives a resized, cacheable WebP response when
   supported by `caraer-web`.
4. Selecting a filter runs one `POST /caraer/records`; clearing filters or
   returning to page 1 restores from client cache with **0** network requests.
5. Pagination loads page 2 cleanly and returning to page 1 hits the cache.
6. `caraer apps validate` passes without hand-editing `types.d.ts`.
