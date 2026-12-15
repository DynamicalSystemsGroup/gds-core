"""Lower a narrow OpenSysML 0.13 API JSON subset without executing source text."""

import math
import operator
from dataclasses import dataclass
from pathlib import Path

from .opensysml import export_graph

BINARY = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "<": operator.lt,
    ">": operator.gt,
}
REAL = "ScalarValues::Real"

# Fail closed if conversion introduces structure with unimplemented semantics.
SUPPORTED = frozenset(
    [
        "AttributeUsage",
        "CalculationDefinition",
        "Feature",
        "FeatureMembership",
        "FeatureReferenceExpression",
        "FeatureTyping",
        "FeatureValue",
        "InvocationExpression",
        "LiteralInteger",
        "LiteralRational",
        "Membership",
        "Namespace",
        "NamespaceImport",
        "OperatorExpression",
        "OwningMembership",
        "Package",
        "ParameterMembership",
        "ReferenceUsage",
        "ResultExpressionMembership",
        "ReturnParameterMembership",
        "sysx:Note",
    ]
)


def number(value) -> float:
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"Expected a finite scalar, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class Calculation:
    name: str
    inputs: tuple[str, ...]
    ids: tuple[str, ...]
    body: str


class Graph:
    """Element identities are local to one export. Names bind the experiment."""

    @classmethod
    def load(cls, model: Path):
        return cls(*export_graph(model))

    def __init__(self, elements, library):
        unsupported = {e["@type"] for e in elements} - SUPPORTED
        if unsupported:
            raise ValueError(f"Unsupported element types: {sorted(unsupported)}")
        self.nodes = {e["@id"]: e for e in elements}
        if len(self.nodes) != len(elements):
            raise ValueError("Duplicate element identity")
        types = {e["@id"]: e["qualifiedName"] for e in library}
        packages = [e for e in elements if e["@type"] == "Package"]
        if len(packages) != 1:
            raise ValueError("Expected one package")
        package = packages[0]
        self.package = package["qualifiedName"]
        self.constants = {}
        self.functions = {}
        self.names = {}
        bodies = {}
        for e in elements:
            if e["@type"] == "ResultExpressionMembership":
                owner = e["owner"]["@id"]
                if owner in bodies:
                    raise ValueError(f"Multiple results for {owner}")
                bodies[owner] = e["memberElement"]["@id"]

        def scalar(e):
            refs = e["type"]
            return types.get(refs[0]["@id"]) if len(refs) == 1 else None

        for e in elements:
            kind = e["@type"]
            if kind not in ("CalculationDefinition", "AttributeUsage"):
                continue
            key, name = e["@id"], e["name"]
            if e["owner"]["@id"] != package["@id"] or name in self.names:
                raise ValueError(f"Nested or ambiguous member: {name}")
            self.names[name] = key
            if kind == "AttributeUsage":
                if scalar(e) not in (REAL, "ScalarValues::Integer") or not e["value"]:
                    raise ValueError(f"Expected initialized numeric attribute: {name}")
                literal = self.nodes[e["value"]["@id"]]
                if literal["@type"] not in ("LiteralRational", "LiteralInteger"):
                    raise ValueError(f"Expected literal initializer: {name}")
                self.constants[key] = number(literal["value"])
                continue
            args = tuple(x["@id"] for x in e["input"])
            ports = [self.nodes[x["@id"]] for x in e["input"] + e["output"]]
            if len(e["output"]) != 1 or any(scalar(x) != REAL for x in ports):
                raise ValueError(f"Only Real inputs and one Real output: {name}")
            if key not in bodies:
                raise ValueError(f"No result expression: {name}")
            self.functions[key] = Calculation(
                e["qualifiedName"],
                tuple(self.nodes[i]["name"] for i in args),
                args,
                bodies[key],
            )
        if not self.functions:
            raise ValueError("No calculation definitions")
        for key, fn in self.functions.items():
            self._check(fn.body, fn.ids, {key})

    def _check(self, key, inputs, path):
        """Check even untaken branches and reject recursive calculations."""
        if key in path or key not in self.nodes:
            raise ValueError(f"Cyclic or missing expression: {key}")
        e = self.nodes[key]
        kind = e["@type"]
        if kind in ("LiteralInteger", "LiteralRational"):
            number(e["value"])
            return
        if kind == "FeatureReferenceExpression":
            ref = e["referent"]["@id"]
            if ref not in inputs and ref not in self.constants:
                raise ValueError(f"Unbound reference: {ref}")
            return
        if kind == "OperatorExpression":
            op = e["operator"]
            if op not in BINARY and op != "if":
                raise ValueError(f"Unsupported operator: {op}")
            arity = 3 if op == "if" else 2
        elif kind == "InvocationExpression":
            target = e["function"]["@id"]
            if target in path or target not in self.functions:
                raise ValueError(f"Recursive or unsupported call: {target}")
            fn = self.functions[target]
            self._check(fn.body, fn.ids, path | {target})
            arity = len(fn.ids)
        else:
            raise ValueError(f"Unsupported expression: {kind}")
        if len(e["argument"]) != arity:
            raise ValueError(f"Wrong argument count: {key}")
        for arg in e["argument"]:
            self._check(arg["@id"], inputs, path | {key})

    def call(self, fn, values):
        env = dict(zip(fn.ids, values, strict=True))

        def visit(key):
            e = self.nodes[key]
            kind = e["@type"]
            if kind in ("LiteralInteger", "LiteralRational"):
                return number(e["value"])
            if kind == "FeatureReferenceExpression":
                ref = e["referent"]["@id"]
                return env[ref] if ref in env else self.constants[ref]
            args = [a["@id"] for a in e["argument"]]
            if kind == "InvocationExpression":
                return self.call(
                    self.functions[e["function"]["@id"]], [visit(a) for a in args]
                )
            op = e["operator"]
            if op == "if":
                condition = visit(args[0])
                if type(condition) is not bool:
                    raise ValueError("Expected Boolean condition")
                return visit(args[1] if condition else args[2])
            left, right = (number(visit(a)) for a in args)
            return BINARY[op](left, right)

        return number(visit(fn.body))
