"""Recover the flat forward projection of a GDS structural export."""

import argparse
import hashlib
import json
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from gds.blocks.errors import GDSError
from gds.blocks.roles import BoundaryAction, ControlAction, Mechanism, Policy
from gds.spaces import Space
from gds.spec import GDSSpec, SpecWiring, Wire
from gds.types.interface import Interface, port
from gds.types.typedef import TypeDef

from .opensysml import export_graph

SUPPORTED = {
    "AttributeUsage",
    "ConjugatedPortDefinition",
    "ConjugatedPortTyping",
    "ConnectionUsage",
    "EndFeatureMembership",
    "Feature",
    "FeatureChaining",
    "FeatureMembership",
    "FeatureTyping",
    "ItemDefinition",
    "ItemUsage",
    "Multiplicity",
    "Namespace",
    "OwningMembership",
    "Package",
    "PartUsage",
    "PortConjugation",
    "PortDefinition",
    "PortUsage",
    "ReferenceSubsetting",
    "ReferenceUsage",
    "sysx:Note",
}

ROLES = {
    "boundary": BoundaryAction,
    "control": ControlAction,
    "policy": Policy,
    "mechanism": Mechanism,
}
SCALARS = {
    "ScalarValues::Real": float,
    "ScalarValues::Integer": int,
    "ScalarValues::Boolean": bool,
    "ScalarValues::String": str,
}


@dataclass
class Projection:
    spec: GDSSpec
    provenance: dict
    diagnostics: list[dict]

    def summary(self) -> dict:
        return {
            "name": self.spec.name,
            "executable": False,
            "blocks": {
                n: {
                    "role": b.kind,
                    "interface": {
                        slot: [p.name for p in getattr(b.interface, slot)]
                        for slot in ("forward_in", "forward_out")
                    },
                }
                for n, b in self.spec.blocks.items()
            },
            "spaces": {
                n: {k: t.name for k, t in s.fields.items()}
                for n, s in self.spec.spaces.items()
            },
            "wirings": {
                n: [w.model_dump() for w in group.wires]
                for n, group in self.spec.wirings.items()
            },
            "provenance": self.provenance,
            "diagnostics": self.diagnostics,
        }


