"""One-file thermostat profile. The SysML engine owns requirement semantics."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from gds.blocks.roles import Mechanism
from gds.spec import GDSSpec
from gds.state import Entity, StateVariable
from gds.types.interface import Interface, port
from gds.types.typedef import TypeDef

from .graph import REAL, Graph
from .opensysml import evaluate, export_graph
from .study import bind
from .thermostat import imported_cases, select

PROFILE_TYPES = {
    "PartUsage",
    "Multiplicity",
    "MultiplicityRange",
    "RequirementDefinition",
    "RequirementConstraintMembership",
    "ConstraintUsage",
    "SubjectMembership",
}
ROOM = "Thermostat::room"
REQUIREMENT = "Thermostat::Comfort"


@dataclass
class Experiment:
    spec: GDSSpec
    graph: Graph
    config: dict
    inputs: dict[str, float]


def load(model: Path) -> Experiment:
    """Read the room and axes separately from the scalar calculation graph."""
    elements, library = export_graph(model)
    nodes = {e["@id"]: e for e in elements}
    if len(nodes) != len(elements):
        raise ValueError("Duplicate element identity")
    parts = {e["qualifiedName"] for e in elements if e["@type"] == "PartUsage"}
    requirements = [e for e in elements if e["@type"] == "RequirementDefinition"]
    if (
        parts != {ROOM, "Thermostat::experiment"}
        or len(requirements) != 1
        or requirements[0]["qualifiedName"] != REQUIREMENT
    ):
        raise ValueError("Expected room, experiment and Comfort in package Thermostat")
    required = [e for e in elements if e["@type"] == "RequirementConstraintMembership"]
    if len(required) != 1 or required[0]["kind"] != "requirement":
        raise ValueError("Expected one required comfort constraint")
    attributes = {}
    scalar_elements = []
    for e in elements:
        if (
            e["@type"] == "AttributeUsage"
            and nodes[e["owner"]["@id"]]["@type"] == "PartUsage"
        ):
            attributes[e["qualifiedName"]] = e
        elif e["@type"] not in PROFILE_TYPES:
            scalar_elements.append(e)
    graph = Graph(scalar_elements, library)
    expected = {
        f"{ROOM}::temp",
        f"{ROOM}::energy",
        "Thermostat::experiment::gains",
        "Thermostat::experiment::weather",
    }
    if set(attributes) != expected:
        raise ValueError("Unexpected room or experiment attributes")
    real_ids = {t["@id"] for t in library if t["qualifiedName"] == REAL}
    for attr in attributes.values():
        if len(attr["type"]) != 1 or attr["type"][0]["@id"] not in real_ids:
            raise ValueError("Room and experiment attributes must be Real")

    inputs = {
        name: graph.constants[key]
        for name, key in graph.names.items()
        if key in graph.constants
    }
    if (
        inputs["stepHours"] <= 0
        or inputs["capacityKWhPerC"] <= 0
        or inputs["lossKWPerC"] < 0
        or inputs["toleranceC"] < 0
    ):
        raise ValueError("Invalid thermal parameters")

    def axis(name):
        attr = attributes[f"Thermostat::experiment::{name}"]
        value = nodes[attr["value"]["@id"]]
        if value.get("operator") != "," or not attr["isOrdered"]:
            raise ValueError(f"Expected an ordered list of named values for {name}")
        labels = []
        for ref in value["argument"]:
            expr = nodes[ref["@id"]]
            if (
                expr["@type"] != "FeatureReferenceExpression"
                or expr["referent"]["@id"] not in graph.constants
            ):
                raise ValueError(f"Expected a package attribute in {name}")
            labels.append(nodes[expr["referent"]["@id"]]["name"])
        if len(set(inputs[n] for n in labels)) != len(labels):
            raise ValueError(f"Duplicate values in {name}")
        return labels

    axes = {"gain": axis("gains"), "ambient": axis("weather")}
    if any(inputs[n] < 0 for n in axes["gain"]):
        raise ValueError("Expected nonnegative controller gains")
    temp, energy = evaluate(model, f"{ROOM}.temp", f"{ROOM}.energy")
    if energy != 0:
        raise ValueError("Cumulative energy must start at zero")
    config = {
        "steps": "steps",
        "parameters": axes,
        "states": {
            "temp": {"initial": temp, "next": "NextC"},
            "energy": {"initial": energy, "add": "HeatKWh"},
        },
    }
    spec = GDSSpec(name=graph.package)
    real = TypeDef(name=REAL, python_type=float)
    spec.register_type(real)
    spec.register_entity(
        Entity(
            name="room",
            variables={
                name: StateVariable(name=name, typedef=real)
                for name in config["states"]
            },
        )
    )
    for name in axes:
        spec.register_parameter(name, real)
    for variable, rule in config["states"].items():
        calc = rule.get("next", rule.get("add"))
        fn = graph.functions[graph.names[calc]]
        spec.register_block(
            Mechanism(
                name=calc,
                interface=Interface(forward_in=tuple(port(k) for k in fn.inputs)),
                params_used=[k for k in fn.inputs if k in axes],
                updates=[("room", variable)],
            )
        )
    if errors := spec.validate_spec():
        raise ValueError(str(errors))
    return Experiment(spec, graph, config, inputs)


def check_comfort(model: Path, cases: list[dict]) -> list[bool]:
    """A failed requirement is data. An unresolved check aborts the experiment."""
    subjects = [f"{REQUIREMENT}({case['finalC']})" for case in cases]
    args = [
        arg for subject in subjects for arg in ("-requirement", f"{subject} {ROOM}")
    ]
    result = subprocess.run(
        ["sysml", "-json", "-instantiate", ROOM, *args, str(model)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise ValueError(f"Comfort check failed: {result.stderr or result.stdout}")
    report = json.loads(result.stdout)
    checks = report.get("checks") or []
    if (
        report.get("errors")
        or report.get("status") not in ("holds", "fails")
        or [c["subject"] for c in checks] != subjects
        or any(c["status"] not in ("holds", "fails") for c in checks)
    ):
        raise ValueError("Missing or unresolved Comfort verdict")
    return [c["status"] == "holds" for c in checks]


def execute(model: Path) -> dict:
    exp = load(model)
    axes = exp.config["parameters"]
    cases = imported_cases(bind(exp.graph, exp.config), exp.inputs, axes)
    for case, holds in zip(cases, check_comfort(model, cases), strict=True):
        case["comfortHolds"] = holds
    return {
        "execution": "unified",
        "inputs": exp.inputs,
        "cases": cases,
        "requirement": REQUIREMENT,
        "subject": ROOM,
        "experiment": exp.config,
        "criterion": (
            "Comfort must hold for each weather case, then minimize "
            "mean heat input and break ties by lower gain."
        ),
        **select(exp.inputs, cases, gains=axes["gain"], weather=axes["ambient"]),
    }
