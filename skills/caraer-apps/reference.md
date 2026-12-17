# Caraer Apps — reference

Companion to [SKILL.md](SKILL.md). Read when implementing handlers or wiring
marketplace modules.

## Auth methods

| `authMethod` | Use when | Notes |
|--------------|----------|-------|
| `NONE` | The app's functions and UI are hosted by Caraer | Platform-managed runtime tokens only; no API key, OAuth client, secret, or callback |
| `API_KEY` | An external integration needs a long-lived installation key | `showInstallerCredentials` controls UI visibility |
| `OAUTH2` | An external client connects through Caraer OAuth | Register the client's real callback in `oauthRedirectUris` |

For hosted apps, scaffold with `caraer apps init --auth-method NONE` and keep:

```yaml
authMethod: NONE
```

All modes use the same scoped, company-isolated runtime authentication and
installation permission grants. An existing app's authentication mode is
immutable; select it when creating the app.

Set `showInstallerCredentials: true` to let installers copy their company's
API key or OAuth client secret. OAuth installers use the app's client ID and
their installation secret for the authorization-code exchange. The flag defaults
to hidden. `hideApiKeyField: false` is a deprecated fallback for API-key apps that
omit `showInstallerCredentials`.

Public apps require both `brandmark` (square SVG URL, top-level) and
`details.image` (marketplace logo SVG URL). Private apps may omit them.

External providers (`externalOAuthProviders`) are separate from `authMethod`.

- `connectionOwner: COMPANY` (default) — one shared connection per install;
  tokens also mirrored as `{provider}_access_token`.
- `connectionOwner: USER` — one connection per Caraer user under the company
  install; tokens arrive on `body.connections[]` (and connection-scoped secret
  keys). Prefer `POST .../installation/oauth/{provider}/start` to begin OAuth.

Settings may set `valueScope: USER` so values are saved per user
(`PUT .../installation/settings/user`) and delivered via `userSettings` /
overlay on `settingsSchema` when that user acts.

## Runtime token locations

`installationToken` is a short-lived opaque `inst_…` Bearer (about one hour),
scoped to the app installation and its currently granted scopes and record
filters. Caraer supplies and rotates it for `NONE`, `API_KEY`, and `OAUTH2`.
Read the fresh value from each invocation instead of storing or logging it.
It is separate from an installer API key, an OAuth client secret, and a
third-party provider's access token.

In this table, `body` means the **decoded outer HTTP JSON body** delivered to
the handler. Node uses `req.body` (parse it first if it is a string); hosted
Python uses `request.get_json(silent=True) or {}`. Local Python adapters may
use `request["body"]`, which can also need JSON decoding.

| Request kind | Token location | Other payload location |
|---|---|---|
| Record webhook | `body.installationToken` | Event: `body.event`; record: `body.record.record` |
| Lifecycle install/update/rotate/uninstall | `body.installationToken` | Lifecycle name: `body.event` |
| App-bar action | `body.installationToken` | Dialog answers: `body.appBarSettingsValues` |
| Setting options loader | `body.installationToken` | Option inputs in the same outer body |
| Setting action | `body.installationToken` | Action inputs: `body.payload` |
| Schedule | `body.installationToken` | Schedule data: `body.payload` |
| Queued installation job (including an enqueued inbound request) | `body.installationToken` | Job data: `body.payload`; job ID: `body.jobId` |
| Synchronous inbound handler | `body.installationToken` | Original caller JSON: `body.payload`; forwarded headers: `body.headers` |
| Iframe app-bar session validation | Response `data.installationToken` | POST `{ "token": caraer_iframe_token }` to `/api/v2/app-bars/iframe-session/validate`; `data.apiToken` remains an alias of the runtime token |

The credential is on the outer body even when the event or original caller
data is nested in `payload`. Caller-supplied JSON and incoming HTTP
Authorization headers are not the runtime credential. Inbound route
`authMode` protects the caller-to-Caraer request independently of the app's
`authMethod`.

