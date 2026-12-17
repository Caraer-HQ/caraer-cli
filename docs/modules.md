# CMS modules

A module is an Astro component the website builder can place on a page. It
does not run in the app container. `caraer apps push` publishes it to the
Caraer npm registry, and each installing company's site build compiles it in.

Modules are for companies on CMS v2. A company still on CMS v1 keeps the older
page editor. On a CMS v2 company the app page in Caraer also has a **Modules**
tab (private and public apps). It lists every module the app publishes,
including retired ones: label, kind, category, and `ref · version`. The
company library picker still hides retired modules.

## Publish to installed companies

When you publish a public app with CMS modules, `caraer apps push` asks whether
every company that already has the app installed should review the release.
Customer companies review releases by default. Choosing all companies also
requires the publisher company to review the release if it has the app
installed. Each company keeps its accepted module version until an editor
previews and promotes the update from **Settings → Website Settings → Review updates**.

For a non-interactive release, pass the option explicitly.

```bash
caraer apps push --yes --version 1.2.3 --publish-to-all
```

This option applies to production releases of public CMS module apps. It
requires a Caraer backend that supports publishing to all installations.

## Add one

```bash
caraer apps add module hero --kind section
caraer apps add module site-header --kind header
```

Website modules use `section`, `page`, `form`, `header`, `footer` or `cookie_banner`.
For the two app kinds, see [previews and dashboards](../README.md#app-modules-and-preview-delivery).

## One file

New projects use `src/app/modules/<kind>/<name>/<name>.astro`. Existing flat
and `cms/` or `app/` layouts still work. Published
packages also export `index.astro` as an alias. `2026.2` apps still use
`index.astro`. The field list is a
literal `export const manifest` in that file. The CLI reads the object without
running your code, so it cannot be built by a function.

```astro
---
import type { ModuleManifest, ModuleProps } from "@caraer/cms-runtime";
import type { HeroFields } from "./types.d.ts";

export const manifest = {
  name: "hero",
  label: "Hero",
  kind: "section",
  category: "hero",
  fields: [
    { name: "heading", label: "Heading", type: "SINGLE_LINE", required: true },
    { name: "image", label: "Image", type: "IMAGE" },
    { group: "Style", fields: [
      { name: "tint", label: "Tint", type: "COLOR" },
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

`caraer apps validate` writes `types.d.ts`. Do not edit that file.

`label`, `helpText`, and `description` are what the AI rewrite feature reads,
so write them for a person.

## Fields

Modules reuse app setting field types, except `SECRET` and `ACTION`. A
serverless `optionsSource` is not available either: the builder renders inputs
without calling your app. Use static `options`.

`PROPERTY_SINGLE_SELECT` gives the module the **value** of the chosen property
on the page's record. Use `rawFields` when a listing needs the property
**name**. Limit the picker with `filterPropertyTypes` / `filterPropertyFormats`
(or the CMS aliases `allowedPropertyTypes` / `allowedPropertyFormats`).
`OBJECT_*` fields may set `filterTraits` so only objects with those traits
appear.

Style with `--caraer-*` design tokens. Hard-coded colours and spacing stay
wrong on every site except the one you wrote against.

A `{ group: "Style", fields: [...] }` object in `fields` is a sidebar
expandable in `caraer apps local` and the CMS builder. Do not set `group`
on a field, and do not use a top-level `components` list. Ungrouped fields
stay at the top. `advanced: true` (outside a group) still collapses under
**Advanced settings**.

The same group objects work inside a `REPEATABLE` field's `itemFields`:

```ts
itemFields: [
  { name: "heading", label: "Heading", type: "SINGLE_LINE" },
  { group: "Heading settings", fields: [headingSizeField, headingColorField] },
  { group: "Text settings", fields: [textSizeField, textColorField] },
]
```

Each item gets its own expandable groups. Groups organize the editor only:
the item still stores `heading`, `heading_size`, and other field values in
one flat object. Field names must be unique across every group in that item.
Visibility rules can reference fields in another item group or the parent module.

For anything that needs the platform (rich text, images, links, menus, forms,
record lists), import the component from `@caraer/cms-runtime`. A module does
not build its own API client.

## Preview

`REPEATABLE` fields can contain nested `REPEATABLE` fields in `itemFields`,
for example navigation links with child links. Each list has its own
`min`, `max`, `itemLabel`, and add/remove controls; child values are stored
as arrays of objects inside their parent row. Declare `defaultValue: []`
for an initially empty child list.

```bash
caraer apps local dev
```

The preview top bar switches between sample data and any company you can
reach, so you can check the module against real branding before you push.

Modules with settings must declare at least one `data-caraer-field="<name>"`
in the entry Astro template to pass `caraer apps validate`. Use the field's
manifest name. When marking a REPEATABLE row, also use
`data-caraer-item="<index>"` with its zero-based index. In `caraer apps local`
and the CMS builder, clicking the marked element focuses the matching sidebar
field. The live site ignores the attributes.

The local preview sidebar uses searchable pickers for `OBJECT_SINGLE_SELECT`,
`PROPERTY_SINGLE_SELECT` and `PROPERTY_MULTI_SELECT`. The object picker lists all
accessible objects in the selected company, including objects without pages.
Search by label or machine
name, use the arrow keys and Enter to choose, and clear a selection with ×.
Multi-property fields keep the selected order and show removable chips.
Choices respect `allowedPropertyTypes` / `allowedPropertyFormats` (and their
`filterProperty*` aliases). With a company selected, choices come from that
company's schema for the module's first `OBJECT_SINGLE_SELECT` field; sample
mode offers sample properties. Restart the local dev server after updating
the CLI to regenerate the preview.

## Edit a module from a shared project

Commit or stash local edits before pulling. Pull restores the deployed project
archive, then replaces the module directory with the current catalog package,
including shared files. The checkout records the revision for this app.

```bash
caraer apps pull
# Edit the module, then inspect the plan.
caraer apps push --dry-run
caraer apps push
```

If another editor publishes first, save your changes, pull again, and reapply
your edit. A stale push fails before deployment when the conflict is already
visible. The server checks again at publication. Confirm deliberate removals
with `--retire-module NAME` for each removed module. The package version can
advance independently of the project build. A registry receipt alone does
not establish which package a company accepted or its website compiled.

## Check a release

From the app checkout with the intended company selected, run:

```bash
caraer apps release builds list
caraer apps release version
caraer apps release deploys
```

The live marker identifies the active developer-project build. Match its
deploy UUID to the target and status. Selected installation details show the
company, installation presence, accepted CMS package pin and activated build
version. The effective listing version uses the CMS pin when present and
otherwise inherits the activated build. Older servers report unknown.

## Record content in V2 previews

Keep the manifest type `PROPERTY_MULTI_SELECT`. The preview editor lets you mix
property names, literal text and related records in display order. For example,
bind the subtitle to this saved value (use your own schema names).

```json
["role", {"text":"at"}, {"object":"company","relation":"employer","property":"name"}]
```

The existing module field still receives plain values such as
`["Designer","at","Loyall +3"]`. Property-only arrays need no migration.
A native SDK `<Field name="subtitle_properties" display="content" />` shows the
first related label and the number of additional visible matches as badges.
The viewer and installation both need access to the source, relation, target
and selected properties. A missing match contributes no badge. Use up to
eight distinct related lookups per preview and 500 characters per text part.
