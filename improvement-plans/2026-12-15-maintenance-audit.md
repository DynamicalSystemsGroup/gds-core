# GDS maintenance audit · 15 December 2026

Three independent reviews covered reader navigation, code navigation and contributor workflows. I compared GitHub's default branch `dev` at `1285009` with `main` at `797316e`. I ran checks against a clean archive of the latter so the findings account for the latest fixes. The recommendations below are proposed changes.

## 1. Make a fresh clone a safe starting point

GitHub reported that `dev` was unprotected and eight commits behind protected `main`, with no unique commits. It lacks the symbolic expression fix in `54d0ea1`, its regression tests and the new symbolic and SysML guides. [Branch instructions](../CLAUDE.md#branching-workflow) direct contributors to target `dev`. [CI](../.github/workflows/ci.yml), [Security](../.github/workflows/security.yml) and [CodeQL](../.github/workflows/codeql.yml) filter pull requests to `main`. A scheduled scan does not validate a proposed merge.

**First action** — recheck ancestry, fast-forward `dev` and ensure the symbolic regression suite passes there. If the two-branch release process is intentional, protect both targets, run the same PR checks and sync release fixes back promptly. Otherwise prefer protected `main` as the default and update contribution guidance. Keep publication and Pages deployment separate from PR validation.

**Done when** a default clone includes the fix, the contributor guide names the actual PR target, and a PR there shows test, security and documentation checks.

## 2. Fix a misleading verification result

The [stock-flow SIR example](../packages/gds-examples/stockflow/sir_epidemic_dsl/model.py#L69) declares Contact Rate as an input to Infection Rate. Its compiled SystemIR contains a direct, non-temporal edge. [SC-003](../packages/gds-framework/gds/verification/spec_checks.py#L129) reports that Contact Rate cannot reach Infection Rate. The [spec compiler](../packages/gds-domains/gds_domains/stockflow/dsl/compile.py#L351) registers only flow-to-stock connections, even though the example promises all inter-block connections. This can mislead users tracing parameter influence.

From the workspace root after setup, reproduce with the original example.

```bash
PYTHONPATH=packages/gds-examples/stockflow uv run python - <<'PY'
from sir_epidemic_dsl.model import build_spec, build_system
from gds.verification.spec_checks import check_reachability

src, dst = "Contact Rate", "Infection Rate"
print([w for w in build_system().wirings if (w.source, w.target) == (src, dst)])
print(check_reachability(build_spec(), src, dst))
PY
```

**First patch** — add a regression for that edge, an auxiliary-to-flow edge and an unrelated pair. Derive the spec's forward connections from the same declared dependencies as the composition tree. Keep temporal loops separate until the intended reachability semantics are explicit. Check the space attached to each connection. Comparing only block names could hide a type error.

## 3. Give readers one working first model

- Put three direct links above the [README package table](../README.md#packages) and on the [home page](../docs/index.md). Lead with [Build a thermostat](../docs/guides/getting-started.md), then [Choose a package](../docs/packages/index.md) and [Contribute](../CONTRIBUTING.md). Keep the existing [learning path](../docs/tutorials/getting-started.md) for readers who want alternatives. Preserve existing URLs.
- Repair the [framework Quick Start](../docs/framework/getting-started/quickstart.md#L35). Running its Python blocks in order raises NameError for `update_i`. Both `update_i` and `update_r` are missing. Defining them like `update_s` yielded 15/18 checks because all three mechanisms lacked outputs. Giving each the corresponding forward output, such as `Susceptible Count`, yielded 18/18 in a temporary copy. Explain what those outputs represent. Keep G-002 enabled.
- Replace old installation names in the thermostat, control, business, games, stockflow and software tutorials. Use `gds-domains` for control and `gds-domains[games]` for games. Update legacy package READMEs too. The [games README](../packages/gds-games/README.md#quick-start) imports a missing `ogs.dsl` submodule. Point the [old framework clone instructions](../docs/framework/getting-started/install.md#development-setup) to one workspace setup guide.
- Turn the [API groups table](../docs/api/index.md#api-groups) into links to actual modules. Label guide-only coverage. Move Learn ahead of the long Packages menu in [navigation](../mkdocs.yml#L200). Keep research and proposals separate from supported behavior.

**Done when** a newcomer reaches a working example in one click, can install from supported distributions and can find the referenced module without searching. Run both introductory pages' actual code blocks in order on PRs and assert expected results. A successful site build alone cannot detect undefined Python names.

## 4. Make ownership visible before moving code

Add a short “Where to change what” table to the contributor guide. Link the existing files directly.

| Change | Start here | Check here |
|---|---|---|
| Domain syntax and declarations | [Control elements](../packages/gds-domains/gds_domains/control/dsl/elements.py) | [Control behavior](../packages/gds-domains/tests/control/) |
| Model to spec or IR | [Thermostat caller](../packages/gds-examples/gds_examples/getting_started/stage3_dsl.py) → [Control compiler](../packages/gds-domains/gds_domains/control/dsl/compile.py) → [Framework compiler](../packages/gds-framework/gds/compiler/compile.py) | [Getting started tests](../packages/gds-examples/tests/test_getting_started.py) |
| Structural or semantic checks | [IR checks](../packages/gds-framework/gds/verification/generic_checks.py) and [spec checks](../packages/gds-framework/gds/verification/spec_checks.py) | [Framework tests](../packages/gds-framework/tests/) |
| Executable model | [Spec adapter](../packages/gds-analysis/gds_analysis/adapter.py) → [Simulation](../packages/gds-sim/gds_sim/model.py) | [Analysis](../packages/gds-analysis/tests/) and [simulation](../packages/gds-sim/tests/) |

Group the nine implementation packages separately from eight compatibility distributions. For each old name, list its replacement import, supported old imports and migration status. Audit unique tests before retiring any old suite. Keep behavior tests under the implementation owner and small import and warning tests under the compatibility name. For example, compare [old control tests](../packages/gds-control/tests/test_compile.py) with [current tests](../packages/gds-domains/tests/control/test_compile.py).

After fixing the reachability issue, consider extracting the repeated parallel composition, port matching and explicit wiring helpers from [control](../packages/gds-domains/gds_domains/control/dsl/compile.py#L202) and [stockflow](../packages/gds-domains/gds_domains/stockflow/dsl/compile.py#L201). Pin ordering and emitted wires in tests first. Leave role selection and temporal behavior in each domain.

## 5. Give contributors the same checks as CI

1. Replace the [README all-tests command](../README.md#L42) with a small checked-in runner shared by CI. Start a new pytest process per package. Target the whole examples directory because 18 of its 23 test files sit outside its tests directory. Include proof, whose nine test files are absent from the current CI matrix. Report each suite and return failure if any expected suite fails.
2. Track a reviewed workspace lock for development and CI. [The ignore list](../.gitignore#L17) currently excludes it. Keep library dependency ranges for consumers and periodically test fresh resolution separately. Validate the minimum supported Python version alongside a current version.
3. Align [pre-commit](../.pre-commit-config.yaml) and CI Ruff versions. Require clean changed files first. Resolve the existing backlog in small batches, reviewing runtime annotation imports carefully. [The advisory jobs](../.github/workflows/ci.yml#L19) currently also swallow tool failures.
4. Run strict documentation builds on PRs affecting docs, package code or documentation configuration. Keep deployment permissions on the deployment job only.
5. In [publishing](../.github/workflows/publish.yml#L24), compare the tag name and version with built wheel metadata, smoke-test the wheel in isolation and publish only matching artifacts. Correct [version instructions](../CONTRIBUTING.md#versioning) for the static root and examples versions.

## Verification record

A temporary archive of `797316e` used CPython 3.14.5 and fresh workspace resolution. No branch, package source, workflow or remote setting was changed.

- `uv sync --all-packages` succeeded. The README command with `--collect-only` failed on conflicting framework and interchange `tests.conftest` imports.
- Ran `HYPOTHESIS_PROFILE=ci .venv/bin/python -m pytest <path> -q` separately for all 17 packages after installing the docs group. Paths were each package's tests directory, except the full examples directory. Ten returned success, including proof and PSUU. Skips occurred. Seven failed during collection or setup, before testing behavior.

| Failing distribution | Example missing import |
|---|---|
| gds-business | `gds_business.cld` |
| gds-control | `gds_control.dsl` |
| gds-games | `ogs.dsl` |
| gds-owl | `gds_owl._namespace` |
| gds-software | `gds_software.c4` |
| gds-stockflow | `stockflow.dsl` |
| gds-symbolic | `gds_control.dsl` from its test setup |

- `uv run ruff check packages/ --statistics` reported 280 findings. `uv run ruff format --check packages/` flagged 32 files. No autofixes were applied.
- `uv sync --all-packages --group docs` and `uv run mkdocs build --strict` succeeded. The strict build took 139.70 seconds despite the broken Python example.
- The thermostat guide's sequential Python snippets ran and all 56 tests in its dedicated example suite passed. The SIR Quick Start and stock-flow reachability reproductions are described above.
- No published-wheel installation, complete external link crawl, browser accessibility test, alternate Python matrix, release or deployment was performed.

## 6. What to borrow from OpenSysML

I reviewed [Open-MBEE/OpenSysML at ed4921c](https://github.com/Open-MBEE/OpenSysML/tree/ed4921ccd8bdc3221649ae8a7b2c93210a69a467) on its default branch, `develop`. This was a source review of guidance, tests and workflow definitions. I did not run its toolchain or verify enforcement settings. The recommendations below adapt the ideas to this Python workspace.

### Give each question one home

OpenSysML's [contributor guidance](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/CONTRIBUTING.md#documentation) separates teaching, lookup, implementation and project status. Its [second lesson](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/docs/guide/02-first-model.md) has the reader build and inspect a model. These are editorial roles. The [published navigation configuration](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/mkdocs.yml#L218) also has product-specific entries.

| GDS reader question | Proposed home | First change |
|---|---|---|
| How do I start? | Learn | Install → build the thermostat → inspect the verification result → choose a domain. Keep the longer example sequence optional. |
| How do I accomplish a task or look up a name? | How-to and Reference | Keep procedures separate from exhaustive tables. Link package name → supported import → example → module reference. |
| Where do I implement or debug a change? | Contributor guide | Add the ownership table from section 4 and a walkthrough of one failing model. Link from the root contribution guide. |
| What can I rely on? | Project status | Keep support levels, migration policy, releases and experimental interoperability claims together. Link research separately. |

Start with links and menu order. Preserve deep links to existing pages. Test the result by asking a new contributor to find the supported control import, the code that emits a wire and the test that verifies it.

**A concrete drift check.** The [thermostat guide](../docs/guides/getting-started.md#L294) stops at SC-007. The [verification catalogue](../docs/guides/verification.md#L359) and [implementation](../packages/gds-framework/gds/verification/spec_checks.py#L333) include SC-008 and SC-009. Explain the purpose of semantic verification in the tutorial and link to the catalogue. If the tutorial intentionally covers a subset, name the subset explicitly. OpenSysML's [documentation checks](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/Makefile#L991-L1008) check catalogue freshness and figures. Its [link checker](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/scripts/check-doc-links.py#L1-L12) skips fenced examples. GDS should additionally execute its two starter examples.

### Make architecture easy to follow and verify

OpenSysML's developer guide provides [change recipes](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/DEVELOPING.md#L1093), a [debugging sequence](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/DEVELOPING.md#L1162) and [completion criteria by change type](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/DEVELOPING.md#L1357). Its [layer test](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/tests/hygiene/layering_test.go#L150) compares real dependencies with an explicit model.

For GDS, begin with two small import tests. Keep the framework independent of domain implementations. Keep active implementations independent of deprecated wrappers. Limit these rules to production imports and allow the compatibility packages to import their replacements. Use the existing Python test stack.

Use the SIR case in section 2 as the first debugging walkthrough. Trace the declaration into **both** compiler outputs, then inspect the reachability finding. Drawing a single linear pipeline here would hide the divergence. Borrow the [shared scenario idea](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/conformance/README.md) with a small parameterized test of declared edges, unrelated pairs and expected findings. Compare only semantics shared by both representations.

### Keep integration and release checks aligned

OpenSysML [documents the return of release fixes to develop](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/CONTRIBUTING.md#branches), [runs PR checks across targets](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/.github/workflows/pr.yml#L1-L18) and [tests agreement between CI test lists](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/tests/hygiene/race_shards_test.go#L16). Its [example check explicitly fails on a skip](https://github.com/Open-MBEE/OpenSysML/blob/ed4921ccd8bdc3221649ae8a7b2c93210a69a467/.github/workflows/pr.yml#L519-L528).

For GDS, keep the existing two branches only if releases need a separate staging point. If retained, add a release checklist item to verify the release commit is reachable from dev after synchronization. Use one suite list for local runs and CI. Compare it with discovered workspace packages and fail if any is unclassified. Distinguish required behavior suites from legacy import checks. Fail if a required example is skipped. Avoid porting their second CI provider, multiple scheduling tiers or self-model infrastructure until a measured need emerges.

### Suggested first three changes after branch synchronization

1. **Restore confidence in the tests.** Cover both PR targets, include proof, classify all 17 packages and demonstrate that removing proof from the suite list fails validation.
2. **Make the first model dependable.** Repair Quick Start, link the thermostat directly, consolidate the verification catalogue and run both pages on PRs. Intentionally omit one mechanism in a temporary copy to confirm the test catches it.
3. **Document and test one compiler path.** Reproduce and repair SIR reachability, add the ownership map and import checks, then use the same approach for the next domain.
