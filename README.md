# Caraer CLI

Developer CLI for building Caraer apps: serverless functions, webhooks, schedules,
inbound routes, lifecycle hooks, and CMS modules.

The CLI is a thin client of the Caraer API. You do not need GCP credentials on
your machine.

Docs: [developer.caraer.com](https://developer.caraer.com)

## Requirements

- **Python 3.10+** (the CLI itself)
- **Node.js 22** and npm (default `nodejs22` runtime and the starter CMS module)
- A Caraer account that can create apps in a company

## Install

```bash
pipx install caraer-cli
# or: uv tool install caraer-cli
# or: pip install caraer-cli
```

Confirm:

```bash
caraer --version
caraer profile current    # prod, https://api.caraer.com
```

A new install uses the `prod` profile. `caraer profile use local`, `dev`, or
`staging` switches API host.

### Install from source

```bash
git clone https://github.com/Caraer-HQ/caraer-cli.git
cd caraer-cli
python3 -m venv .venv
source .venv/bin/activate
./scripts/install.sh
caraer --version
```

If install fails with `requires a different Python`, create the venv with
`python3.10`, `python3.11`, or `python3.12`. Restart the terminal so tab
completion loads.

## Prompt for an AI coding agent

Paste this into Cursor, Claude Code, or a similar agent. It installs the CLI,
logs you into production, and scaffolds an app. It does not deploy.

```text
Set up the Caraer CLI on this machine and scaffold a Caraer app. Do not push,
deploy, install, or publish the app unless I explicitly ask.

1. Check Python is 3.10 or newer (`python3 --version`). If it is older, stop
   and tell me how to install it.
2. Check Node.js 22 is available (`node --version`). The default `nodejs22`
   runtime and starter CMS module need it. If it is missing, stop and tell me.
3. If `caraer --version` fails, install the CLI:
   prefer `pipx install caraer-cli`, else `uv tool install caraer-cli`,
   else `pip install caraer-cli`. Confirm with `caraer --version`.
4. Confirm the active profile is production before login:
   `caraer profile current`
   base_url must be https://api.caraer.com. If it is not, run `caraer profile use prod`.
5. Install the agent skills so later edits follow Caraer app conventions:
   `caraer skill install`
   Tell me to start a new chat before relying on those skills.
6. Log in with `caraer auth login` and stop so I can approve the device code
   in the browser. Do not ask for or type my password. If device login is
   unavailable, ask me to run `caraer auth login --email <my-email>` myself.
7. Browser login lets the user choose the default CLI company. If no company
   was selected, run `caraer company select` to choose one.
8. Ask whether the app is private to that company or a public marketplace app,
   and what label to use. Then scaffold with platform 2026.2.1 (the default):
   - Private: `caraer apps init --private --label "<Label>" --auth-method NONE`
   - Public: `caraer apps init --label "<Label>"`
   Do not pass `--platform 2026.1`.
9. Change into the new folder and run `caraer apps validate`. Fix only errors
   the scaffold itself reported.
10. Summarize the folder, how to run it locally (`caraer apps local dev`), and
    that `caraer apps push` deploys and installs on the selected company.
    Wait for me before pushing.
```

After that chat, open a **new** agent chat in the app folder. The installed
skills (`caraer-apps`, `caraer-cms`) are what teach the agent the app layout.

```bash
caraer skill install              # ~/.cursor/skills/caraer-apps and caraer-cms
caraer skill install --project    # ./.cursor/skills in the current directory
caraer skill list
```

## Quick start

```bash
caraer auth login
# Choose the default CLI company in the browser after signing in.
# CI or password login: caraer auth login --email you@example.com
caraer company select
```

Browser login saves the chosen company as the default for the active CLI profile.
Use `caraer company select` to change it later.

Use ↑/↓ to highlight a company and Enter to select it. The current company is
highlighted by default. Scripts can still pass a UUID with
`caraer company select <company-uuid>`.

Create a local app:

```bash
caraer apps init --label "My App"
# company-only app:
caraer apps init --private --label "Internal Tool" --auth-method NONE
cd my_app
caraer apps validate
caraer apps local dev           # local server: POST /functions/<name>
```

Deploy only when you mean to. `caraer apps push` syncs the manifest, functions,
webhooks, schedules, inbound routes, and OAuth providers, deploys the function
build, publishes CMS modules, and installs the app on the selected company.

```bash
caraer apps push --dry-run
caraer apps push                # add --wait to block until the app runtime is READY
caraer apps push --wait-for-website  # wait for the module release on the selected website
caraer apps status
caraer apps local logs          # the only local function, or a prompt
caraer apps local logs --all
```

`caraer apps push` validates the local app before planning or pushing, including
with `--dry-run` and `--no-deploy`. Validation errors cancel the command with a
non-zero exit code; fix the reported issues before retrying. Warnings are shown
and allow the push to continue, as with `caraer apps validate`.

Module package publication, app-runtime readiness, and website deployment are
reported separately. For a CMS module push to the selected company,
`--wait-for-website` waits up to 15 minutes for the matching package on the live
site. A failed build or a timeout exits nonzero. A timeout reports Pending and
includes the build ID when available. Package validation checks static relative
asset imports against the packed archive before upload.

Only the company that created the app (or a super-admin) can push builds.

`caraer apps init` creates an unlinked app even when another app is selected.
To link the new folder to an existing remote app, pass `--app-uuid <uuid>` explicitly.
`caraer apps push` uses the current folder's app link; a selected app in another
folder does not override it. An unlinked folder creates its own remote app.

`caraer apps init` and the create-app wizard show each setup step, with elapsed-time
updates every five seconds during long waits. Dependency installation also streams
npm informational logs. Progress messages go to stderr, including when output is
redirected.

`--no-deploy` syncs without a build. Private apps (`caraer apps init --private`,
or `privateApp: true` in `caraer.json`) use the private app API and cannot be
submitted with `caraer publish`.

New apps use workspace `platformVersion: 2026.2.1` (one container per app). Use
`--platform 2026.1` only for the legacy per-function model. See
[docs/platform_versioning.md](docs/platform_versioning.md).

### Add pieces

Run these inside the app folder:

```bash
caraer apps add function my-action
caraer apps add options-function list-items   # dynamic select options
caraer apps add webhook --topic record.candidate.created --function my-action
caraer apps add webhook --mode HTTP --topic record.candidate.updated --url https://example.com/hooks/caraer
caraer apps add schedule heartbeat --cron "0 0 */12 * * *"
caraer apps add inbound echo --auth NONE --sync
caraer apps add setting
caraer apps add lifecycle-hook
caraer apps add module hello --kind section
```

On `2026.2.1` those write code files (see
[`examples/example`](examples/example)):

- Webhook: `manifest.webhooks` on the exported `manifest` object on `src/app/functions/<name>.js`
  (HTTP: `src/app/webhooks/<name>.yaml`)
- Schedule: `src/app/schedules/<name>.js`
- Inbound: `src/app/inbound/<name>.js`

On `2026.2` `add webhook|schedule|inbound` still write JSON under
`src/app/webhooks/`, `schedules/`, and `inbound/`.

`caraer apps init` already creates lifecycle files
(`src/app/lifecycle/{install,uninstall,rotate,update}.js`) and a complete CMS
website starter: `site_header`, `hero`, `features`, `call_to_action`,
`site_footer`, and a `home` page that composes the content sections. Features
and Call to action reuse `modules/section/_components/FeatureCard.astro`. The generated
README explains how to preview Home with `npm run dev`, customize editable
fields, and configure site chrome. Use `--template default` for the minimal
`hello_world` section, or `--template website` to select the full starter explicitly.

 A `2026.2` app is rewritten to `2026.2.1` on the
next `caraer apps push` unless you decline the prompt (default yes) or
pass `--no-upgrade`. `caraer apps upgrade` does the same rewrite without
deploying. See [docs/platform_versioning.md](docs/platform_versioning.md).

`add schedule` and `add setting` open a wizard when you omit flags.
`add setting` writes into `src/app/settings.yaml`.

## Project layout

```text
my_app/
  caraer.json                 # platformVersion 2026.2.1, appUuid, privateApp
  package.json
  src/app/
    app.caraer.yaml           # identity, scopes, auth, details
    settings.yaml             # installer setting fields (optional section grouping)
    functions/<name>.js       # name is the filename; serverless webhooks live in export const manifest
    appbars/<name>.js         # appBars on this file; Caraer runs it for app.bar.triggered
    lifecycle/<hook>.js       # install | uninstall | rotate | update
    schedules/<name>.js
    inbound/<name>.js
    webhooks/<name>.yaml      # HTTP webhooks (POST to a URL, no function)
    shared/                   # import { helper } from "../shared/index.js" from each of the above
    modules/section/<name>/<name>.astro
    modules/preview/<name>/module.tsx
    modules/_shared/
```

A function is a file named after the function, with `export const handler` (Node) or
`def handler` (Python). Helpers live in `shared/`.

Node handlers export `handler`. Payload types come from `@caraer/client`
(`LifecyclePayload`, `WebhookPayload`, `SchedulePayload`):

```js
export const handler = async (req, res) => {
  const body = req.body || {};
  res.status(200).json({ ok: true, event: body.event || null });
};
```

Python handlers use `caraer-client` for the same payload types:

```python
def handler(request):
    return {"statusCode": 200, "body": {"ok": True}}
```

Shared helpers live in `src/app/shared/` and are imported with the same relative
path locally and when deployed, for example `import { helper } from "../shared/index.js"` from
`functions/<name>.js`.

See [`examples/example`](examples/example) for a full `2026.2.1` app
(named files, settings list, inbound, schedule, app bars, CMS module, and
setting-targeted record and due-date webhooks).

A private app can be removed from the company that created it:

```bash
caraer apps delete            # selected private app; asks first
caraer apps delete --yes      # no prompt
```

Uninstall is a different action: it removes one company's install and leaves
the app in place. Delete is creator-company only, and only for private apps.

## Optional GitHub source

An app uses the regular Caraer workflow until a developer in its owning company explicitly links a GitHub repository. The link can point at the repository root or one app folder in a monorepo. A linked pull checks out the branch. A linked push releases the reviewed Git commit. [GitHub setup, releases and CMS reconciliation](docs/repositories.md)

## App pieces

Each piece is a file under `src/app/` that points at a function, except CMS
modules, which are Astro components published with the app.

| Piece | What it does | Guide |
|-------|----------------|-------|
| Serverless functions | The code that runs | [docs/functions.md](docs/functions.md) |
| CMS modules | Blocks for the website builder | [docs/modules.md](docs/modules.md) |
| Webhooks | Run a function when a record or relation changes | [docs/webhooks.md](docs/webhooks.md) |
| Lifecycle | Run a function on install, update, uninstall, or credential rotate | [docs/app_lifecycle.md](docs/app_lifecycle.md) |
| Schedules | Run a function on a cron | [docs/schedules.md](docs/schedules.md) |
| Inbound routes | Public HTTP from an outside system into a function | [docs/inbound.md](docs/inbound.md) |

## Settings

Installation settings are filled in by the admin who installs the app.

`src/app/settings.yaml` is a single-level list of fields. Group related
fields into installer cards with `section` / `sectionSubtitle` on the field.
Caraer lays cards out left to right, top to bottom, at most 3 across.
Fields without `section` stay schema-only (no section card).

```yaml
- name: candidate_mapping
  type: MAPPING
  label: Candidate mapping
  section: Candidate
  sectionSubtitle: Map CV fields and parsing behavior
- name: parse_on_cv_change
  type: SWITCH
  label: Parse when a CV changes
  section: Candidate
- name: custom_mapping
  label: Custom mapping for work experience
  type: SWITCH
  defaultValue: false
- name: work_experience_mapping
  type: MAPPING
  visibleWhen:
    - field: custom_mapping
      operator: EQUALS
      value: true
```

A field with `visibleWhen` is shown, required, and submitted only while every
condition holds. Hidden fields are dropped.

Operators: `EQUALS` (default), `NOT_EQUALS`, `IN`, `NOT_IN`, `IS_SET`,
`IS_NOT_SET`.

Do not ask the installer for the Caraer API base URL. The runtime injects
`body.caraerApiBase`.

`records.<setting:field>.all` on `requiredScopes` follows the installer's
object pick. A path reads one key: `<setting:due_date.objectName>` and
`<setting:due_date.propertyName>` for a property single-select, and
`<setting:field_map.email>` for the mapping row whose `fieldName` is `email`.
A property scope is
`records.<setting:due_date.objectName>.property.<setting:due_date.propertyName>.all`.
The same placeholders work on webhook topics. See
[docs/webhooks.md](docs/webhooks.md).

## Profiles

Config is stored in the user config directory (`config.toml`). Built-in
profiles:

| Profile | API |
|---------|-----|
| `prod` (default) | `https://api.caraer.com` |
| `staging` | `https://v2.staging.api.caraer.com` |
| `dev` | `https://v2.dev.api.caraer.com` |
| `local` | `http://localhost:8080` |

`prod` is the Cloudflare edge. `staging` and `dev` are DNS aliases on Vercel
(`v2.staging.api` → `staging.api.caraer.com`, `v2.dev.api` → `dev.api.caraer.com`)
and are not proxied through Cloudflare.

```bash
caraer profile list
caraer profile use staging
caraer profile set --base-url https://api.caraer.com --output json
```

`--profile <name>` overrides the active profile for a single command.

## Sandboxes

A sandbox clones the selected company's Neo4j database. The company stays the
same. Each company can have at most 3 active sandboxes.

```bash
caraer company select <company-uuid>
caraer sandbox create --name my-test
caraer sandbox use <sandbox-uuid>
caraer sandbox clear
```

Sandboxes isolate Neo4j data. Function runtime code is still the deployed
build. Preview a push with `caraer apps push --dry-run` before you deploy.

## Command groups

- `auth`, `company`, `profile` — session and which API you talk to
- `apps` — scaffold, validate, push, logs, local dev, delete (private apps)
- `webhooks` — formats, events, and test helpers
- `publish` — marketplace review for public apps
- `sandbox` — Neo4j clone of the selected company
- `skill` — install the Cursor agent skills shipped with the CLI

## Further reading

- [Serverless functions](docs/functions.md)
- [CMS modules](docs/modules.md)
- [Webhooks](docs/webhooks.md)
- [App lifecycle hooks](docs/app_lifecycle.md)
- [Scheduled functions](docs/schedules.md)
- [Inbound routes](docs/inbound.md)
- [Platform versioning](docs/platform_versioning.md)
- [Backend contract](docs/backend_contract.md)
- [Changelog](CHANGELOG.md)
- [Security](SECURITY.md)
- Agent skills: [`skills/caraer-apps`](skills/caraer-apps), [`skills/caraer-cms`](skills/caraer-cms)

## License

Proprietary — see [LICENSE](LICENSE).


### Automatically deactivated webhooks

`caraer webhooks list --app <app>` and `caraer webhooks show <webhook-uuid> --app <app>`
show the selected company's webhook status, failure count, HTTP status, reason and time.
To explicitly resume future deliveries, use:

```bash
caraer webhooks reactivate <webhook-uuid> --app <app>
```

Reactivation resets the failure counter. Tests, configuration changes and project pushes
preserve automatic deactivation; old queued events are not replayed. The caller needs
the same permissions as webhook editing. Three combined 400/404 delivery failures
(including retries) deactivate the subscription; 410 deactivates it immediately.
Successful deliveries reset the counter. Lifecycle and app-bar hooks are excluded.

## App modules and preview delivery

### Start a project or extend an app

Run `caraer apps init --label "Hiring Tools" --template app-module` in the
parent directory for a new app. Enter the directory the CLI reports. For an
existing app, start in its directory containing `caraer.json` and skip init.

| Template | Starting point |
| --- | --- |
| `website` (the default when omitted) | A Home page composed of sections, plus site header and footer |
| `default` | One minimal `hello_world` website section |
| `app-module` | A React `record_insights` preview, local SDK and Astro catalog entry |

Every new project creates all eight folders under `src/app/modules/` plus
`_shared/`. Choose the kind by where people will use the module.

| Kind and folder | Where it appears | Target |
| --- | --- | --- |
| `section/` | Reusable content in the CMS page editor, including listings | `cms` |
| `page/` | A whole page that can compose sections | `cms` |
| `header/` | Website header | `cms` |
| `footer/` | Website footer | `cms` |
| `form/` | CMS form rendering | `cms` |
| `cookie_banner/` | Site consent banner | `cms` |
| `preview/` | One record and its related data in V2 | `app` or `cms` for an Astro preview |
| `dashboard/` | Aggregate widgets for V2 dashboards and record layouts, plus record-specific widgets for record layouts | `app` |

The CMS page picker lists sections and pages. Configure site chrome separately.
Run these commands from the project root to create three different modules.

```sh
caraer apps add module job_list --target cms --kind section --framework react
caraer apps add module candidate_card --target app --kind preview
caraer apps add module hiring_pipeline --target app --kind dashboard
```

With no flags, `add module` creates a CMS section. With just `--target app` it
creates a preview. With just `--kind preview` or `--kind dashboard` it selects the
app target. Use `--target cms --kind preview` explicitly for an Astro preview.

### Source layout and existing apps

Edit the literal `export const manifest` in `<name>.astro` for the kind, label,
fields and defaults. For an app module, keep that catalog adapter and edit
`module.tsx` beside it. The CLI inspects the source to select a renderer.
Changing renderer does not require renaming the file.

Existing `modules/<name>/`, `modules/cms/<name>/` and `modules/app/<name>/`
projects can stay in place. The CLI discovers these alongside kind folders.
New modules follow the project's layout. The manifest determines the kind,
and module names must be unique across the app. If validation reports a
duplicate, check for a copy left behind after moving a folder. Published module
paths stay flat, so reorganizing source folders preserves module references
when names stay the same. See [CMS modules](docs/modules.md) for older entry files.

Share React code between a website island and an app module by placing it in
`src/app/modules/_shared/Label.tsx` and using `import Label from "#shared/Label.tsx"`.
Pass data and actions as props. Keep Astro and browser-specific dependencies
out of shared components. The website starter uses `#sections/hero/hero.astro`
to compose Home. Underscore-prefixed helper directories stay out of the picker.

### Choose a renderer

Run `caraer modules registry` to see the approved components, versions and
runtime requirements in this CLI. Run `caraer modules validate` in an SDK
project to see the mode and reason for each module. The optional `module.json`
next to the entry controls the decision.

| Setting | Behaviour |
| --- | --- |
| `{"render":"auto"}` | Default. A supported static SDK layout renders inline. Custom React logic, a shared component import or a direct third-party import moves the entire module into an isolated iframe. |
| `{"render":"native"}` | Reject incompatible code during validation. Choose this when inline delivery is required. |
| `{"render":"iframe"}` | Explicitly isolate the whole module. Check the target client's support before rollout. |

For example, the SDK's `RevenueChart3D` uses the host's Three.js capability.
Importing `three` directly requires an iframe. Use the same entry in either case.
New host capabilities can require a client update.

### Configure record previews

A native layout can bind a metric to all permitted matches while showing just
the latest five related records. Start with the generated preview manifest
and put this layout in `module.tsx`.

```tsx
import { Card, Metric, RecordLink, RelatedRecords } from "@caraer/module-sdk";

export default (
  <Card>
    <RecordLink mode="detail" />
    <Metric label="Total deal value" />
    <RelatedRecords mode="sidebar" alternate="detail" />
  </Card>
);
```

In V2 object settings, create or edit a preview, choose **Module**, and select
the card in the gallery. Sample mappings help compare cards. Set the actual
bindings before saving. For a company, select its name as the title, Deals as
the related object, the company-to-deal relation, the deal title and a numeric
amount. Sort by creation time descending, set the limit to five and choose
`sum`. The total covers all authorized matches. Override the aggregate object,
relation and property to calculate a separate metric.

The installation and the viewer both need access to the objects, relation,
fields and sort property. In custom React, `useCaraer()` supplies the record,
bound fields, settings, property options, related rows, aggregate and navigation.
For a returned row, call `navigation.openRecord({ object: row.object,
recordUuid: row.uuid, mode: "sidebar" })` or use `"detail"`. Keep tokens and
third-party credentials in a server-side app function. The SDK provides no
general-purpose authenticated HTTP client.

### Search related records from a preview

Bind a related record item in a record-content field. The SDK renders a +N
action automatically for `<Field name="subtitle" display="content" />`.
For a custom layout, place the action separately with
`<RelatedRecordsButton field="subtitle" index="2" />`. Import it from
`@caraer/module-sdk`. The zero-based index counts every item, including
text. It defaults to zero. The action appears when there are multiple links.

In a custom React module, call
`navigation.openRelatedRecords?.({ field: "subtitle", index: 2 })`
from a click handler using `useCaraer().navigation`. The portal resolves the
binding against the current record and shows up to five authorized previews,
including the first match. Search covers the full relation. Show more opens
the filtered list of remaining matches. The module gets no search results or
credentials. The standalone fixture logs the action.

### Create a record from a React preview

Declare optional manifest fields `create_object` (OBJECT_SINGLE_SELECT),
`create_relation` (SINGLE_LINE) and `create_label` (SINGLE_LINE). The preview
editor offers a picker for relations to the selected object. Omit the target
to hide the action, or omit the relation for standalone creation. The host
checks the requested target and relation against the saved preview settings.

On interactive web previews, feature-detect the create drawer. Call it from a
click. The host shows its own form with the viewer's field permissions and
explains what the module receives. Cancellation resolves to `null`. Saving
returns only `object` and `uuid`. Supplying a relation also offers a one-use
link to the current source record for 60 seconds.

```tsx
const { navigation, settings } = useCaraer();
async function createRelated() {
  if (!navigation.openCreate || !settings.create_object) return;
  const note = await navigation.openCreate({
    object: String(settings.create_object),
    relation: settings.create_relation ? String(settings.create_relation) : undefined
  });
  if (note) await note.linkToCurrent?.();
}
```

Handle creation and linking errors separately. A failed link leaves the saved
record intact. See the candidate funnel for a complete example. The CLI fixture
simulates the result. Older hosts, mobile sandboxes, read-only samples and
aggregate dashboards do not offer this action.

### Configure dashboard modules

The generated React component uses `useDashboard()` from `@caraer/module-sdk`.
It receives an aggregate and ordered buckets with name, label, count, icon
and color. An empty name represents unassigned records. See the app bar section below for view and record context.

Edit a suite or view dashboard and choose **Add module**, or edit a record
layout and choose **Add block**. Select the module, choose the source object
where offered and bind a single-select property such as Hiring stage. Use the
pencil to change settings.

On a record, **Add block** also lists installed preview modules and dashboard
modules that bind to the current record. The layout stores a copy of the
settings for each block. A saved preview remains a separate option when you
want its settings shared across placements.

- **Hiring Pipeline** uses aggregate data and works on suite, view and record dashboards.
- **Candidate Funnel** binds to the current candidate's properties and stage
  history. Adding a `PROPERTY_SINGLE_SELECT` or `PROPERTY_MULTI_SELECT` field
  to a dashboard module identifies it as record-specific. Add it from
  **Dashboard modules** on record detail. It requires a current record.
- Preview Studio offers only `preview` modules. Use that kind when users should
  be able to create a reusable named preview.

### Test and publish

1. Run `caraer apps local dev --cms` for website modules. For SDK modules,
   run `caraer modules dev` and open `http://127.0.0.1:4175`. Use `--port` to
   change the fixture server port. Test restricted access and narrow screens.
   This server uses synthetic data without a portal session.
2. Put optional fixtures in `fixtures/<name>.json` at the project root.
   A preview can supply `record`, `fields`, `rows`, `settings` and `operation`.
   For the dashboard example, save the following as `fixtures/hiring_pipeline.json`.

   ```json
   {"buckets":[{"name":"applied","label":"Applied","count":9},{"name":"offer","label":"Offer","count":2},{"name":"","label":"Unassigned","count":1}]}
   ```

3. Run `caraer modules validate` for SDK entries, then `caraer apps validate`
   and `caraer apps push --dry-run` for the full project. Check the linked
   app, company, version, grants and module inventory.
4. When ready to deploy, run `caraer apps push --wait`. The shortcut
   `caraer modules publish` validates SDK entries and invokes a **whole-app push**.
   Verify the installed version, configured bindings and viewer permissions
   in V2. Fixture success alone cannot verify live access.

V2 preview modules use [Record content](docs/modules.md#record-content-in-v2-previews)
to combine properties, text and related records in an ordered `PROPERTY_MULTI_SELECT` field.

### V2 tool, trait and record detail bars

On record detail, use `RECORD_DETAIL` for an icon that opens a panel. For a command in the header’s **App actions** menu, declare an action with `RECORD_PREVIEW`. V2 calls this placement **Record detail actions**. Existing actions retain their object visibility and receive the current record UUID. V1 still shows them on preview cards.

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
- **Record detail**. `useRecord()` returns the current record's object, UUID and `fields`. For aggregate dashboard blocks and record detail app bars the only field is the bound single-select property. Preview modules and record-specific dashboard blocks receive their approved field bindings. A denied detail request fails without disclosing a record. The dashboard counts still describe the distribution across the object.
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