Use the injected API base and app identity for installation APIs:

```js
const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body;
const response = await fetch(
  `${body.caraerApiBase}/v2/apps/${body.appUuid}/installation/state`,
  { headers: { Authorization: `Bearer ${body.installationToken}` } },
);
```

The token is injected on live installation-scoped requests. Local samples,
uninstalled previews, and direct requests to a function without platform
delivery may have no usable token. Uninstall delivery can include a token
captured before removal; it no longer authenticates once the installation
has been deleted.

## Handler envelope (SERVERLESS)

Lifecycle, schedule, and inbound calls use this envelope. A record webhook
does not: `req.body` is the event itself (`event.type`, `record.record`).
An app bar is flat, with `event: "app.bar.triggered"` and
`appBarSettingsValues`. Full examples are in the CLI
`docs/webhooks.md`.

Approximate lifecycle JSON body (also wrapped as `req.body` for Node):

```json
{
  "event": "Installed",
  "appUuid": "...",
  "companyUuid": "...",
  "installationToken": "...",
  "caraerApiBase": "https://api.caraer.com/api",
  "functionName": "catch",
  "settingsSchema": [
    { "name": "inbox_label", "type": "SINGLE_LINE", "value": "Main" }
  ],
  "secrets": {},
  "connections": [],
  "userSettings": {},
  "payload": {}
}
```

Typed helpers ship in the Caraer clients (do **not** use `caraer apps typegen`):

```ts
import type { LifecyclePayload, WebhookPayload } from "@caraer/client";
```

```python
from caraer_client import LifecyclePayload, WebhookPayload
```

Lifecycle `event` values: `Installed`, `Updated`, `Uninstalled`, `Rotated`.

Set `waitUntilComplete: true` on `src/app/lifecycle/install.js` (and `update.js`
if settings save must show hook-written mappings) so the install request waits
for the function and returns filled settings. Default is fire-and-forget.
`2026.2` still uses `lifecycle/install.json`.

Connect / Disconnect for external OAuth are **not** lifecycle webhooks — read
secrets from the payload / secrets API after the user connects.

## Installation APIs (Bearer installationToken)

Base: `{caraerApiBase}` (no trailing slash).

| Method | Path | Purpose |
|--------|------|---------|
| GET/PUT | `/v2/apps/{appUuid}/installation/state` | JSON blob state |
| GET/PUT | `/v2/apps/{appUuid}/installation/secrets` | Secret map |
| POST | `/v2/apps/{appUuid}/installation/jobs` | `{ "functionName", "payload" }` |

## Setting field types

`SINGLE_LINE`, `MULTI_LINE`, `SINGLE_SELECT`, `MULTI_SELECT`,
`RECORD_SINGLE_SELECT`, `RECORD_MULTI_SELECT`, `OBJECT_SINGLE_SELECT`,
`OBJECT_MULTI_SELECT`, `PROPERTY_SINGLE_SELECT`, `PROPERTY_MULTI_SELECT`,
`SWITCH`, `MAPPING`, `FILE`, `MULTI_FILE`, `IMAGE`, `COLOR`, `SECRET`.

`OBJECT_*` may set `filterTraits: ["user"]` so the picker only lists objects
that have every listed trait. `PROPERTY_*` may set `filterPropertyTypes`
(`["date"]`) and/or `filterPropertyFormats` (`["date"]`, `["datetime"]`).
CMS modules may use `allowedPropertyTypes` / `allowedPropertyFormats`
instead.

CMS modules also allow `FORM_SINGLE_SELECT` and `REPEATABLE`. They reject
`SECRET` and `ACTION`. See the `caraer-cms` skill.

Use `caraer apps add setting` for the interactive picker (includes object /
property selects). For `SINGLE_SELECT` / `MULTI_SELECT` choose static
`options[]` or dynamic `optionsSource`.

