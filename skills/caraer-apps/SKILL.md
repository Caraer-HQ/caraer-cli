---
name: caraer-apps
description: >-
  Scaffolds, edits, validates, and deploys Caraer Apps V2 projects with the
  caraer CLI (app.caraer.yaml, serverless functions, inbound routes, schedules,
  lifecycle hooks, settings). Use when creating or changing a Caraer
  public app, private app, marketplace app, serverless function, webhook,
  inbound route, or when the user mentions caraer apps, app.caraer.yaml, or
  caraer-cli.
---

# Caraer Apps (CLI)

Build Caraer apps with the **caraer** CLI and the V2 layout (`platformVersion:
2026.2.1` by default; `2026.2` is the older folder layout). Prefer CLI
scaffolds over inventing folders by hand.

## Install this skill

From a machine with `caraer-cli` installed:

```bash
caraer skill install              # ~/.cursor/skills/caraer-apps
caraer skill install --project    # ./.cursor/skills/caraer-apps (this repo)
```

Or copy `skills/caraer-apps/` from the [caraer-cli](https://github.com/Caraer-HQ/caraer-cli)
repo into `~/.cursor/skills/caraer-apps/`.

## Preconditions

1. CLI available: `caraer --version` (Python 3.10+).
2. Auth + company: `caraer auth login` then `caraer company select <uuid>`.
3. Work inside an app folder (has `caraer.json`) or pass `--file`.
4. Company-private apps: `caraer apps init --private` writes `privateApp: true`
   to `caraer.json`. Push/pull then use `/api/v2/apps/private*`. Skip
   marketplace listing fields (`brandmark`, `details`). Do not run
   `caraer publish` for private apps.

## Golden path

```bash
caraer apps init --name my_app --label "My App" --auth-method NONE
caraer apps init --private --name internal_tool --label "Internal Tool" --auth-method NONE
cd my_app
# edit src/app/app.caraer.yaml + functions
caraer apps validate
caraer apps push --dry-run
caraer apps push
caraer apps status
caraer apps local logs --follow
```

Local loop without deploy:

```bash
caraer apps local dev
caraer apps local test <name> --record <record-uuid> --sample-only
```

## Project layout (2026.2.1)

```text
caraer.json
package.json                # npm/pnpm `dev` = caraer apps local dev (functions + CMS)
tsconfig.json               # resolves module npm imports from package.json
src/app/
  app.caraer.yaml           # identity, scopes, auth, details
  settings.yaml             # installer setting fields (optional section grouping)
  functions/<name>.js       # name is the filename; serverless webhooks in export const manifest
  appbars/<name>.js         # appBars on this file; handler for app.bar.triggered
  lifecycle/<hook>.js       # install|uninstall|rotate|update
  schedules/<name>.js
  inbound/<name>.js
  webhooks/<name>.yaml      # HTTP webhooks (no function)
  shared/                   # import { helper } from "../shared/index.js"
  modules/section/<name>/<name>.astro
```

`2026.2` apps keep folders and JSON. `caraer apps push` warns and offers to
rewrite them to `2026.2.1` (default yes). `caraer apps upgrade` does the
same rewrite without deploying. Pass `--no-upgrade` to keep 2026.2.

Payload types: import from `@caraer/client` (Node) or `caraer-client` (Python),
e.g. `LifecyclePayload`, `WebhookPayload`, `SchedulePayload`.

For V2 tool and trait bars, use an existing `iframeUrl` or bind an app-local dashboard via `module`, `moduleObject` and `moduleProperty`. See the V2 tool and trait bar examples in [reference.md](reference.md) for placement, release and permission requirements.

On `2026.2.1` the filename is the function name. Serverless webhooks, app bars,
schedules, inbound, and lifecycle are `export const manifest` / `manifest = {...}`
literals. Record webhooks that run a function live on that function. HTTP
webhooks are one YAML file each under `src/app/webhooks/`. App bars live in
`src/app/appbars/`. `2026.2` still uses folders and JSON.

Add this line at the top of `app.caraer.yaml` so the editor loads the public
schema (also emitted by `caraer apps init`):

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/Caraer-HQ/caraer-app-schemas/main/schemas/app.caraer.schema.json
```

Browse the schemas at [Caraer-HQ/caraer-app-schemas](https://github.com/Caraer-HQ/caraer-app-schemas).
`caraer apps validate` still uses the copies bundled with the CLI.

Reference example: `examples/example` in the caraer-cli repo (`2026.2.1`).

## Agent workflow

Copy and track:

```text
App progress:
- [ ] Clarify job (inbound / schedule / record bar / OAuth / records)
- [ ] `caraer apps init` or open existing app
- [ ] Edit manifest settings (user-facing only)
- [ ] Add/edit functions (shared helpers in `src/app/shared/`)
- [ ] Wire inbound / schedule / webhook / lifecycle
- [ ] `caraer apps validate` → fix until 0 errors
- [ ] `caraer apps push --dry-run` then `caraer apps push` when user asks
```

### Clarify before coding

Ask only what blocks design:

- Trigger: inbound HTTP, schedule, record event, or install lifecycle?
- Runtime: `nodejs22` (default) or `python312`?
- Hosted functions/UI, installation state/secrets/jobs? → `NONE` (see below).
- External client needs to connect through Caraer OAuth? → `OAUTH2` + the
  client's real callback URLs.
- External integration needs a long-lived installation key? → `API_KEY`.
- External provider (Google, etc.)? → `externalOAuthProviders` + `${ENV}` secrets.

### Choose storage and UI with the developer

For data users view or edit in Caraer, start the design with a record, a standard
preview or editor, and an app bar entry when needed. For example, Meeting Preps
can keep its agenda and editable notes on one record per calendar occurrence.

When proposing installation state, SQL, a duplicate snapshot, or custom UI, show
the developer which requirement calls for it, such as a sync cursor, a transaction
across app-owned rows, or coordination between concurrent writers. Identify the
source of truth and describe how any copies stay consistent. Let the developer
choose which design to implement when they have left the decision open.

### App authentication and installationToken

For an app fully hosted on Caraer, set `authMethod: NONE` in
`src/app/app.caraer.yaml`, or scaffold with `--auth-method NONE`. Caraer creates
no long-lived API key or OAuth client credentials, and no `oauthRedirectUris`
are needed. Installation still requires the user's permission grants and
enforces the installation's company, scopes, and record filters. Choose the
mode at creation; an existing app's `authMethod` is immutable.

Every installation-scoped invocation, under `NONE`, `API_KEY`, or `OAUTH2`,
receives a short-lived `inst_…` Bearer at the **top level of the decoded
request body**: `req.body.installationToken` in Node, or
`(request.get_json(silent=True) or {}).get("installationToken")` in hosted
Python. Local Python adapters may pass the body in `request["body"]`.
The token is valid for about one hour; use the fresh value supplied on each
invocation with `Authorization: Bearer <installationToken>` and the supplied
`body.caraerApiBase`. Keep it out of logs, settings, source, and durable state.

Read [Runtime token locations](reference.md#runtime-token-locations) for each
request kind, including jobs, inbound handlers, setting functions, and iframe
sessions. `externalOAuthProviders` works with all three modes and connects
third-party accounts independently. `showInstallerCredentials: true` shows the
company’s API key or OAuth client credentials for supported apps.

### Settings UX rules

Installation settings are for **admins installing the app**, not developers.

- Use clear labels + `helpText`. Prefer `SWITCH`, `OBJECT_SINGLE_SELECT`,
  `SINGLE_SELECT` over free-text when possible.
- Limit `OBJECT_*` pickers with `filterTraits` and `PROPERTY_*` pickers with
  `filterPropertyTypes` / `filterPropertyFormats` (CMS aliases
  `allowedPropertyTypes` / `allowedPropertyFormats`).
- Do **not** add `caraer_api_base` or other platform URLs — runtime injects
  `body.caraerApiBase`.
- Do **not** ask for object/property names as raw strings when a select type exists.
- Keep required settings to the minimum that makes the app work.
- When the app writes mapped records, declare
  `records.<setting:mapping_field>.all` (and `.properties_all` /
  `.relations_all`) instead of hard-coding object names. A property
  single-select targets that property with
  `records.<setting:due_date.objectName>.property.<setting:due_date.propertyName>.all`.
  `propertyNames` grants each selected property. Bare `<field>`
  still works. Empty mappings grant no extra scopes. Use
  `records.<trait:user>.all` when every object with that trait must be
  reachable. The same placeholders work on webhook topics
  (`record.<setting:target_object>.created`). `date_due` uses the same
  placeholder; the company copy is what gets scheduled. Read a key with a
  path: `record.<setting:due_date.objectName>.date_due.<setting:due_date.propertyName>`.
  Mapping fields use `<setting:field_map.objectName>` for the object and
  `<setting:field_map.email>` for the row whose `fieldName` is `email`.
  Scopes stay `records.<setting:field_map.objectName>.all`. A `date_due`
  template still needs `triggerOffsetSeconds` (including `0`). Give each
  webhook a `label`; the CLI fills one from the topic when you omit it.
  After install the company Webhooks tab shows the company copy (concrete
  topic + resolved title such as **Candidate created**), not the token
  template.
- Group related fields into installer cards with `section` / `sectionSubtitle`
  on each field in `settings.yaml`. On 2026.2 use `settings-sections/*.json`.
  Do not invent a grid; Caraer lays cards out left-to-right, top-to-bottom,
  max 3 across.
- Hide advanced settings behind a `SWITCH` + `visibleWhen` instead of showing
  everything at once:

```yaml
- name: custom_mapping
  type: SWITCH
  defaultValue: false
- name: field_mapping
  type: MAPPING
  visibleWhen:
    - field: custom_mapping
      value: true
```

  Hidden fields are not required and their values are dropped. Use `FILE` when an
  action dialog needs one upload, or `MULTI_FILE` for several.

### Functions

- Node: `export const handler = async (req, res) => { ... }`.
- Python: `def handler(request): ...` returning `{statusCode, body}`.
- Shared helpers live in `src/app/shared/` and are imported with the same
  relative path locally and deployed: `import { helper } from "../shared/index.js"` from
  `functions/<name>.js`, `appbars/`, `lifecycle/`, `schedules/`, or
  `inbound/` (2026.2.1). `2026.2` folders still use
  `import { helper } from "../../shared/index.js"`.
- Read settings via flattened `body.settingsSchema` (`name` → `value`).
- Use `body.installationToken` (short-lived `inst_…` Bearer) + `body.appUuid`
  for `/v2/apps/{appUuid}/installation/state|secrets|jobs`.
- Prefer `body.caraerApiBase` when calling Caraer APIs.
- The pushed build archive is the source of truth for V2 runtimes: the
  platform keeps function metadata only, not code. Editing function code in
  the Caraer UI is rejected for build-deployed apps — always change code
  locally and `caraer apps push`.

### Webhook deactivation and recovery

For company record-event and date-due webhooks, three combined HTTP 400/404
responses (including retries) automatically deactivate that company's subscription;
410 deactivates immediately. A 2xx resets the counter; unrelated errors leave it
unchanged. HTTP and serverless deliveries follow these rules. Lifecycle and
app-bar hooks are excluded; 410 no longer deletes a webhook definition.

Use CLI 0.1.12+ to inspect before proposing recovery:

```bash
caraer webhooks list --app <app-uuid>
caraer webhooks show <webhook-uuid> --app <app-uuid>
```

Confirm the selected company and existing app-resource edit permissions. Fix and
test the destination first. Only when the user explicitly asks to resume deliveries:

```bash
caraer webhooks reactivate <webhook-uuid> --app <app-uuid>
caraer webhooks show <webhook-uuid> --app <app-uuid>
```

Expect `deactivated: false` and `failureCount: 0`; last incident metadata remains.
Verify a new sandbox event reaches the destination. Old queued events are not
replayed. Tests do not change activation state or the failure counter. Edits,
pushes, installation rematerialization, and manifest `enabled` values cannot
reactivate a subscription. See [webhook recovery](/guides/app-jobs#resume-an-automatically-deactivated-webhook)
for status fields, payload retention, and the Python client response migration.

### Scaffolding commands

| Need | Command |
|------|---------|
| New function | `caraer apps add function` |
| Options loader | `caraer apps add options-function` (or `function --template options`) |
| Inbound route | `caraer apps add inbound` |
| Schedule | `caraer apps add schedule` (wizard prompts for cron presets / custom) |
| Webhook | `caraer apps add webhook --topic … --function <name>` (function manifest) or `--mode HTTP --url …` (`webhooks/<name>.yaml`) |
| Setting | `caraer apps add setting` (`settings.yaml` on 2026.2.1; `--modular` → `settings/` on 2026.2) |
| CMS module | `caraer apps add module` (`<name>.astro` + `export const manifest`; mark preview nodes with `data-caraer-field`; use `{ group: "Style", fields: [...] }` for sidebar expandables) |
| Lifecycle | `caraer apps add lifecycle-hook` (`src/app/lifecycle/<hook>.js`) |
| Delete private app | `caraer apps delete` (creator company only; uninstall is separate) |

### Validate loop

After every structural edit:

```bash
caraer apps validate --file .
```

Fix errors before push. Warnings (e.g. missing inbound `sharedSecret`) are OK
to leave for the installer when documented in README.

### Deploy safety

- On a CMS v2 company the app page has a read-only **Modules** tab (private
  and public). It lists every module the app publishes.
- Never push/deploy/install unless the user asks.
- Use `caraer apps push --dry-run` first for non-trivial changes.
- Do not commit secrets (`.env`, OAuth client secrets, inbound shared secrets).
- Expand `${ENV_VAR}` OAuth client fields from the **process environment** on push.
- Root `.env` is packed on push and applied to the Cloud Run runtime as
  environment variables (`AFFINDA_API_KEY`, …). It is not stored on the
  persisted build manifest.

## Anti-patterns

- Inventing V1 per-function GCP layouts when V2 is default.
- Hand-writing remote UUIDs into YAML (let push fill them).
- Copying helper files into every function folder (use `src/app/shared/`).
- Putting developer-only knobs in `settingsSchema`.
- Skipping `validate` before `push`.

## Dig deeper

- Payload shapes, lifecycle events, settings flattening: [reference.md](reference.md)
- CLI docs in the caraer-cli repo: `docs/webhooks.md`, `docs/app_lifecycle.md`, `docs/platform_versioning.md`
- Reference example: `examples/example`
- Schemas: `schemas/*.caraer.schema.json`

## App modules and preview delivery

Use `caraer apps init --template app-module` for a new SDK project. For an existing app, add a preview with `caraer apps add module my_preview --target app`. Check the installation scopes, including the selected objects, relation and sort fields. Keep secrets on the server. Use the caraer-previews guidance for rendering and navigation. Validate the full app before publishing a new release.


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
