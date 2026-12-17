---
name: caraer-previews
description: Creates and updates Caraer object preview layout schemas through the Caraer MCP. Use for detail, flow, pill, page, or custom record previews, preview grids, profile images, initials, and related-object cards.
---

# Caraer Previews

Caraer previews are record layout schemas attached to objects. They are not
webpage staging or production environments.

Use the `user-caraer` MCP server and fetch the current tool schemas first.

## Workflow

1. Call `preview_grid_examples`.
2. Resolve the parent with `object_get`.
3. Resolve its fields with `property_list`.
4. Resolve related-object cells with `relation_list_for_object`.
5. Call `preview_list` or `preview_get` to inspect the current layout.
6. Before writing, call `access_scopes_get`.
7. Call `preview_create_or_update`.
8. Verify with `preview_get` using the parent object and preview name.

## Identity and upsert rules

- A preview is upserted by `(object, name)`, not by UUID.
- The tool's `name` argument must equal `preview.name`.
- An empty grid from `preview_get` can mean the preview has not been saved; it
  is not necessarily an error.

## Grid rules

- Grid shape is rows, then cells.
- A cell may contain a property, text, divider, button, or related object.
- Every direct property reference must belong to the parent object.
- A related-object cell must use a real schema relation involving the parent.
- `profileImage` must reference a compatible file/image property.
- Initial properties must be compatible string properties.
- Use internal property, object, relation, and option names.

## Styling

- Preserve existing styling when making a content-only change.
- Use `customCss` only when requested and keep it scoped to the preview.
- Do not transfer webpage PageContent structure into preview grids.

## Guardrails

- Read before write and preserve fields not requested for change.
- Do not guess that common fields such as `title`, `avatar`, or `name` exist.
- Do not use a property from a related object as a direct parent property.
- Verify the saved preview by name and report validation errors precisely.

See [reference.md](reference.md) for preview types and cell choices.

## App modules and preview delivery

The app SDK supports a static JSX layout from `@caraer/module-sdk`. Use `RecordLink` for the source and `RelatedRecords` for related rows. Set mode to sidebar or detail. A custom React import isolates the entire module in an iframe. In custom React use `useCaraer().navigation.openRecord` with an authorized object and recordUuid. Run `caraer modules dev` against synthetic data and test narrow layouts, no access, fewer than five rows and a total across more than five authorized matches. Keep installation and viewer grants separate.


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