`FILE` lets the installer upload one file; the stored value is the file key.
`MULTI_FILE` lets them upload several; the stored value is a list of keys.
Resolve a key to a download URL from a function with
`GET {caraerApiBase}/v2/files/?key=<value>` (already-absolute URLs pass through).

### Settings sections (UI layout)

`settings.yaml` is a single-level list of fields (values, `visibleWhen`,
`optionsSource.dependsOn`, webhook payloads). Optional `section` /
`sectionSubtitle` on a field groups it into an installer card. Assemble/push
still emit backend `settingsSchema` (section keys stripped) and
`settingsSections`.

```yaml
- name: candidate_mapping
  type: MAPPING
  section: Candidate
  sectionSubtitle: Map CV fields and parsing behavior
- name: parse_on_cv_change
  type: SWITCH
  section: Candidate
- name: work_experience_mapping
  type: MAPPING
  section: Work experience
  sectionSubtitle: Map Affinda work history to your objects
```

On 2026.2, modular files under `src/app/settings-sections/` (sorted, files win
on title slug) still group JSON settings:

```json
{
  "title": "Candidate",
  "subtitle": "Map CV fields and control automatic reparsing",
  "settings": ["candidate_mapping", "parse_on_cv_change"]
}
```

Rules:

- Omit `section` to keep a field schema-only (no section card).
- Card order is first-seen `section` order. Caraer wraps them automatically
  (1–3 columns). Do not define rows, columns, or spans.
- Unassigned fields appear in a final **Other settings** card.
- `caraer apps validate` errors on unknown or duplicate field names; unassigned
  fields are a warning.
- Runtime payloads still send the flat `settingsSchema` only.

### Conditional visibility (`visibleWhen`)

A field is shown, required and submitted only while **all** of its conditions
hold. Use it for progressive settings instead of asking for everything up front.

```yaml
- name: custom_work_experience_mapping
  label: Custom mapping for work experience
  type: SWITCH
  defaultValue: false
- name: work_experience_mapping
  type: MAPPING
  visibleWhen:
    - field: custom_work_experience_mapping
      operator: EQUALS          # default when omitted
      value: true
```

Operators: `EQUALS`, `NOT_EQUALS`, `IN`, `NOT_IN` (list value), `IS_SET`,
`IS_NOT_SET` (no value). Comparison is loose, so a switch matches `true` and
`"true"`.

- `visibleWhen` controls **presentation and validation**; `optionsSource.dependsOn`
  controls **when option lists reload**. They are independent.
- A field whose controlling field is itself hidden is hidden too.
- Hidden fields are not required, their value is dropped from the saved
  configuration, and their options loader is not called.
- Conditions may reference fields declared later in the schema, but not the field
  itself.

Non-interactive scaffold:

```bash
caraer apps add setting work_experience_mapping --type MAPPING \
  --visible-when 'custom_work_experience_mapping:EQUALS:true'
```

### Dynamic options (`optionsSource`)

```yaml
- name: google_calendars
  type: MULTI_SELECT
  optionsSource:
    type: SERVERLESS
    serverlessFunctionName: list-calendars
    dependsOn: []          # sibling field names; UI refetches when they change
    searchable: true
```

Scaffold the loader:

```bash
caraer apps add options-function list-calendars
# or: caraer apps add function list-calendars --template options
```

Request action is `loadSettingOptions`. Response must be
`{ "options": [{ "name", "label", "helpText?", "preview?" }, ...] }`.

Sibling values are available as:
- `settingsValues` — flat `{ [fieldName]: value }` (preferred)
- `settingsSchema` — full draft fields with `value` / `defaultValue`
- `dependsOn` — echo of `optionsSource.dependsOn` when set

```js
const settings = body.settingsValues
  || Object.fromEntries(
      (body.settingsSchema || []).map((f) => [
        f.name,
        f.value ?? f.defaultValue ?? null,
      ])
    );
// const parent = settings.attendee_object; // listed in optionsSource.dependsOn
```

`OBJECT_*_SELECT` values may be a string name or an object with `name` /
`internalName` — normalize before API calls.

