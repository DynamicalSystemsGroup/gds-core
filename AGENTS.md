# Working in gds-core

## Git workflow

Use the [repository branching workflow](CONTRIBUTING.md#branching-workflow) for every change. Use ordinary Git commands. No Git Flow extension is required.

- Inspect `git status --short --branch`, the current branch, and local versus remote history before editing. Preserve local commits and unrelated work. When local `dev` is ahead, keep its unpublished commits in the base of dependent work.
- Start ordinary work from `dev` on a focused `feat/`, `fix/`, `docs/`, `test/`, `refactor/`, `ci/` or `chore/` branch. Continue a matching existing branch. Target `dev` explicitly for its PR.
- For an authorized release, branch `release/<release-id>` from tested `dev`. For an urgent production fix, branch `hotfix/<topic>` from current `main`. Both target `main`. Keep unrelated development out of hotfixes.
- After either lands, merge `main` back into `dev` through a history-preserving PR. Verify the released commit is an ancestor of `dev`. Include the fix in any active release branch before it ships.
- Keep changes off the long-lived branches until integration. Do not commit, push, open or merge PRs, tag, publish or delete branches without authorization for that operation. Never force-push. A local merge does not update GitHub.

## Checks and handoff

- Follow the user's Git identity and signing rules. Where installed, run `ctxcheck` and inspect status before dependency changes, require `ctxcheck --commit` before committing and `ctxcheck --remote <remote>` before fetching or pushing. Resolve mismatches without disabling signing or guards.
- Stage explicit paths and use atomic Conventional Commits. Run affected packages separately as described in [Contributing](CONTRIBUTING.md#tests). Check the diff and update relevant docs and tests.
- Report the working branch, intended target, results and skipped checks. Distinguish local commits and merges from published work.
