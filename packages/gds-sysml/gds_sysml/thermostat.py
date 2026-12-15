"""GDS controls the experiment. OpenSysML evaluates the physical model."""

from pathlib import Path
from statistics import fmean

from gds_sim import Model, Simulation, StateUpdateBlock

from .experiment import sweep
from .graph import Graph
from .opensysml import evaluate
from .study import bind

GAINS = ("lowGain", "nominalGain", "highGain")
WEATHER = ("coldC", "mildC", "warmC")
FIELDS = (
    "initialC",
    "targetC",
    "toleranceC",
    "stepHours",
    "steps",
    "lossKWPerC",
    "capacityKWhPerC",
    *GAINS,
    *WEATHER,
)


def read_inputs(model: Path) -> dict[str, float]:
    values = evaluate(model, *(f"Thermostat::{key}" for key in FIELDS))
    inputs = dict(zip(FIELDS, values, strict=True))
    if not inputs["steps"].is_integer() or not 1 <= inputs["steps"] <= 100:
        raise ValueError("Expected 1 to 100 whole time steps")
    if inputs["stepHours"] <= 0 or inputs["capacityKWhPerC"] <= 0:
        raise ValueError("Time step and thermal capacity must be positive")
    if min(inputs[k] for k in ("lossKWPerC", "toleranceC", *GAINS)) < 0:
        raise ValueError("Heat loss, tolerance and gains must be nonnegative")
    for names in (GAINS, WEATHER):
        if len({inputs[k] for k in names}) != len(names):
            raise ValueError(f"Expected distinct values for {names}")
    return inputs


def simulate(model: Path, inputs: dict[str, float]) -> list[dict]:
    def step(state, params, **kwargs):
        temp = state["temperatureC"]
        gain = "Thermostat::" + params["gain"]
        ambient = "Thermostat::" + params["ambient"]
        next_c, heat = evaluate(
            model,
            f"Thermostat::NextC({temp}, {gain}, {ambient})",
            f"Thermostat::HeatKWh({temp}, {gain})",
        )
        if heat < 0:
            raise ValueError("HeatKWh returned negative energy")
        return {"temperatureC": next_c, "energyKWh": state["energyKWh"] + heat}

    def temperature(state, params, *, signal, **kwargs):
        return "temperatureC", signal["temperatureC"]

    def energy(state, params, *, signal, **kwargs):
        return "energyKWh", signal["energyKWh"]

    block = StateUpdateBlock(
        policies={"thermostat": step},
        variables={"temperatureC": temperature, "energyKWh": energy},
    )
    simulation = Simulation(
        model=Model(
            initial_state={"temperatureC": inputs["initialC"], "energyKWh": 0.0},
            state_update_blocks=[block],
            params={"gain": list(GAINS), "ambient": list(WEATHER)},
        ),
        timesteps=int(inputs["steps"]),
    )
    return [
        {
            **e.params,
            "finalC": e.scores["temperatureC"],
            "energyKWh": e.scores["energyKWh"],
        }
        for e in sweep(simulation).evaluations
    ]


def simulate_native(model: Path, inputs: dict[str, float], config: dict) -> list[dict]:
    """Apply the thermostat decision policy only to a compatible study."""
    expected = {
        "temp": {"initial": "initialC", "next": "NextC"},
        "energy": {"initial": 0.0, "add": "HeatKWh"},
    }
    axes = {"gain": list(GAINS), "ambient": list(WEATHER)}
    if (
        config.get("steps") != "steps"
        or config.get("states") != expected
        or config.get("parameters") != axes
    ):
        raise ValueError("Mapping does not match the thermostat review contract")
    graph = Graph.load(model)
    if graph.package != "Thermostat" or any(
        graph.constants[graph.names[name]] != value for name, value in inputs.items()
    ):
        raise ValueError("Imported attributes differ from OpenSysML")
    return imported_cases(bind(graph, config), inputs, axes)


def imported_cases(simulation: Simulation, inputs: dict, axes: dict) -> list[dict]:
    labels = {axis: {inputs[n]: n for n in names} for axis, names in axes.items()}
    cases = []
    for evaluation in sweep(simulation).evaluations:
        previous = 0.0
        for row in evaluation.results.to_list():
            if row["energy"] < previous:
                raise ValueError("HeatKWh returned negative energy")
            previous = row["energy"]
        cases.append(
            {
                **{
                    axis: labels[axis][value]
                    for axis, value in evaluation.params.items()
                },
                "finalC": evaluation.scores["temp"],
                "energyKWh": evaluation.scores["energy"],
            }
        )
    return cases


def select(
    inputs: dict[str, float], cases: list[dict], *, gains=GAINS, weather=WEATHER
) -> dict:
    """Require terminal comfort in every scenario before comparing mean energy."""
    expected = {(g, a) for g in gains for a in weather}
    if (
        len(cases) != len(expected)
        or {(c["gain"], c["ambient"]) for c in cases} != expected
    ):
        raise ValueError("Incomplete or duplicate scenario grid")
    designs = []
    for gain in gains:
        rows = [c for c in cases if c["gain"] == gain]
        errors = [abs(c["finalC"] - inputs["targetC"]) for c in rows]
        designs.append(
            {
                "gain": gain,
                "meanKWh": fmean(c["energyKWh"] for c in rows),
                "worstErrorC": max(errors),
                "failedScenarios": [
                    c["ambient"]
                    for c, error in zip(rows, errors, strict=True)
                    if not c.get("comfortHolds", error <= inputs["toleranceC"])
                ],
            }
        )
    feasible = [d for d in designs if not d["failedScenarios"]]
    best = min(feasible, key=lambda d: (d["meanKWh"], inputs[d["gain"]]), default=None)
    return {"designs": designs, "recommendation": best}
