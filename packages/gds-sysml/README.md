# OpenSysML and GDS

For more models, see the [SysML import study](STUDIES.md). It compares local GDS execution with OpenSysML for a tank, battery, oscillator and thermostat.

Which controller gain brings a room within 1.5 °C of 21 °C after six hours across three outdoor temperatures? This experimental workspace package uses [a standalone SysML model](examples/thermostat.sysml) to define the behavior and GDS to compare the designs.

## Run from the repository root

Use Python 3.12+, uv and the [OpenSysML v0.13.0 CLI](https://github.com/Open-MBEE/OpenSysML/releases/tag/v0.13.0). Put the executable named `sysml` on PATH. The CLI is an external prerequisite. The integration does not need a server.

```bash
uv sync --package gds-sysml
uv run --package gds-sysml sysml -version
model=packages/gds-sysml/examples/thermostat.sysml
uv run --package gds-sysml python -m gds_sysml "$model" build/thermostat
uv run --package gds-sysml sysml -validate -e 'GDSReview::feasible' \
    "$model" build/thermostat/review.sysml
```

Choose a new output directory on each run. Only run trusted, self-contained SysML sources. The runner copies the model into a temporary directory so every evaluation uses the same bytes. It never edits the original or pushes changes to a repository.

### Run a single-file experiment

The [unified thermostat](examples/unified.sysml) includes the room state, two
calculations, candidate gains, weather scenarios and an executable comfort
requirement. This mode needs no TOML sidecar.

```bash
uv run --package gds-sysml python -m gds_sysml --unified \
    packages/gds-sysml/examples/unified.sysml build/unified
```

The [adapter](gds_sysml/unified.py) builds a partial `GDSSpec` with the room
entity, state updates and parameter references. GDS runs PSUU locally and
passes each final temperature to OpenSysML for a `Thermostat::Comfort` verdict
on an instance of `Thermostat::room`. The requirement receives the simulated
temperature as an argument. The engine does not replay the room trajectory.
An unresolved verdict stops the run. A failed verdict rules out that gain
for the scenario. Inspect [the recorded cases](examples/results/unified/evidence.json)
and [the proposed change](examples/results/unified/review.sysml).

Try replacing `finalC >= targetC - toleranceC` with `finalC >= 20.5` in a copy.
No candidate then meets the requirement in every scenario. Change the ordered
gain list and its multiplicity together to explore another grid.

This is a thermostat-specific convention. SysML owns the numeric inputs,
ordered scenario lists, calculations and pass condition. Python binds
`NextC` to the next temperature and adds `HeatKWh` to cumulative energy.
It requires zero starting energy, weights weather cases equally and ranks
feasible designs by mean heat input, breaking ties by lower gain. The
requirement is checked at the final step only. The room state projection
is separate from the PID wiring example below.

### Run the same decision with imported calculations

```bash
uv run --package gds-sysml python -m gds_sysml --native \
    packages/gds-sysml/examples/thermostat.sysml build/thermostat-native
```

The default mode calls OpenSysML at each step. With `--native`, OpenSysML still
validates the source, exports the calculation graph and checks the review.
GDS evaluates the time loop locally. Both modes use the same PSUU grid,
feasibility rule, ranking and output format. The evidence records the execution
mode and, for imported runs, the SHA-256 of the [experiment file](examples/thermostat.toml).
The review contract checks the state and parameter bindings, including energy
accumulation. For a different model use the [generic study runner](STUDIES.md).

## Import a structural view as a GDSSpec

```bash
uv run --package gds-sysml python -m gds_sysml.structure \
    packages/gds-sysml/examples/structure/thermostat.sysml
```

This emits a JSON summary. From Python, use the returned specification for
structural queries.

```python
from pathlib import Path
from gds_sysml.structure import import_structure
from gds.verification.spec_checks import check_reachability

projection = import_structure(
    Path("packages/gds-sysml/examples/structure/thermostat.sysml")
)
spec = projection.spec
assert not spec.validate_spec()
assert check_reachability(spec, "Temperature Sensor", "Update Room")[0].passed
```

The [structural model](examples/structure/thermostat.sysml) and
[companion manifest](examples/structure/thermostat.mapping.json) come from
[GDS commit 797316e](https://github.com/DynamicalSystemsGroup/gds-core/tree/797316eb8de19217da9c18825b389142b59f0c7b/docs/examples/sysml).
Use `--mapping` to supply a different manifest location. This adapter targets
the flat `gds-sysml-structural/0.1` format. It follows actual connection endpoints
and payload types, then uses the trusted manifest for names and block roles.
It checks consistency but cannot authenticate the manifest. Source pointers,
input hashes and export warnings remain available on the projection.

The structural PID example and executable proportional controller are distinct
designs. The projection contains three forward wires and no executable state
transitions. The original exporter omitted the energy feedback connection.
Review the diagnostics before interpreting reachability or missing paths.

## Inspect the decision

The [example evidence](examples/results/evidence.json) includes the source SHA-256, tool versions, input values, nine cases and reasons for rejecting designs. The [review file](examples/results/review.sysml) loads alongside the exact input model. Check the source hash before interpreting the result against a newer design.

The example starts at 17 °C and tests each gain at constant outdoor temperatures of 0, 5 and 10 °C. Twelve half-hour steps simulate a single room with heat loss, thermal capacity and proportional heating. The idealized heater has no power cap. Temperatures and energy use the units in the attribute names.

| Gain (kW/°C) | Mean heat input (kWh) | Worst final error (°C) | Outside tolerance |
|---|---:|---:|---|
| 0.5 | 9.91 | 3.57 | All three |
| 1.0 | 13.26 | 1.95 | Cold and mild |
| 2.0 | 15.31 | 1.00 | None |

Only feasible designs enter the energy comparison. Equal scenario weights determine mean heat input. Lower gain breaks ties. If every design fails, the review declares `feasible = false` and omits the proposal. These scenarios give no probability estimate or guarantee about temperatures between the start and end.

For a feasible result, inspect the proposed gain and remaining tolerance in OpenSysML.

```bash
uv run --package gds-sysml sysml -validate \
    -e 'GDSReview::proposedGain' -e 'GDSReview::marginC' \
    "$model" build/thermostat/review.sysml
```

Try changing `toleranceC` to 2.0 in a copy and rerun into a fresh directory. The nominal gain now qualifies and uses less heat. To accept a proposal, review the assumptions and update the design separately.

## Implementation and limits

- [OpenSysML adapter](gds_sysml/opensysml.py) validates and evaluates scalar expressions. It reads the CLI's JSON report, including version-specific formatted output.
- [Experiment](gds_sysml/thermostat.py) binds the named Thermostat attributes and calculations to a GDS simulation. GDS Analysis PSUU enumerates the gain and weather grid. In default mode OpenSysML evaluates both `NextC` and `HeatKWh` using the same previous temperature.
- [Runner](gds_sysml/__main__.py) writes the decision and checks the proposed value against its named source attribute in OpenSysML.

This first adapter supports the example's fixed names, scalar values, three gains, three weather cases and 1–100 steps. Launching a CLI per step favors inspectability over throughput. General SysML behavior translation, PID dynamics, unit conversion, external model libraries and repository synchronization are outside this example.

## Test

```bash
uv run --package gds-sysml python -m pytest packages/gds-sysml/tests -q
```

Integration tests require the CLI and skip when it is absent. The CI matrix supplies the pinned Linux binary after verifying its checksum.
