"""Compare native GDS trajectories with OpenSysML calls for a scalar study."""

import argparse
import hashlib
import json
import math
import subprocess
import time
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

from gds_sim import Model, Simulation, StateUpdateBlock

from .graph import Graph, number
from .opensysml import command, evaluate


def bind(graph: Graph, config: dict, reference: Path | None = None) -> Simulation:
    """Bind named calculation inputs to old state and parameter axes."""

    def resolve(value):
        if isinstance(value, str):
            key = graph.names.get(value)
            if key not in graph.constants:
                raise ValueError(f"Unknown numeric attribute: {value}")
            return graph.constants[key]
        return number(value)

    if reference is not None:
        names = [n for n, key in graph.names.items() if key in graph.constants]
        if names:
            values = evaluate(reference, *(f"{graph.package}::{n}" for n in names))
            for name, actual in zip(names, values, strict=True):
                if resolve(name) != actual:
                    raise ValueError(f"Attribute differs in OpenSysML: {name}")

    if set(config) - {"steps", "states", "parameters"}:
        raise ValueError("Unknown study fields")
    if not isinstance(config["states"], dict) or not isinstance(
        config.get("parameters", {}), dict
    ):
        raise ValueError("Expected state and parameter tables")
    steps = resolve(config["steps"])
    if not steps.is_integer() or not 1 <= steps <= 1000:
        raise ValueError("Expected 1 to 1000 steps")
    params = {}
    for name, axis in config.get("parameters", {}).items():
        if not isinstance(axis, list) or not axis:
            raise ValueError(f"Empty or invalid axis: {name}")
        params[name] = [resolve(v) for v in axis]
    states = config["states"]
    if not states or set(states) & (
        set(params) | {"subset", "run", "timestep", "substep"}
    ):
        raise ValueError("Missing, ambiguous or reserved state")
    if math.prod(map(len, params.values())) * steps > 10000:
        raise ValueError("Study exceeds 10000 total steps")
    initial, updates = {}, {}
    used = set()
    for name, rule in states.items():
        if not isinstance(rule, dict) or set(rule) not in (
            {"initial", "next"},
            {"initial", "add"},
        ):
            raise ValueError(f"Expected initial and either next or add for {name}")
        initial[name] = resolve(rule["initial"])
        calc = rule.get("next", rule.get("add"))
        fn = graph.functions.get(graph.names.get(calc))
        if fn is None:
            raise ValueError(f"Missing calculation: {calc}")
        used.update(fn.inputs)
        updates[name] = fn
    if used - states.keys() - params.keys() or params.keys() - used:
        raise ValueError(f"Check input bindings for {sorted(used)}")

    def tick(state, params, **kwargs):
        env = state | params
        calls = [(fn, [env[k] for k in fn.inputs]) for fn in updates.values()]
        if reference is None:
            values = [graph.call(fn, args) for fn, args in calls]
        else:
            exprs = [f"{fn.name}({', '.join(map(str, args))})" for fn, args in calls]
            values = evaluate(reference, *exprs)
        return dict(zip(updates, values, strict=True))

    def updater(name):
        def update(state, params, *, signal, **kwargs):
            base = state[name] if "add" in states[name] else 0.0
            return name, number(base + signal[name])

        return update

    block = StateUpdateBlock(
        policies={"step": tick}, variables={name: updater(name) for name in states}
    )
    model = Model(initial_state=initial, params=params, state_update_blocks=[block])
    return Simulation(model=model, timesteps=int(steps))


def compare(rows, oracle, states):
    maximum = 0.0
    for row, expected in zip(rows, oracle, strict=True):
        for key in ("subset", "timestep", "run", "substep"):
            if row[key] != expected[key]:
                raise ValueError(f"Trace alignment differs: {key}")
        for name in states:
            a, b = row[name], expected[name]
            if not math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-10):
                raise ValueError(
                    f"Subset {row['subset']} tick {row['timestep']} {name}: {a} != {b}"
                )
            maximum = max(maximum, abs(a - b))
    return maximum


def study(source: Path, *, check: bool = False) -> dict:
    data = source.read_bytes()
    mapping = source.with_suffix(".toml").read_bytes()
    config = tomllib.loads(mapping.decode())
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "study.sysml"
        snapshot.write_bytes(data)
        start = time.perf_counter()
        graph = Graph.load(snapshot)
        sim = bind(graph, config)
        ready = time.perf_counter()
        rows = sim.run().to_list()
        done = time.perf_counter()
        report = {
            "package": graph.package,
            "engine": command("-version").splitlines()[0],
            "modelSHA256": hashlib.sha256(data).hexdigest(),
            "mappingSHA256": hashlib.sha256(mapping).hexdigest(),
            "calculations": {fn.name: fn.inputs for fn in graph.functions.values()},
            "parameters": sim.model.params,
            "steps": sim.timesteps,
            "importSeconds": ready - start,
            "nativeSeconds": done - ready,
            "trace": rows,
        }
        if check:
            start = time.perf_counter()
            oracle = bind(graph, config, snapshot).run().to_list()
            report["cliSeconds"] = time.perf_counter() - start
            report["maxAbsError"] = compare(rows, oracle, config["states"])
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Model with matching .toml file")
    parser.add_argument("--check", action="store_true", help="Replay via OpenSysML")
    args = parser.parse_args()
    try:
        print(
            json.dumps(study(args.model, check=args.check), indent=2, allow_nan=False)
        )
    except (
        ValueError,
        KeyError,
        OSError,
        ArithmeticError,
        subprocess.TimeoutExpired,
    ) as e:
        parser.exit(1, f"Study failed: {e}\n")


if __name__ == "__main__":
    main()