## Record webhook topics

On `2026.2.1` declare a serverless topic on `manifest.webhooks` on the exported `manifest` object. An
HTTP webhook is one YAML file under `src/app/webhooks/`. On `2026.2` use
one JSON file under `src/app/webhooks/` for either mode.

The object (and property) may be a literal name or a setting/trait
placeholder, the same tokens as `requiredScopes`:

```js
export const manifest = {
  webhooks: [{
    topic: "record.<setting:target_object>.created",
    label: "Record created",
    webhookFormat: "USER_FRIENDLY",
  }],
};
```

Caraer writes the concrete topic on that company's webhook when the app is
installed or settings are saved. The company Webhooks tab lists that copy
(title **Candidate created**, topic `record.candidate.created`), not the
token template. Pair it with `records.<setting:target_object>.all`.
An empty setting means no company copy. A path reads one key:
`record.<setting:due_date.objectName>.date_due.<setting:due_date.propertyName>`
becomes `record.candidate.date_due.interview_date` titled **Interview date due**.
A mapping object is `<setting:field_map.objectName>`. A row is
`<setting:field_map.email>`, the `fieldName` key. Caraer stores the
concrete topic on that company's webhook when settings are saved, and
schedules that copy. The template still needs `triggerOffsetSeconds`
(including `0`).

| Topic | Fires on |
|-------|----------|
| `record.<object>.created` / `.updated` / `.deleted` | any change to a record |
| `record.<object>.property_changed.<property>` | one property's value changing |
| `record.<object>.date_due.<property>` | a date property coming due |
| `record.<object>.formsubmission[.<form>]` | a form submission |
| `record.<object>.relation_created` / `_updated` / `_deleted`[`.<relation>`] | relation changes |

`<object>` is lower case. Object and property scoping lives entirely in the topic
string — there is no separate filter block.

Prefer a static placeholder topic on the function. Lifecycle POST is only
needed when the topic cannot be expressed as a setting or trait reference.

## Inbound routes

On `2026.2.1` the route is the file:

```js
// src/app/inbound/catch.js
export const manifest = { authMode: "SHARED_SECRET", enqueue: true };
```

`2026.2` still uses `src/app/inbound/<name>.json` that points at a function.

Public URL shape (after deploy):

`POST /api/v2/public/apps/{appUuid}/inbound/{name}?companyUuid={companyUuid}`

Header: `X-Caraer-Inbound-Secret: <sharedSecret>`.

Set `sharedSecret` before production traffic; `validate` warns if missing.

## Schedules

Spring-style 5–6 field cron (`sec min hour dom mon dow`, seconds optional).
Scaffold interactively or with flags:

```bash
caraer apps add schedule                         # wizard: presets + custom cron
caraer apps add schedule heartbeat \
  --cron "0 0 */12 * * *" \
  --description "12h ping"
```

Example every 12 hours on `2026.2.1`:

```js
// src/app/schedules/heartbeat.js
export const manifest = { schedule: "0 0 */12 * * *", enabled: true };
```

`2026.2` still uses `src/app/schedules/<name>.json` that points at a function.

## App bars

On `2026.2.1` declare `appBars` on a function in `src/app/appbars/` (no
`add app-bar` scaffold and no `app-bars.yaml`). Caraer sends
`app.bar.triggered` to that function.

- `RECORD_PREVIEW`, `RECORD_OVERVIEW`, `RECORD_TRAIT`, `RECORD_DETAIL`, `TOOL_BAR`, `TRAIT_BAR`

`2026.2` still uses one JSON file under `src/app/app-bars/` with
`webhook.serverlessFunction.name`.

### Action dialogs

In V2, the Record detail actions menu uses the existing `RECORD_PREVIEW` key. V1 shows those actions on preview cards. Use `RECORD_DETAIL` for panels.

`RECORD_PREVIEW`, `RECORD_OVERVIEW`, and `RECORD_TRAIT` are actions. Give the bar its own
`settingsSchema` and Caraer shows it as a dialog before triggering the function —
that is how an action collects input (including a `FILE` upload):

