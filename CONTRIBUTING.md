# Contributing

## Branching workflow

We use a Git Flow-style workflow with two long-lived branches. `dev` is the default integration branch. `main` records releases. Use a short-lived branch for each change.

| Work | Start from | Branch example | PR target |
|---|---|---|---|
| Feature | `dev` | `feat/sysml-import` | `dev` |
| Routine bug fix | `dev` | `fix/stockflow-wiring` | `dev` |
| Documentation, tests, refactoring or maintenance | `dev` | `docs/first-model`, `test/psuu`, `refactor/compiler`, `ci/docs`, `chore/git-flow` | `dev` |
| Prepare a release | Tested `dev` commit | `release/gds-sim-0.2.0` | `main` |
| Urgent production fix | Current `main` | `hotfix/symbolic-parser` | `main` |
| Return a release or fix to integration | Updated `main` | `main` or `sync/main-to-dev` | `dev` |

### Start ordinary work

Check for local changes and unpublished commits first. With a clean checkout and current remote-tracking refs, use the following sequence.

```bash
git switch dev
git merge --ff-only origin/dev
git switch -c feat/my-change
```

If the fast-forward fails, inspect the divergence and reconcile it before continuing. Keep commits focused and use Conventional Commits. Open a PR against `dev` with the affected packages, tests run and any skipped checks. CI checks the PR target on both long-lived branches. The branch name is a routing check, not proof of the branch's ancestry. Review the actual diff.

### Release and hotfix checklist

1. Start a release branch at the tested integration commit. Limit subsequent changes to stabilization, package versions, changelog and release documentation. For a hotfix, start from the released line on `main`, reproduce the defect and include a regression test.
2. Target `main` from the repository's own `release/*` or `hotfix/*` branch. Review the diff against `main` and wait for checks. Prefer a merge commit to preserve ancestry.
3. Tag only the approved commit on `main` for each package being published. See [Releases](#releases). Pushing a matching tag triggers publication.
4. Open a PR from `main` to `dev` after every release or hotfix. Use a merge commit so Git records the shared history. If there are conflicts, create `sync/main-to-dev` from `main`, merge `dev` into it, resolve and test there, then merge that PR into `dev`. Carry hotfixes into active release branches too.
5. With fresh remote-tracking refs, verify `git merge-base --is-ancestor origin/main origin/dev` succeeds. This closes the release cycle.

## Setup

```bash
uv sync --all-packages
```

## Tests

```bash
# Per-package (preferred — avoids module name collisions)
uv run --package gds-framework pytest packages/gds-framework/tests -v
uv run --package gds-domains pytest packages/gds-domains/tests -v

# Lint
uv run ruff check packages/
uv run ruff format --check packages/
```

## Versioning

Check the package’s `pyproject.toml` first. For dynamic versions, update `__version__` in the file named by `[tool.hatch.version]`. The workspace root and `gds-examples` use static project versions.

When a package starts using a new `gds-framework` API, bump the `gds-framework>=` lower bound in that package's `pyproject.toml` in the same change.

## Releases

Packages are published independently via tag-based CI. Tag format: `<package>/v<version>` (e.g., `gds-framework/v0.2.3`).
