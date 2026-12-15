# From SysML v2 calculations to GDS simulation

## Decision

Use OpenSysML to resolve SysML names and types. Import its API JSON once per model, bind the calculations to a GDS simulation with a small experiment file, and replay representative cases through OpenSysML before relying on the local evaluator. Keep the existing [thermostat design study](README.md) as an independent integration path. For very short experiments direct evaluation remains practical.

The behavioral adapter imports into `gds_sim.Model`. A separate [structural adapter](README.md#import-a-structural-view-as-a-gdsspec) reconstructs a partial `GDSSpec` from a flat export and its manifest. Neither infers engineering requirements or updates a SysML repository.

## Reproduce the comparison

Run from the repository root with Python 3.12+, uv and [OpenSysML v0.13.0](https://github.com/Open-MBEE/OpenSysML/releases/tag/v0.13.0) on PATH. Use trusted local files. No remote engine is involved.

```bash
uv sync --package gds-sysml
uv run --package gds-sysml sysml -version
uv run --package gds-sysml python -m gds_sysml.study packages/gds-sysml/examples/studies/tank.sysml --check
uv run --package gds-sysml python packages/gds-sysml/examples/compare_studies.py
uv run --package gds-sysml python -m pytest packages/gds-sysml/tests -q
```

The first experiment prints every step. Without `--check`, the importer still uses OpenSysML to validate and export the model, then runs the time loop locally. The comparison script repeats each checked study three times, reports timings and final states, and rejects inconsistent traces. Integration tests skip without the executable. Pilot validation was an additional local check and is separate from this test command.

## Models and observations

| Case | Behavior exercised | Observed result | Independent check |
|---|---|---|---|
| [Tank](examples/studies/tank.sysml) | Overflow, conditional, call to Stored | 10 L stored and 6 L spilled at minute 6 | Stored plus spilled equals 4 + 2t at every tick |
| [Battery](examples/studies/battery.sysml) | Depletion and unmet demand | 0 Wh remaining and 13 Wh unserved after five intervals | Charge and unmet demand match the piecewise balance at every tick |
| [Oscillator](examples/studies/oscillator.sysml) | Coupled updates, signs and call order | Position −0.998983 and velocity −0.139455 after 24 steps | The semi-implicit scheme preserves x² + v² − 0.125xv within tolerance |
| [Thermostat](examples/thermostat.sysml) | Feedback, nested calculations, energy accumulation and 3 × 3 parameter grid | All nine endpoints matched the [existing PSUU run](examples/results/evidence.json) | Compare against stored endpoints and source digest |

Each pass covers 12 trajectories, 143 updates and 286 post-update state values. The two paths agreed exactly at the reported precision on all three passes. The comparison also checks initial rows, step and scenario alignment, row count and numeric attributes. It stops at the first discrepancy with relative and absolute tolerances of 1e−10. Both paths share the experiment mapping, input order and GDS scheduler. They can agree on an incorrect mapping. The independent checks above address some of that risk.

### Where the time goes

Median wall time in milliseconds from [three local trials](examples/results/comparison.json), Python 3.14.5, Linux x86-64. The left column includes validation, conversion, binding and local execution. The right column measures the additional direct replay, including checking attribute values, with the mapping already available. Both exclude the version query. These are measurements of this adapter on one machine.

| Study | Import and local run | CLI replay |
|---|---:|---:|
| Battery, 5 steps | 303 | 198 |
| Tank, 6 steps | 307 | 237 |
| Oscillator, 24 steps | 289 | 848 |
| Thermostat, 108 steps | 332 | 3,795 |

A fresh export costs about 0.3 seconds here. For a short trajectory that can cost more than calling the CLI directly. The local thermostat time loop alone took about 2 ms. Most savings come from avoiding a new process and model load on every tick. A persistent OpenSysML service could narrow this gap. This experiment did not measure one.

## How the mapping works

1. [Graph.load](gds_sysml/graph.py) validates a snapshot and requests API JSON plus the library-reference table. It resolves types through qualified library names and follows element IDs within that export. No ID is assumed stable across revisions. OpenSysML describes this [export as experimental](https://github.com/Open-MBEE/OpenSysML/blob/v0.13.0/docs/reference/rdf-mapping.md).
2. For each calculation, input order comes from the definition. A result membership identifies the expression root. References resolve through their referent, calls through their function, and operands through the ordered argument list. The evaluator walks these nodes directly. It never executes source strings.
3. [The binding](gds_sysml/study.py) creates one GDS state-update block. A policy evaluates all the requested calculations against the same previous state. Each update either replaces a variable or adds a delta. The oscillator explicitly calls Speed inside Location to use the updated velocity. Changing dictionary order would be an incorrect way to express this dependency.
4. The sidecar supplies experiment decisions that a calculation signature does not determine. In [tank.toml](examples/studies/tank.toml), `volume` starts from the attribute `initialL` and is replaced by Stored. In [thermostat.toml](examples/thermostat.toml), HeatKWh adds a per-step delta to energy. Using replacement there would lose earlier heat input.

### Add another model

Start with the tank pair. Keep one package and give the SysML and TOML files the same stem. Define literal numeric attributes and named calculations with Real inputs and one Real return. Match input names to state names or parameter axes. Choose a whole step count from 1 to 1000, either literal or by attribute name. A grid is capped at 10,000 aggregate steps. Run with `--check`, then test a known answer or invariant independent of either evaluator.

The supported numeric subset uses finite floating-point values, binary addition, subtraction, multiplication, division, strict less-than and greater-than, lazy conditionals and nonrecursive calls. No unit conversion, arbitrary integer precision, action scheduling, general constraints, inheritance or multi-file resolution is promised. The tank assumes positive net inflow and the battery assumes a nonnegative load. These examples are illustrative.

## Validation and counterexamples

On 2026-12-15, the four models passed both OpenSysML v0.13.0 and the local official SysML v2 Pilot 2026-08 validator, editor build 0.62.0.202609111953, Temurin 21.0.12.1+1. The Pilot harness loaded 94 library resources per file and reported zero diagnostics on each. The harness is available on [GDS main](https://github.com/DynamicalSystemsGroup/gds-core/blob/797316eb8de19217da9c18825b389142b59f0c7b/docs/examples/sysml/validation/ValidateSysML.java). This checks acceptance of the source files. Pilot did not run the trajectories.

| Control | OpenSysML | Pilot | GDS outcome |
|---|---|---|---|
| [Missing expression](tests/fixtures/syntax.sysml) | Syntax error | 1 error, 1 warning | Rejected before conversion |
| [Unknown rate](tests/fixtures/unresolved.sysml) | Unresolved name | 5 errors, 1 warning | Rejected before conversion |
| [Inclusive threshold](tests/fixtures/unsupported.sysml) | Accepted | Zero diagnostics | Rejected by the operator whitelist |

The last case is intentionally valid. A valid source may require behavior that the importer cannot preserve. Never silently substitute zero, strip an operator or guess a transition.

### Structural import is a separate question

I also exported the [older structural thermostat](https://github.com/DynamicalSystemsGroup/gds-core/blob/797316eb8de19217da9c18825b389142b59f0c7b/docs/examples/sysml/thermostat.sysml) from commit 797316e through OpenSysML. The graph contained five part usages including the parent, six ports and three connections. Following each connection's source and target through its chaining features recovered all six endpoint names in the [companion mapping](https://github.com/DynamicalSystemsGroup/gds-core/blob/797316eb8de19217da9c18825b389142b59f0c7b/docs/examples/sysml/thermostat.mapping.json). It contained no calculation definitions. Topology is recoverable here, but it cannot reconstruct the PID algorithm, sample time or a state update. The executable example is a separate proportional controller.

## Alternatives and next experiment

| Approach | Evidence and trade-off |
|---|---|
| Direct OpenSysML evaluation | Tested. A useful reference and low setup cost for a few calls. The output adapter depends on the CLI's formatted value lines. |
| API JSON to local GDS updates | Tested. Best fit for the repeated scalar studies here. Keep versioned fixtures and compare trajectories on every converter upgrade. |
| Structural graph to GDSSpec | Tested with the paired structural export. Recovers forward wiring, block roles and typed spaces. Retains the original omission diagnostics. |
| Persistent OpenSysML runtime | Untested. Compare process reuse and state isolation before implementing more language semantics locally. |
| Dedicated textual parser | Untested. It would need independent name resolution, type checking, imports and standard-library handling. A text parser alone would not establish behavior. |

## Reuse the imported model in PSUU

The [grid runner](gds_sysml/experiment.py) takes a simulation from `bind` and reports final values for each state. It leaves decisions about which axes represent design choices or uncertainty to the calling experiment. Use a model with at least one parameter axis.

```python
from pathlib import Path
import tomllib

from gds_sysml.experiment import sweep
from gds_sysml.graph import Graph
from gds_sysml.study import bind

source = Path("packages/gds-sysml/examples/thermostat.sysml")
settings = tomllib.loads(source.with_suffix(".toml").read_text())
simulation = bind(Graph.load(source), settings)
results = sweep(simulation)
assert len(results.evaluations) == 9
for case in results.evaluations:
    print(case.params, case.scores)
```

The [thermostat runner](gds_sysml/thermostat.py) adds the decision rule. The native and CLI paths produced the same nine cases, failed-scenario lists, recommendation and review file. This is an agreement check for one experiment. The next step for another domain is an explicit link between each structural state owner, its update calculation and the requirement used to rank outcomes.
