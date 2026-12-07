# Working on Resolv

Use one short-lived branch per change. Keep `main` for reviewed changes.

## First setup (PowerShell)

```powershell
Set-Location "$env:USERPROFILE\OneDrive\Desktop\Resolv"
uv sync --frozen
npm.cmd --prefix web ci --ignore-scripts
```

Python 3.12 and Node 22 are the CI versions. Keep `uv.lock` and
`web/package-lock.json` with intentional dependency updates.

## Start the next change

With a clean working tree:

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/short-description
```

The initial setup is already on `chore/developer-workflow` with uncommitted changes.

## Check, review, commit, push

Run Cursor's **Terminal > Run Task > Resolv: check before push**, or:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1
git status --short
git diff
# Stage only the files belonging to this change:
git add -- path/to/changed-file
git diff --cached
git commit -m "Describe the change"
git push -u origin HEAD
```

Use real changed paths in the `git add` command. Review staged changes for
credentials, private customer information and generated data. Never commit `.env`
files or credentials. The local check script runs tests and builds; it is not a
secret scanner. No automatic commit or push hooks are installed.

Create a pull request from your branch into `main` at
https://github.com/venkatpachala/Resolv/compare.
Wait for push and pull request checks, then review and merge through GitHub.

If GitHub rejects a push for lack of permission, ask the owner for collaborator
access or push to your own fork. Cloning does not establish write access. Git
Credential Manager handles GitHub sign-in when a push needs authentication.

If a push is rejected because the remote branch advanced, fetch and inspect the
changes with your collaborator; do not force-push. For an existing feature branch,
`git pull --ff-only` only succeeds when no merge is necessary.

## What runs

| Trigger | Checks |
| --- | --- |
| Local check script | Full pytest suite, frontend types, tests and production build |
| Every branch push | Same tests/build in parallel, workflow syntax validation |
| Pull request | Existing policy/release gates, dependency audit, PostgreSQL isolation and browser journeys |
| Push to main | Push checks plus the existing release gate |
| Nightly | Existing model/retrieval goldens, requiring configured GitHub secrets |

Run `scripts/check.ps1 -Scope Backend` or `-Scope Frontend` for focused feedback.
The local suite uses isolated test persistence and model doubles. Browser,
PostgreSQL and provider-backed checks have separate requirements; a local pass
does not establish production readiness.

## Repository settings

Only local settings were configured: `push.default=current`,
`push.autoSetupRemote=true`, `pull.ff=only`, and `fetch.prune=true`.
The remote remains `venkatpachala/Resolv`; write access has not been verified.

The owner should protect `main` with pull requests and passing required checks.
After this workflow has run, select `push-checks / backend`, `push-checks / frontend`,
`push-checks / workflow-syntax`, and the existing release/product checks as
appropriate in GitHub's rules. Branch protection has not been configured by this
local setup. These workflow changes only run on GitHub after they are committed
and pushed.

For project orientation, start with `docs/CURSOR_HANDOFF.md`, then
`docs/product-system.md`. Follow `web/AGENTS.md` when editing frontend files.
