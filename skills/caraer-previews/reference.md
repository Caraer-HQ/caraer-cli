# Previews Reference

## Tool map

- `preview_grid_examples`: current cell and layout examples.
- `preview_list`: previews for one object.
- `preview_list_all`: previews across objects.
- `preview_get`: one layout by object and name.
- `preview_create_or_update`: upsert by object and name.

## Preview types

- `detail`: richer record detail layout.
- `flow`: compact workflow or board card.
- `pill`: small inline representation.
- `page`: preview used around page-oriented records.
- `custom`: other object-specific layout.

Use the type that matches the consumer. Do not assume a preview type controls a
webpage environment.

## Cell selection

- `property`: a value from the preview's parent object.
- `text`: static copy.
- `divider`: visual separation.
- button fields: label and URL.
- `relatedObject`: records reached through a named schema relation.

## Validation sequence

1. Build a set of parent property names and UUIDs from `property_list`.
2. Validate every direct property, profile image, and initial reference.
3. Build a set of schema relation names from `relation_list_for_object`.
4. Validate every related-object cell.
5. Check the tool argument name equals the payload name.
6. Upsert and re-read by `(object, name)`.

## Preview versus webpage

Preview tools manage object-level display layouts. Webpage tools manage a
PageContent tree in environments such as staging and production. Route webpage
authoring requests to the `caraer-webpages` skill.

## Source

- `/Users/semtadema/dev/Loyall/Caraer-Java-Backend/docs/mcp.md`
- `/Users/semtadema/dev/Loyall/caraer/PREVIEWS.md`