```js
export const manifest = {
  appBars: [
    {
      location: "RECORD_OVERVIEW",
      label: "Upload CV",
      actionLabel: "Parse CV",
      settingsSchema: [
        { name: "cv_file", label: "CV", type: "FILE", required: true },
      ],
    },
  ],
};
```

Field types match installation settings: `SINGLE_LINE`, `MULTI_LINE`,
`SWITCH`, `SINGLE_SELECT`, `MULTI_SELECT`, `RECORD_SINGLE_SELECT`,
`RECORD_MULTI_SELECT`, `OBJECT_SINGLE_SELECT`, `OBJECT_MULTI_SELECT`,
`PROPERTY_SINGLE_SELECT`, `PROPERTY_MULTI_SELECT`, `MAPPING`, `FILE`,
`MULTI_FILE`, `IMAGE`, `COLOR`, `SECRET`, `REPEATABLE`, and `ACTION`.
Use `options` or `optionsSource`, plus `visibleWhen`, `advanced`, `hidden`,
`required`, `helpText`, `defaultValue`, and `filterTraits`. `icon` is a
Font Awesome name (`bolt`). Iframe locations take `iframeUrl` and no dialog.

`examples/example` `src/app/appbars/ping.js` declares every location and
every dialog field on `ping_overview`.

In the handler the dialog values arrive as **`appBarSettingsValues`** (flat
`name → value`) and `appBarSettingsSchema`. `settingsSchema` always carries the
app's *installation* settings, for both record events and app bars:

```js
const dialog = body.appBarSettingsValues || {};
const ctx = buildCtx(body);   // ctx.settings = installation settings
```

## Node handler skeleton

```js
export const handler = async (req, res) => {
  try {
    const body =
      typeof req.body === "string"
        ? JSON.parse(req.body || "{}")
        : req.body || {};
    // ...
    return res.status(200).json({ ok: true });
  } catch (err) {
    return res.status(500).json({
      ok: false,
      error: String(err && err.message ? err.message : err),
    });
  }
};
```

## Python handler skeleton

```python
def handler(request):
    body = request.get("body", {}) if isinstance(request, dict) else (request.get_json(silent=True) or {})
    if isinstance(body, str):
        import json
        body = json.loads(body or "{}")
    return {"statusCode": 200, "body": {"ok": True}}
```

## Required scopes

`requiredScopes` may mix concrete scopes, macros (`records.candidate.all`,
`tools.forms.all`), and **typed placeholders**:

```yaml
requiredScopes:
  - tools.objects_schemas.write
  - records.<setting:candidate_mapping>.all
  - records.<setting:candidate_mapping>.properties_all
  - records.<setting:candidate_mapping>.relations_all
  - records.<trait:user>.all
  - records.<trait:user>.properties_all
```

| Form | Meaning |
|---|---|
| `<fieldName>` | Setting value (still supported) |
| `<setting:fieldName>` | Same setting value, preferred for new apps |
| `<setting:field.key>` | One key on that value (`objectName`, `propertyName`, `propertyNames`, `mappingValue.objectName`) |
| `records.<setting:field.objectName>.property.<setting:field.propertyName>.all` | Read and write for the property a property single-select stored. `propertyNames` grants each selected property. |
| `<trait:traitName>` | Every object with that trait (e.g. `user` → employee) |

Object-select fields use the selected object name. Mapping fields use
`mappingValue.objectName`. Empty settings or unmatched traits grant no extra
record scopes. Setting and trait scopes update when the installer saves.

