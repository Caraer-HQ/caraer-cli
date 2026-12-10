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

The local CMS preview has **Modules** for individual components and **Pages**
for composing pages from the current app's sections. Pages saves drafts in this
browser, scoped to the app workspace. Its preview uses the local modules and
the selected company's branding when available.

Use **Metadata & sharing** to edit the excerpt and SEO fields and see example
search and social cards. **Export draft** downloads a CMS v2 page document with
module references, stable placement IDs, and field overrides plus defaults.
Images remain references, and shared site chrome and live record data are
resolved by Caraer. The editor and export do not write to the connected CMS.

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
and Call to action reuse `modules/_components/FeatureCard.astro`. The generated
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
    modules/<name>/<name>.astro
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
