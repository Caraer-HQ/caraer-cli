---
name: caraer-cms
description: >-
  Builds and edits Caraer CMS v2 modules and page field values. Use when the
  company is on cmsVersion 2, or when creating Astro modules
  (src/app/modules/section/<name>/<name>.astro), local CMS preview, or caraer-core
  page modules. Do not use for CMS v1 PageContent trees.
---

# Caraer CMS v2

Install like `caraer-apps`:

```bash
caraer skill install              # ~/.cursor/skills/caraer-apps and caraer-cms
caraer skill install --project    # ./.cursor/skills/...
```

Source of truth: [`skills/caraer-cms`](https://github.com/Caraer-HQ/caraer-cli)
in the caraer-cli repo. The module contract lives in the **vendored**
`@caraer/cms-runtime` package (`caraer-web/packages/cms-runtime`), not the
standalone `caraer-cms-runtime` repo until that repo catches up.

## Guard: v1 vs v2

1. Read the company's `cmsVersion` (company record / MCP / staff tools).
2. **`cmsVersion` is 1 or missing** → stop. Use the `caraer-webpages` skill and
   `webpage_*` MCP tools. Do **not** invent `cms_v2_*` / `cms.v2_*` MCP tools;
   they do not exist.
3. **`cmsVersion` is 2** → this skill. Edit **page field values**, never the
   shared module source of an installed marketplace app unless the user asked
   to change that app.

v1 companies stay on WerkenBij. Never point a v2 preview at a live
`{subdomain}.caraer.com` host while `cmsVersion` is 1.

## Module path (new or existing app)

```bash
caraer apps add module hero --target cms
# edit src/app/modules/section/<name>/<name>.astro (2026.2.1) or index.astro (2026.2)
caraer apps validate
caraer apps local          # sidebar + iframe preview
caraer apps push --deploy  # only when the user asks
```

The manifest must be a **literal**. The CLI reads it without running the file.
Use `satisfies ModuleManifest` from `@caraer/cms-runtime`.

```astro
---
import type { ModuleManifest, ModuleProps } from '@caraer/cms-runtime';
import type { HeroFields } from './types.d.ts';

export const manifest = {
  name: 'hero',
  label: 'Hero',
  kind: 'section',
  category: 'hero',
  fields: [
    { name: 'heading', label: 'Heading', type: 'SINGLE_LINE', required: true },
    { name: 'image', label: 'Image', type: 'IMAGE' },
    { group: 'Style', fields: [
      { name: 'tint', label: 'Tint', type: 'COLOR' },
    ]},
  ],
} satisfies ModuleManifest;

type Props = ModuleProps<HeroFields>;
const { fields } = Astro.props;
---

<section>
  <h1 data-caraer-field="heading">{fields.heading}</h1>
</section>
```

`types.d.ts` is generated. Do not edit it by hand.

On a CMS v2 company the Caraer app page has a read-only **Modules** tab that
lists every module this app publishes (private and public, including retired).

## Field rules

Allowed: `SINGLE_LINE`, `MULTI_LINE`, `SINGLE_SELECT`, `MULTI_SELECT`,
`RECORD_*`, `FORM_SINGLE_SELECT`, `OBJECT_*`, `PROPERTY_*`, `SWITCH`,
`MAPPING`, `FILE`, `MULTI_FILE`, `IMAGE`, `COLOR`, `REPEATABLE`.

Rejected: `SECRET`, `ACTION`, serverless `optionsSource`. Nested `REPEATABLE`
fields are supported; declare `itemFields` for each list.

| Flag / type | Meaning |
| --- | --- |
| `{ group: "Style", fields: [...] }` | Expandable sidebar group. Do not set `group` on a field |
| `advanced: true` | Collapsed under **Advanced settings** when the field is not inside a group |
| `FORM_SINGLE_SELECT` | Picks one Form record |
| `REPEATABLE` | List of objects. Set `itemFields`, optional `min` / `max` / `itemLabel` |
| `IMAGE` | Image-only upload + thumbnail. Keep `FILE` for generic files |
| `COLOR` | Hex, `rgba(...)`, or `var(--caraer-color-*)` |
| `data-caraer-field` | Click-in-preview opens this sidebar field |
| `data-caraer-item` | REPEATABLE row index for that click |

AI edits **page instance field values**. Do not rewrite shared `caraer-core`
module source unless the user is changing the marketplace app itself.

## Tokens and preview

Use `--caraer-*` tokens, not hard-coded brand colours. Local preview:
`caraer apps local`. Validate before push.

See [reference.md](reference.md) for kinds, categories, and isolation, and
[preview.md](preview.md) when building or optimizing record listing / preview
modules (card grids, sidebar filters, search, pagination, or card images).

## App modules and preview delivery

Keep website entries in Astro. Import `@caraer/module-sdk` in the preview entry. Publishing picks the renderer from its imports and code. Both modes use the same entry and optional `module.json` settings. The Astro entry supplies catalog fields and fallback text. Preserve all existing entries. Run `caraer modules validate` to see the predicted render mode. For dependencies verify the locked browser build inputs. Check the new receipt and verify existing previews after publishing.


### Shared React sources

New apps use `src/app/modules/<kind>/<name>/`. Every init creates `section/`,
`page/`, `form/`, `header/`, `footer/`, `cookie_banner/`, `preview/` and `dashboard/`
directly under `modules/`, alongside `_shared/`. Keep existing flat and `cms/` or
`app/` layouts in place. The manifest determines the kind. Names stay unique
across the whole app. Publishing keeps the same flat module paths.
Use `--target app --kind preview` for record previews or `--target app --kind dashboard`
for aggregate widgets. A website listing that shows records is a `section`.
The CMS page picker offers sections and pages only.

Both targets can import `#shared/Label.tsx` from
`src/app/modules/_shared/Label.tsx`. Accept data via props. A custom React
import isolates the whole app preview. Verify the website and app separately.