The same tokens work in webhook `topic` strings
(`record.<setting:field>.created`). See
[Record webhook topics](#record-webhook-topics).

## Useful CLI

```bash
caraer apps current
caraer apps validate
caraer apps upgrade             # 2026.2 → 2026.2.1 files, no deploy
caraer apps push --dry-run
caraer apps push                # offers 2026.2 → 2026.2.1 (default yes)
caraer apps status
caraer apps delete              # private app, creator company only
caraer apps local logs --follow
caraer apps state get
caraer apps jobs status <job-uuid>
caraer apps connections list
caraer apps local test <name> --record <uuid>
caraer apps local dev --invoke-schedule <schedule-name>
caraer skill install --project
```

### Record webhook payload selection

Record webhooks may set `webhookFormat: "MINIMAL"` and
`fields: "firstname,email"` in HTTP YAML or a function webhook manifest.
`fields` uses internal property names and limits only the main record properties;
record identity and included relation records remain. Omit it or use an empty
string for all available properties. Use `fields: ""` to clear a saved selection.
MINIMAL excludes user/context metadata and recognised webpage properties.
Non-relation events omit event metadata. Relation events include `event.type`
(`relation_created`, `relation_updated`, or `relation_deleted`),
`event.relationName`, `event.fromRecord`, and `event.toRecord`. Each endpoint
contains only `uuid` and `objectName`; missing legacy endpoint or relation data
is omitted. Endpoints keep the original direction even when the watched
`record` is the target, including same-object and self-links. `fields` does not
remove endpoint identity; `relations` contains additionally requested records,
not the changed link. See [the payload example](/guides/app-jobs#choose-record-webhook-payload-fields).
Keep the default USER_FRIENDLY for existing handlers that expect its envelope.
Use `caraer webhooks formats` to check backend support before adopting MINIMAL.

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

### V2 tool, trait and record detail bars

Declare a bar in the function manifest under `src/app/appbars/`. The installed app must contain a dashboard module with the same local name. For example, this tool groups visible candidates by hiring stage.

```js
export const manifest = {
  appBars: [{
    name: "pipeline_tool",
    location: "TOOL_BAR",
    label: "Hiring pipeline",
    module: "hiring_pipeline",
    moduleObject: "demo_candidate",
    moduleProperty: "demo_candidate_stage"
  }]
};
```

Set suite visibility for `TOOL_BAR`. For `TRAIT_BAR` and `RECORD_DETAIL`, select the matching object at installation. V2 requests data from `/app-bars/{id}/module-data` for an approved release. The host rechecks the current viewer and installation before returning a projection.

- **View**. `useView()` exposes the active view ID, object, filters, search, sort, permitted column names and pagination. `useDashboard()` returns counts for the full filtered result, independent of the page. Changes update the mounted module. To read the current page, declare `"viewRecords": true` in the dashboard module's `module.json` and call `useViewRecords()`. Each visible row has an object name, UUID and only the bound property. The list is empty unless enabled.
- **Record detail**. `useRecord()` returns the current record's object, UUID and `fields`. For dashboard blocks and record detail app bars the only field is the bound single-select property. A record preview gets its own approved field bindings. A denied detail request fails without disclosing a record. The dashboard counts still describe the distribution across the object.
- **Tools**. With no current view or record the respective hook returns `null`. Always handle this when reusing a module.

The native component registry exposes `<ViewSummary />` and `<RecordSummary />` alongside `<Metric />`. Custom React logic can read the same data in a sandboxed module.

```tsx
import { useView, useRecord, useDashboard } from "@caraer/module-sdk";

export default function CandidateContext() {
  const view = useView();
  const record = useRecord();
  const { aggregate } = useDashboard();
  return <p>{record ? String(record.fields.demo_candidate_stage ?? "Unassigned")
    : (view?.search || "All candidates")} · {aggregate} candidates</p>;
}
```

For an existing hosted embed, keep `iframeUrl` and omit all three module fields. Hosted iframes keep their existing session token and session refresh flow. No SDK migration is required. Record overview and record trait bars use actions. V2 omits the legacy record preview action.

For a preview’s `PROPERTY_MULTI_SELECT` field, set `relatedDisplay: "pill"` to let native record content show the related Pill and a remaining count. Omit this setting to let the person configuring the preview choose a display property.
