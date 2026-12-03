# Use a GitHub repository for one Caraer app

Repository linking is optional per app. You can initialize, pull, validate and deploy a regular Caraer app with your Caraer login, including in an ordinary Git checkout. A Git remote by itself does not link an app.

## Link a repository

Sign into the owning Caraer company as a developer. The Caraer GitHub App needs read access to the selected repository. The CLI asks for your personal GitHub authorization when you first use a linked command. Cloning and pushing your own branches use your usual Git credentials. For CI, provide a short-lived GitHub App **user access token** as the masked environment variable `CARAER_GITHUB_USER_TOKEN`.

Commit the app's `caraer.json` with its existing `appUuid` and its actual `srcDir`. Use `--path` to select the folder containing that file. For a new workspace, run `caraer apps init --app-uuid "$APP_UUID" --dir ./new-app` in a fresh directory, review the scaffold and commit the files you intend to use. For an existing deployed app, a regular `apps pull` into a separate directory gives you a copy to compare. Keep local credentials, runtime `.env` and `.caraer/` out of Git.

```bash
caraer apps repo link "$APP_UUID" acme/platform-apps --branch main --path apps/site --dry-run
caraer apps repo link "$APP_UUID" acme/platform-apps --branch main --path apps/site
```

The review lists project-file differences, module-file differences and names found in the deployed root `.env`. You can inspect the contents before linking from an existing repository checkout:

```bash
REVIEW_ROOT="$(mktemp -d)"
caraer apps pull "$APP_UUID" --dir "$REVIEW_ROOT/current" --no-select
git diff --no-index -- "$REVIEW_ROOT/current/src/app" ./apps/site/src/app
```

Substitute each workspace’s configured source directory for `src`. Check how deployment supplies the required environment variables before adopting the repository. The repository build excludes local environment files. Use `--accept-project-differences` after reviewing intentional project differences. CMS differences require reconciling the published module source before the link can be accepted. A changed branch head, active build or catalog invalidates an earlier review.

## Develop and release

```bash
caraer apps pull "$APP_UUID" --dir ./platform-apps
cd ./platform-apps/apps/site
caraer apps validate
caraer apps repo status
```

Pull clones the whole repository and selects the configured app folder. Repeat pulls fast-forward a clean checkout of the linked branch. Commit or stash local edits first. After a repository rename, update the local origin to the name shown by `apps repo status`. Use your usual feature branches and GitHub pull requests. After merging, switch back to the release branch.

```bash
caraer apps pull "$APP_UUID"
caraer apps push --target sandbox --version 1.2.3 --dry-run
caraer apps push --target sandbox --version 1.2.3 --yes
caraer apps release version
caraer apps release builds list
```

The server uses the reviewed commit and app path for the project archive and CMS package. The preview lists the commit, target, versions, module names and retirements. A release must name each deliberately removed module with `--retire-module NAME`. Use `--no-deploy` for a build-only linked push. A merge alone never starts a Caraer release. A v2 deploy can initially be pending. Use `--wait` to wait for runtime readiness before publishing CMS modules. If a request is interrupted, retry the same commit, version and target. An accepted build can be reused.

Release status reports the linked branch head, the active project build's commit, deployment target and status, registered CMS revision, latest published package when available, and the selected company's installation evidence. A site's compiled package version needs a matching installation/build record. The selected company can still be pinned to an earlier release. While activation is pending, `activeProjectVersion` identifies the selected build and `liveVersion` reads `unknown`.

## Import an edit made in Caraer

When another editor publishes a CMS module outside Git, the server stops a stale release before creating a build. Start the import from the app folder. The CLI creates a new branch and worktree at the previous shared commit. Inspect the diff, including dependency changes.

```bash
REVIEW_DIR="$(mktemp -d)/cms-review"
caraer apps repo reconcile --worktree "$REVIEW_DIR"
git -C "$REVIEW_DIR" status --short
git -C "$REVIEW_DIR" diff
git -C "$REVIEW_DIR" add -- apps/site
git -C "$REVIEW_DIR" commit -m "Import current Caraer CMS modules"
IMPORT_SHA="$(git -C "$REVIEW_DIR" rev-parse HEAD)"
git -C "$REVIEW_DIR" push -u origin HEAD
```

Review and merge the import into the release branch using GitHub. Preserve the import commit in that branch's history, for example with a merge commit. Resolve any overlap with other developers' edits in Git. For an initial link, repeat `apps repo link` after the branch contains the current CMS source. For an existing link, record the imported snapshot, then release the merged head.

```bash
caraer apps repo reconcile --accept-commit "$IMPORT_SHA"
caraer apps pull "$APP_UUID"
caraer apps push --target sandbox --version 1.2.4 --dry-run
```

## Disconnect

```bash
caraer apps repo unlink "$APP_UUID"
```

An authorized developer in the owning company can disconnect with Caraer credentials even after GitHub access is revoked. The repository, working tree, active deployment and build history survive unlinking. Future pulls and pushes use the regular Caraer workflow. Choose a separate folder for the first ordinary pull if you want to keep the Git checkout as it was.