def _build(elements, library, manifest):
    if manifest["mapping_version"] != "gds-sysml-structural/0.1":
        raise ValueError("Unsupported structure mapping version")
    unsupported = {e["@type"] for e in elements} - SUPPORTED
    if unsupported:
        raise ValueError(f"Unsupported structural elements: {sorted(unsupported)}")
    nodes = {e["@id"]: e for e in elements}
    names = {e["target"]: e for e in manifest["elements"]}
    if len(names) != len(manifest["elements"]) or len(nodes) != len(elements):
        raise ValueError("Duplicate mapping target or element ID")

    def group(kind):
        return [n for n in elements if n["@type"] == kind]

    def owner(n):
        return nodes[n["owner"]["@id"]]

    def type_id(n):
        (ref,) = n["type"]
        return ref["@id"]

    (package,) = group("Package")
    (root,) = [p for p in group("PartUsage") if owner(p) == package]
    parts = [p for p in group("PartUsage") if p != root]
    if any(owner(p) != root for p in parts):
        raise ValueError("Expected a flat parts list")
    targets = [
        package,
        *parts,
        *group("ItemDefinition"),
        *group("AttributeUsage"),
        *group("PortUsage"),
        *group("ConnectionUsage"),
    ]
    if {e["qualifiedName"] for e in targets} != set(names) or len(targets) != len(
        names
    ):
        raise ValueError("Mismatch between SysML elements and mapping targets")

    def mapped(n):
        return names[n["qualifiedName"]]

    spec = GDSSpec(name=mapped(package)["name"], description=manifest["scope"])
    types = {n["@id"]: n["qualifiedName"] for n in library}
    fields = defaultdict(dict)
    for attr in group("AttributeUsage"):
        meta = mapped(attr)
        scalar = SCALARS.get(types.get(type_id(attr)))
        if scalar is None or owner(attr)["@type"] != "ItemDefinition":
            raise ValueError(f"Unsupported payload field {attr['qualifiedName']}")
        name = meta["type_name"]
        typedef = TypeDef(name=name, python_type=scalar, units=meta.get("units"))
        if name not in spec.types:
            spec.register_type(typedef)
        payload = fields[owner(attr)["@id"]]
        if spec.types[name] != typedef or meta["name"] in payload:
            raise ValueError(f"Inconsistent field or type: {name}")
        payload[meta["name"]] = spec.types[name]
    for item in group("ItemDefinition"):
        spec.register_space(
            Space(name=mapped(item)["name"], fields=fields[item["@id"]])
        )

    channels = {}
    for usage in group("ItemUsage"):
        channel = owner(usage)
        item = nodes[type_id(usage)]
        if (
            channel["@type"] != "PortDefinition"
            or usage["direction"] != "out"
            or item["@type"] != "ItemDefinition"
            or channel["@id"] in channels
        ):
            raise ValueError("Expected one outgoing payload per channel")
        channels[channel["@id"]] = mapped(item)["name"]

    interfaces = defaultdict(lambda: defaultdict(list))
    ports = {}
    for usage in group("PortUsage"):
        meta = mapped(usage)
        channel = nodes[type_id(usage)]
        incoming = channel["@type"] == "ConjugatedPortDefinition"
        if incoming:
            channel = owner(channel)
        slot = "forward_in" if incoming else "forward_out"
        if meta["slot"] != slot or owner(usage) not in parts:
            raise ValueError(
                f"Port direction or owner mismatch: {usage['qualifiedName']}"
            )
        interfaces[owner(usage)["@id"]][slot].append(port(meta["name"]))
        ports[usage["@id"]] = channels[channel["@id"]]
    for part in parts:
        meta = mapped(part)
        block = ROLES[meta["role"]]
        spec.register_block(
            block(name=meta["name"], interface=Interface(**interfaces[part["@id"]]))
        )

    def endpoint(conn, side, slot):
        (ref,) = conn[side]
        chain = nodes[ref["@id"]]["chainingFeature"]
        part, usage = (nodes[r["@id"]] for r in chain)
        if (
            owner(usage) != part
            or mapped(usage)["slot"] != slot
            or mapped(conn)[f"{side}_port"] != f"{part['name']}.{usage['name']}"
        ):
            raise ValueError(f"Endpoint mismatch: {conn['qualifiedName']} {side}")
        return mapped(part)["name"], mapped(usage)["name"], ports[usage["@id"]]

    # Only materialize actual connections. The original manifest also lists omissions.
    declared = {
        f"/wirings/{c['wiring']}/wires/{c['wire_index']}": c
        for c in manifest["connections"]
        if c["kind"] == "forward"
    }
    if len(declared) != sum(c["kind"] == "forward" for c in manifest["connections"]):
        raise ValueError("Duplicate forward connection")
    wires = defaultdict(list)
    for conn in group("ConnectionUsage"):
        record = declared.pop(mapped(conn)["source_pointer"])
        src, out_name, space = endpoint(conn, "source", "forward_out")
        dst, in_name, other = endpoint(conn, "target", "forward_in")
        if (
            space != other
            or mapped(conn)["kind"] != "forward"
            or (out_name, in_name) != (record["source_port"], record["target_port"])
        ):
            raise ValueError(f"Channel mismatch: {conn['qualifiedName']}")
        wires[record["wiring"]].append(
            (record["wire_index"], Wire(source=src, target=dst, space=space))
        )
    if declared:
        raise ValueError("Missing forward connections")
    for name, indexed in wires.items():
        spec.register_wiring(
            SpecWiring(
                name=name,
                block_names=list(spec.blocks),
                wires=[w for _, w in sorted(indexed)],
            )
        )
    if errors := spec.validate_spec():
        raise ValueError(str(errors))
    return spec


def import_structure(source: Path, mapping: Path | None = None) -> Projection:
    """Recover typed blocks and connections, retaining explicit export losses."""
    data = source.read_bytes()
    raw = (mapping or source.with_suffix(".mapping.json")).read_bytes()
    manifest = json.loads(raw)
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "structure.sysml"
        snapshot.write_bytes(data)
        elements, library = export_graph(snapshot)
    try:
        spec = _build(elements, library, manifest)
        return Projection(
            spec,
            {
                "source": manifest["source"],
                "modelSHA256": hashlib.sha256(data).hexdigest(),
                "mappingSHA256": hashlib.sha256(raw).hexdigest(),
                "elements": {
                    e["target"]: e["source_pointer"] for e in manifest["elements"]
                },
            },
            manifest["diagnostics"],
        )
    except (KeyError, TypeError, GDSError) as exc:
        raise ValueError(f"Invalid or incomplete structure mapping: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--mapping", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(import_structure(args.source, args.mapping).summary(), indent=2)
        )
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Import failed: {exc}\n")


if __name__ == "__main__":
    main()
