# Choose a thermostat gain with OpenSysML and GDS

Which gain brings a room within 1.5 °C of 21 °C after six hours, even on the
coldest day in the study? In this experiment, GDS simulates nine combinations
of controller gain and outdoor temperature. OpenSysML checks the final
temperature against the requirement defined in the same SysML file.

## Run the experiment

Use a checkout of [gds-core on dev](https://github.com/DynamicalSystemsGroup/gds-core/tree/dev),
Python 3.12 or later, uv, and the [OpenSysML v0.13.0 CLI](https://github.com/Open-MBEE/OpenSysML/releases/tag/v0.13.0).
Make the executable available as `sysml` on your PATH. Run these commands
from the repository root with a new output directory.

```bash
uv sync --package gds-sysml
uv run --package gds-sysml sysml -version
model=packages/gds-sysml/examples/unified.sysml
uv run --package gds-sysml python -m gds_sysml --unified "$model" build/unified
```

The [single-file model](https://github.com/DynamicalSystemsGroup/gds-core/blob/dev/packages/gds-sysml/examples/unified.sysml)
defines the room, heating equation, temperature update, candidate gains,
weather scenarios and `Comfort` requirement. The Python adapter binds those
names to the simulation. Each half-hour step replaces the room temperature
and adds the heat supplied during that interval to cumulative energy.

## Read the result

The example proposes `Thermostat::highGain = 2.0`. Open
`build/unified/evidence.json` to inspect each case's `finalC`, `energyKWh`
and `comfortHolds` fields. The [recorded evidence](https://github.com/DynamicalSystemsGroup/gds-core/blob/dev/packages/gds-sysml/examples/results/unified/evidence.json)
includes the input hash and tool versions.

| Gain (kW/°C) | Scenarios meeting comfort | Mean heat supplied (kWh) |
|---|---:|---:|
| 0.5 | 0 of 3 | 9.91 |
| 1.0 | 1 of 3 | 13.26 |
| 2.0 | 3 of 3 | 15.31 |

Only gains that pass every weather case qualify. Among those, GDS selects
the lowest mean heat input with equal weights, breaking ties by lower gain.
The three scenarios do not give a probability of success. The heater has no
power cap and the check covers only the final temperature.

Load the separate proposal with the unchanged source file to inspect it.

```bash
uv run --package gds-sysml sysml -validate -e 'GDSReview::feasible' \
    -e 'GDSReview::proposedGain' "$model" build/unified/review.sysml
```

The runner leaves the source untouched. If no gain qualifies, the review
sets `feasible` to false and omits `proposedGain`. An unresolved requirement
stops the experiment.

## Try a stricter requirement

Copy the model and replace `finalC >= targetC - toleranceC` with
`finalC >= 20.5`. Run the copy in a fresh output directory. Even the
highest gain misses the new lower bound in the coldest scenario, so the
result contains no proposal.

## Choose a different workflow

- **Check an imported calculation.** Run the tank example below to compare
  each GDS step with OpenSysML. The [study guide](https://github.com/DynamicalSystemsGroup/gds-core/blob/dev/packages/gds-sysml/STUDIES.md)
  also covers a battery and an oscillator. These models use a matching TOML file.
- **Inspect architecture.** The [structural PID example](../examples/sysml/README.md)
  uses a separate model and mapping manifest. Its wires describe connectivity.
  The simulation above uses a proportional controller.
- **Design a parameter search.** See [Parameter sweep](parameter-sweep.md) for
  how GDS evaluates alternatives.

```bash
uv run --package gds-sysml python -m gds_sysml.study \
    packages/gds-sysml/examples/studies/tank.sysml --check
```

The single-file adapter recognizes the thermostat's named elements. General
action scheduling, unit conversion and synchronization with a model repository
remain outside this example. See [SysML interoperability](sysml-v2.md) for
the supported import and export paths.
